import re
from uuid import UUID, uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import F, Q, Value
from django.db.models.functions import Concat
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import content_disposition_header
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from .dashboard import count, profile
from .forms import CommentForm, GalleryForm, PostForm
from .models import BlogPost, Comment, Milestone, PostImage, Project, WritingDraft
from .rendering import render_post


# 首页列表与置顶区共用公开查询，避免置顶草稿提前出现在首页。
def home(request):
    posts = BlogPost.objects.published()
    return render(request, "blogs/home.html", {"posts": posts, "featured": posts.filter(pinned=True)})


# 先在公开文章内组合筛选条件，最后分页，使页数与当前搜索结果一致。
def archive(request):
    category = request.GET.get("category", "")
    if category not in BlogPost.Category.values:
        category = ""
    query = request.GET.get("q", "").strip()[:150]
    tag = request.GET.get("tag", "").strip()[:150]
    oldest = request.GET.get("sort") == "oldest"
    posts = BlogPost.objects.published()
    if query:
        posts = posts.filter(Q(title__icontains=query) | Q(text__icontains=query) |
                             Q(tags__icontains=query))
    if tag:
        posts = posts.annotate(tag_keys=Concat(Value(","), "tags", Value(","))).filter(
            tag_keys__icontains=f",{tag},"
        )
    if category:
        posts = posts.filter(category=category)
    if oldest:
        posts = posts.reverse()
    posts = Paginator(posts, 8).get_page(request.GET.get("page"))
    return render(request, "blogs/archive.html", {
        "posts": posts, "categories": BlogPost.Category.choices,
        "category": category, "query": query, "tag": tag, "oldest": oldest,
    })


def about(request):
    return render(request, "blogs/about.html", {"honors": Milestone.objects.filter(honor=True).order_by("-year", "pk")})


def projects(request):
    return render(request, "blogs/projects.html", {"projects": Project.objects.order_by("pk")})


def timeline(request):
    request.site_profile = profile()
    year = request.site_profile.year
    entries = [{"year": year, "month": event.month or 0, "event": event}
               for event in Milestone.objects.filter(year=year).order_by("-month", "pk")]
    for post in BlogPost.objects.published().filter(date_added__year=year).only("title", "category", "date_added"):
        date = timezone.localtime(post.date_added)
        entries.append({"year": date.year, "month": date.month, "post": post})
    entries.sort(key=lambda row: row["month"], reverse=True)
    return render(request, "blogs/timeline.html", {"entries": entries})


@login_required
def markdown_file(request, pk):
    post = get_object_or_404(BlogPost, pk=pk, owner=request.user, in_trash=False)
    response = HttpResponse(post.text, content_type="text/markdown; charset=utf-8")
    response["Content-Disposition"] = content_disposition_header(True, f"article-{pk}.md")
    return response


@login_required
def workspace(request):
    posts = BlogPost.objects.filter(owner=request.user)
    return render(request, "blogs/workspace.html", {
        "autosaves": WritingDraft.objects.filter(owner=request.user, closed=False).filter(
            Q(post=None) | Q(post__in_trash=False)).select_related("post"),
        "drafts": posts.filter(is_draft=True, in_trash=False),
        "trash": posts.filter(in_trash=True),
        "published": posts.published(),
        "scheduled": posts.filter(is_draft=False, in_trash=False, publish_at__gt=timezone.now()),
        "favorites": request.user.saved_posts.published(),
    })


@never_cache
# 图片沿用所属文章的可读范围，知道文件名并不代表有权访问草稿配图。
def image(request, filename):
    path = "posts/" + filename
    posts = BlogPost.objects.readable_by(request.user)
    photo = PostImage.objects.filter(post__in=posts, file=path).first()
    if photo:
        field = photo.file
    else:
        post = get_object_or_404(posts, Q(cover_image=path) | Q(illustration=path))
        field = post.cover_image if post.cover_image.name == path else post.illustration
    try:
        return FileResponse(field.open("rb"), content_type="image/gif" if filename.endswith(".gif") else "image/webp")
    except FileNotFoundError:
        raise Http404


# 按父评论分组后用栈展开回复，避免长回复链耗尽递归深度。
def threaded_comments(post):
    # Keep conversation order with one query, including replies to replies.
    items = list(post.comments.select_related("author"))
    by_id = {item.pk: item for item in items}
    groups = {}
    for item in items:
        groups.setdefault(item.parent_id if item.parent_id in by_id else None, []).append(item)
    result = []
    pending = [(root, 0) for root in reversed(groups.get(None, []))]
    while pending:
        item, level = pending.pop()
        item.depth = min(level, 3)
        item.responding_to = by_id[item.parent_id].author.username if item.parent_id in by_id else ""
        result.append(item)
        pending.extend((child, level + 1) for child in reversed(groups.get(item.pk, [])))
    return result


