from datetime import timedelta
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import F, Q, Sum
from django.forms import modelform_factory
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .models import BlogPost, Comment, Day, Milestone, PostImage, Project, SiteProfile


# 由数据库执行计数自增。若两个请求同时创建当天记录，后到的请求仍需补计一次。
def count(field):
    today = timezone.localdate()
    rows = Day.objects.filter(pk=today)
    if not rows.update(**{field: F(field) + 1}):
        _, created = Day.objects.get_or_create(date=today, defaults={field: 1})
        if not created:
            rows.update(**{field: F(field) + 1})


# 响应生成后再判断是否计数，排除私有页面、管理员访问和失败请求。
class VisitCounter:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        result = self.get_response(request)
        match = request.resolver_match
        if (match and match.url_name in {"home", "about", "projects", "timeline", "archive", "detail"}
                and request.method == "GET" and result.status_code == 200
                and not request.user.is_superuser and not getattr(request, "private_page", False)):
            count("hits")
        return result


def profile():
    return SiteProfile.objects.filter(pk=1).first() or SiteProfile(pk=1)


def site_context(request):
    if request.path.startswith("/admin/"):
        return {}
    return {"canonical": request.build_absolute_uri(request.path),
            "site": getattr(request, "site_profile", None) or profile()}


SECTIONS = {"overview": "数据概览", "posts": "文章管理", "projects": "项目管理",
            "events": "成长轨迹", "comments": "评论管理", "users": "用户管理",
            "media": "图片管理", "settings": "网站设置"}
# 以固定映射限制后台可管理的模型范围。
FORMS = {"events": Milestone, "projects": Project, "settings": SiteProfile}


# 同时检查封面、旧版单图和多图关联，防止清理时误删仍被引用的文件。
def unused_photos():
    used = set(PostImage.objects.values_list("file", flat=True))
    for cover, illustration in BlogPost.objects.values_list("cover_image", "illustration"):
        used.update((cover, illustration))
    folder = Path(settings.MEDIA_ROOT) / "posts"
    return {p.name: p for ext in ("*.webp", "*.gif") for p in folder.glob(ext) if not p.is_symlink()
            and p.is_file() and "posts/" + p.name not in used}


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def panel(request, section="overview"):
    if not request.user.is_active or not request.user.is_superuser:
        raise PermissionDenied
    if section not in SECTIONS:
        raise Http404
    posts = BlogPost.objects.published().select_related("owner")
    comments = Comment.objects.filter(post__in=posts).select_related("post", "author")
    users = get_user_model().objects.all().order_by("username")
    ctx = {"section": section, "title": SECTIONS[section], "sections": SECTIONS}
    submit = request.method == "POST"
    action = request.POST.get("action")
    key = request.POST.get("id") if submit else request.GET.get("edit")
    if key and (not key.isdecimal() or len(key) > 18):
        raise Http404
    if section in FORMS:
        model = FORMS[section]
        obj = profile() if section == "settings" else get_object_or_404(model, pk=key) if key else None
        if submit and action == "delete" and obj and section != "settings":
            obj.delete()
            messages.success(request, "已删除记录")
            return redirect("panel", section)
        form_class = modelform_factory(model, fields="__all__", exclude=["roles"] if model is SiteProfile else None)
        form = form_class(request.POST if submit else None, instance=obj)
        if submit and action == "save" and form.is_valid():
            form.save()
            messages.success(request, "已保存修改")
            return redirect("panel", section)
        ctx.update(form=form, current=obj, items=model.objects.order_by("pk") if section != "settings" else [])
    elif submit:
        if section == "posts" and action in ("pin", "unpin"):
            post = get_object_or_404(posts, pk=key)
            BlogPost.objects.filter(pk=post.pk).update(pinned=action == "pin")
        elif section == "posts" and action == "category":
            category = request.POST.get("category")
            if category not in BlogPost.Category.values:
                raise Http404
            ids = [i for i in request.POST.getlist("selected") if i.isdecimal() and len(i)<19]
            changed = BlogPost.objects.published().filter(owner=request.user, pk__in=ids).update(category=category)
            messages.info(request, f"已调整 {changed} 篇本人文章的分类")
            return redirect("panel", section)
        elif section == "comments" and action == "delete":
            get_object_or_404(comments, pk=key).delete()
        elif section == "users" and action in ("disable", "enable"):
            user = get_object_or_404(users, pk=key, is_staff=False, is_superuser=False)
            user.is_active = action == "enable"
            user.save(update_fields=["is_active"])
        elif section == "media" and action == "archive":
            path = unused_photos().get(request.POST.get("filename"))
            if not path:
                raise Http404
            folder = Path(settings.MEDIA_ROOT) / "unused"
            folder.mkdir(exist_ok=True)
            path.rename(folder / (uuid4().hex + "-" + path.name))
        else:
            raise Http404
        messages.success(request, "已更新")
        return redirect("panel", section)
    elif section == "overview":
        days = 30 if request.GET.get("days") == "30" else 7
        start = timezone.localdate() - timedelta(days=days-1)
        records = Day.objects.filter(date__gte=start).in_bulk()
        series = [records.get(d, Day(date=d)) for d in (start + timedelta(days=i) for i in range(days))]
        peak = max(1, *(d.hits for d in series))
        stats = {"公开文章": posts.count(), "累计阅读": posts.aggregate(n=Sum("views"))["n"] or 0,
                 "获赞": BlogPost.liked_by.through.objects.filter(blogpost__in=posts).count(),
                 "收藏": BlogPost.saved_by.through.objects.filter(blogpost__in=posts).count(),
                 "评论": comments.count(), "用户": users.count()}
        ctx.update(days=days, peak=peak, series=series, stats=stats, recent=posts[:5],
                   hits=sum(d.hits for d in series))
    elif section == "posts":
        q = request.GET.get("q", "").strip()[:150]
        ctx.update(items=posts.filter(Q(title__icontains=q) | Q(owner__username__icontains=q)),
                   query=q, categories=BlogPost.Category.choices)
    elif section == "comments":
        ctx["items"] = comments.reverse()
    elif section == "users":
        ctx["items"] = users
    elif section == "media":
        ctx["items"] = unused_photos()
        ctx["photos"] = PostImage.objects.filter(post__in=posts).select_related("post")
        ctx["covers"] = posts.exclude(cover_image="")
    return render(request, "blogs/dashboard.html", ctx)