def detail(request, pk):
    post = get_object_or_404(BlogPost.objects.readable_by(request.user).select_related("owner"), pk=pk)
    authenticated = request.user.is_authenticated
    request.private_page = not post.public
    if post.public and request.method == "GET" and request.user.pk != post.owner_id and not request.user.is_superuser:
        key = f"viewed_{pk}"
        if not request.session.get(key):
            BlogPost.objects.published().filter(pk=pk).update(views=F("views") + 1)
            request.session[key] = True
            post.views += 1
            count("reads")
    other = BlogPost.objects.published().exclude(pk=pk)
    # 发布时间可能相同，用主键确定相邻文章的先后顺序。
    older = other.filter(Q(date_added__lt=post.date_added) | Q(date_added=post.date_added, pk__lt=pk))
    newer = other.filter(Q(date_added__gt=post.date_added) | Q(date_added=post.date_added, pk__gt=pk))
    prev, following = older.first(), newer.last()
    return render(request, "blogs/detail.html", {
        "older": prev, "newer": following,
        "related": other.filter(category=post.category).exclude(pk__in=[p.pk for p in (prev, following) if p])[:3] if post.category else [],
        "post": post, "body": render_post(post, cache_public=True),
        "saved_editor": request.session.pop("saved_editor", "") if request.user.pk == post.owner_id else "",
        "saved_token": request.session.pop("saved_token", "") if request.user.pk == post.owner_id else "",
        "liked": authenticated and post.liked_by.filter(pk=request.user.pk).exists(),
        "saved": authenticated and post.saved_by.filter(pk=request.user.pk).exists(),
        "comments": threaded_comments(post) if post.public else [],
        "comment_form": CommentForm(),
    })


@login_required
@require_POST
# 按客户端指定的目标状态增删关联，重复提交同一操作不会反转结果。
def react(request, pk, kind):
    post = get_object_or_404(BlogPost.objects.published(), pk=pk)
    relation = post.liked_by if kind == "like" else post.saved_by
    if request.POST.get("state") == "off":
        relation.remove(request.user)
    else:
        relation.add(request.user)
    return redirect(reverse("detail", args=[pk]) + "#reactions")


@login_required
@require_POST
def comment(request, pk):
    post = get_object_or_404(BlogPost.objects.published(), pk=pk)
    form = CommentForm(request.POST)
    if form.is_valid():
        parent = None
        key = request.POST.get("parent")
        if key:
            if not re.fullmatch(r"[0-9]{1,18}", key):
                raise Http404
            parent = get_object_or_404(Comment, post=post, pk=key)
        item = Comment.objects.create(post=post, author=request.user, parent=parent,
                                      text=form.cleaned_data["text"])
        return redirect(reverse("detail", args=[pk]) + f"#comment-{item.pk}")
    else:
        messages.error(request, "评论需填写 1 至 500 个字符。")
        return redirect("detail", pk=pk)


@login_required
@require_POST
def delete_comment(request, pk, comment_id):
    item = get_object_or_404(Comment.objects.filter(Q(author=request.user) | Q(post__owner=request.user)),
                             post__in=BlogPost.objects.published(), post_id=pk, pk=comment_id)
    item.delete()
    return redirect(reverse("detail", args=[pk]) + "#comments")


@login_required
@require_POST
@never_cache
# 预览复用详情页渲染器，尚未保存的图片只提供占位标识。
def preview(request):
    pk = request.POST.get("post")
    post = BlogPost()
    if pk:
        if not pk.isdecimal() or len(pk) > 18:
            raise Http404
        post = get_object_or_404(BlogPost, pk=pk, owner=request.user, in_trash=False)
    post.text = request.POST.get("text", "")
    pending = [key for key in request.POST.getlist("photo_key")[:12]
               if re.fullmatch(r"photo-[a-f0-9]{32}", key)]
    return HttpResponse(render_post(post, pending, request.POST.getlist("remove_photo")))


# 即使首次自动保存尚未到达，也要预先关闭该令牌，防止已发布内容重现为草稿。
def close_snapshot(user, token, version, pk):
    # A delayed autosave must not reopen a published or discarded copy.
    if version:
        return WritingDraft.objects.filter(
            token=token, owner=user, post_id=pk, closed=False, version=version
        ).update(closed=True, data={})
    try:
        with transaction.atomic():
            WritingDraft.objects.create(token=token, owner=user, post_id=pk, closed=True)
    except IntegrityError:
        return False
    return True


def draft_token(value):
    try:
        return UUID(value)
    except (ValueError, TypeError, AttributeError):
        raise Http404


@login_required
@require_POST
@never_cache
def sync_draft(request):
    token = draft_token(request.POST.get("draft_token"))
    version = request.POST.get("draft_version", "")
    pk = request.POST.get("post")
    if not re.fullmatch(r"[0-9]{1,9}", version) or (pk and not re.fullmatch(r"[0-9]{1,18}", pk)):
        return JsonResponse({"error": "参数错误"}, status=400)
    post = get_object_or_404(BlogPost, pk=pk, owner=request.user, in_trash=False) if pk else None
    data = {k: request.POST.get(k, "") for k in ("title", "text", "tags", "category", "schedule")}
    if len(data["text"].encode()) > 1600000 or any(len(v) > 500 for k,v in data.items() if k != "text"):
        return JsonResponse({"error": "草稿过长"}, status=413)
    version = int(version)
    if version == 0:
        try:
            with transaction.atomic():
                WritingDraft.objects.create(token=token, post=post, owner=request.user, data=data)
        except IntegrityError:
            return JsonResponse({"error": "草稿已更新"}, status=409)
    else:
        # 把版本检查和递增合并到同一次更新。旧请求匹配不到记录时返回 409。
        changed = WritingDraft.objects.filter(token=token, post=post, owner=request.user,
                                              closed=False, version=version).update(
            data=data, version=version+1, updated=timezone.now())
        if not changed:
            return JsonResponse({"error": "草稿已更新"}, status=409)
    return JsonResponse({"version": version+1})


@login_required
@require_POST
def discard_draft(request, token):
    draft = get_object_or_404(WritingDraft, owner=request.user, token=token, closed=False)
    draft.closed, draft.data = True, {}
    draft.save(update_fields=["closed", "data"])
    messages.success(request, "已删除自动保存的副本，原文未改动")
    return redirect("workspace")


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def editor(request, pk=None):
    post = None
    if pk is not None:
        post = get_object_or_404(BlogPost.objects.readable_by(request.user).select_related("owner"), pk=pk)
        # 读取权限不等于编辑权限。展示表单和处理提交前都必须核对作者。
        if request.user.pk != post.owner_id:
            return render(request, "blogs/denied.html", {"post": post}, status=403)

    # 表单验证会修改绑定的模型实例，须在验证前保留原字段供版本比较。
    previous = {field: getattr(post, field) for field in ("title", "text", "category", "tags")} if post else None
    was_draft = post and post.is_draft
    data = request.POST if request.method == "POST" else None
    # 绑定已有实例可保留主键和文章链接。新建时 post 为 None。
    form = PostForm(data, request.FILES or None, instance=post)
    if not data and post and post.scheduled:
        form.initial["schedule"] = timezone.localtime(post.publish_at).strftime("%Y-%m-%dT%H:%M")
    resume = request.GET.get("resume") if data is None else None
    token = draft_token(data["draft_token"]) if data is not None and data.get("draft_token") else uuid4()
    version = request.POST.get("draft_version", "0")
    if resume:
        draft = get_object_or_404(WritingDraft, token=draft_token(resume), owner=request.user,
                                  post=post, closed=False)
        form.initial.update(draft.data)
        token, version = draft.token, str(draft.version)
    gallery = GalleryForm(data, request.FILES or None, post=post)
    if not re.fullmatch(r"[0-9]{1,9}", version):
        raise Http404
    if request.method == "POST" and form.is_valid() and gallery.is_valid():
        article = form.save(commit=False)
        # 作者身份取自登录会话，忽略客户端伪造的作者字段。
        article.owner = request.user
        article.is_draft = request.POST.get("action") == "draft"
        if not article.is_draft:
            if form.cleaned_data.get("schedule"):
                article.publish_at = form.cleaned_data["schedule"]
            elif was_draft or article.scheduled:
                article.publish_at = timezone.now()
        with transaction.atomic():
            # 在同一事务中关闭副本、保存旧版本并更新文章及配图关联。
            if data.get("draft_token") and not close_snapshot(request.user, token, int(version), pk):
                form.add_error(None, "此副本已更新或关闭。当前文字已保留，请先到「我的文章」核对，再决定是否另存。")
                token, version = uuid4(), 0
            else:
                if previous and any(getattr(article, k) != v for k, v in previous.items()):
                    article.versions.create(data=previous)
                if pk:
                    article.save(update_fields=["title","text","tags","category","cover_image","illustration","is_draft","publish_at","updated"])
                else:
                    article.save()
                gallery.save(article)
        if not form.errors:
            request.session["saved_editor"] = str(pk or "new")
            request.session["saved_token"] = str(token)
            if article.scheduled:
                messages.success(request, "已设置定时发布")
            elif article.is_draft:
                messages.success(request, "草稿已保存，仅自己可见")
            else:
                messages.success(request, "修改已保存" if pk else "文章已发布")
            return redirect("detail", pk=article.pk)
    versions = list(post.versions.order_by("-pk").values("created", "data")[:20]) if post else []
    return render(request, "blogs/editor.html", {"form": form, "post": post, "gallery": gallery, "versions": versions,
                 "draft_token": str(token), "draft_version": version, "resuming": bool(resume)})


@login_required
@require_POST
# 删除和恢复分别要求文章处于正常状态和回收站状态，并限定当前作者。
def toggle_trash(request, pk, restore=False):
    post = get_object_or_404(BlogPost, pk=pk, owner=request.user, in_trash=restore)
    post.in_trash = not restore
    post.save(update_fields=["in_trash"])
    messages.success(request, "文章已恢复" if restore else "已移至回收站，可随时恢复")
    return redirect("workspace")

