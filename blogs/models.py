import re
from uuid import uuid4

from django.core.validators import MaxValueValidator, MinValueValidator

from django.conf import settings
from django.db import models
from django.utils import timezone


# 使用随机文件名，避免不同文章上传同名图片时相互覆盖。
def image_path(instance, filename):
    ext = "gif" if filename.lower().endswith(".gif") else "webp"
    return f"posts/{uuid4().hex}.{ext}"


class PostQuerySet(models.QuerySet):
    # 按查询时刻判断定时发布，无需后台任务定时切换状态。
    def published(self):
        return self.filter(is_draft=False, in_trash=False, publish_at__lte=timezone.now())

    # 作者可预览自己的草稿和定时文章；回收站内容不通过详情页展示。
    def readable_by(self, user):
        if not user.is_authenticated:
            return self.published()
        return self.filter(in_trash=False).filter(models.Q(is_draft=False, publish_at__lte=timezone.now()) | models.Q(owner=user))


class BlogPost(models.Model):
    class Category(models.TextChoices):
        AI = "ai", "人工智能"
        EMBODIED = "embodied", "具身智能"
        PAPERS = "papers", "论文分享"
        ALGORITHMS = "algorithms", "算法学习"
        CONTESTS = "contests", "竞赛记录"
        PROJECTS = "projects", "项目实践"
        LIFE = "life", "生活感悟"

    objects = PostQuerySet.as_manager()
    title = models.CharField("标题", max_length=200)
    category = models.CharField("分类", max_length=16, choices=Category, blank=True, default="")
    tags = models.CharField("标签", max_length=150, blank=True, help_text="用逗号分隔，例如 OpenVLA，机器人")
    cover_image = models.ImageField("封面", upload_to=image_path, blank=True)
    illustration = models.ImageField("正文配图", upload_to=image_path, blank=True)
    is_draft = models.BooleanField("草稿", default=False)
    in_trash = models.BooleanField("已移至回收站", default=False)
    text = models.TextField("正文")
    pinned = models.BooleanField("首页精选", default=False)
    publish_at = models.DateTimeField("发布时间", default=timezone.now)
    updated = models.DateTimeField("修改时间", auto_now=True)

    @property
    def scheduled(self):
        return not self.is_draft and self.publish_at > timezone.now()

    @property
    def public(self):
        return not (self.is_draft or self.in_trash or self.scheduled)

    @property
    def words(self):
        return len(self.text.translate({ord(c): None for c in " \n\r\t"}))

    @property
    def minutes(self):
        return max(1, (self.words + 349) // 350)

    views = models.PositiveIntegerField("阅读量", default=0, editable=False)
    liked_by = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="liked_posts", blank=True)
    saved_by = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="saved_posts", blank=True)
    date_added = models.DateTimeField("创建时间", auto_now_add=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                              related_name="posts", verbose_name="作者")

    class Meta:
        ordering = ["-date_added", "-pk"]
        verbose_name = verbose_name_plural = "博文"

    def __str__(self):
        return self.title

    @property
    def tag_list(self):
        return self.tags.split(",") if self.tags else []

    @property
    def excerpt(self):
        # 过滤代码、链接地址和标记，保留可读的段落。
        content = re.sub(r"(?ms)^\s*```.*?(?:^```|\Z)", "", self.text[:3000])
        content = re.sub(r"!\[[^]]*\]\([^)]*\)", "", content)
        content = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", content)
        lines = [line.strip() for line in content.splitlines() if not line.lstrip().startswith("#")]
        plain = re.sub(r"[\x60*_~>|]", "", " ".join(lines))
        plain = " ".join(plain.split())
        return plain[:95] + ("…" if len(plain) > 95 else "")

    @property
    def cover(self):
        """按主题复用本地插画，文章数量不受封面数量限制。"""
        if self.category == self.Category.LIFE:
            return "cup"
        if self.category in (self.Category.PAPERS, self.Category.EMBODIED, self.Category.AI):
            return "robot"
        if any(word in self.title for word in ("寻物", "项目", "开发")):
            return "box"
        if any(word in self.title for word in ("水杯", "哈希", "生活")):
            return "cup"
        if any(word in self.title.lower() for word in ("vla", "机器人", "机械臂")):
            return "robot"
        return ("box", "cup", "robot")[(self.pk or 0) % 3]


# 正文使用稳定的图片标识引用附件，文件存储路径与 Markdown 内容分离。
class PostImage(models.Model):
    post = models.ForeignKey(BlogPost, related_name="photos", on_delete=models.CASCADE)
    key = models.CharField(max_length=40)
    file = models.ImageField(upload_to=image_path)

    class Meta:
        ordering = ["pk"]
        constraints = [models.UniqueConstraint(fields=["post", "key"], name="unique_photo_per_post")]


# 自动保存的编辑副本与正式文章分开存储，避免未提交的修改直接公开。
class WritingDraft(models.Model):
    token = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    post = models.ForeignKey(BlogPost, null=True, on_delete=models.CASCADE)
    version = models.PositiveIntegerField(default=1)
    data = models.JSONField(default=dict)
    closed = models.BooleanField(default=False)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated"]


class Comment(models.Model):
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="replies")
    post = models.ForeignKey(BlogPost, related_name="comments", on_delete=models.CASCADE)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    text = models.CharField("评论", max_length=500)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created", "pk"]
        verbose_name = verbose_name_plural = "评论"


class Milestone(models.Model):
    honor = models.BooleanField("同步到竞赛与荣誉", default=False)
    year = models.PositiveSmallIntegerField("年份", validators=[MinValueValidator(1900), MaxValueValidator(9999)])
    month = models.PositiveSmallIntegerField("月份", null=True, blank=True,
                                             validators=[MinValueValidator(1), MaxValueValidator(12)])
    title = models.CharField("事件", max_length=100)
    description = models.TextField("说明", blank=True)

    class Meta:
        ordering = ["-year", "-month", "-pk"]
        verbose_name = verbose_name_plural = "成长事件"

    def __str__(self):
        return self.title


class SiteProfile(models.Model):
    name = models.CharField("姓名", max_length=40, default="李钦涛")
    roles = models.CharField("首页轮播短句", max_length=180, blank=True,
                             default="深圳大学 · 人工智能专业|研究兴趣 · 具身智能与空间智能|学习记录 · 算法与机器人",
                             help_text="用竖线分隔，留空使用专业信息")
    intro = models.CharField("首页简介", max_length=90, default="在此分享我的所学、所思与所感")
    bio = models.TextField("关于本人", default="我对人工智能、机器人和算法设计感兴趣，尤其喜欢研究具身智能。")
    email = models.EmailField("电子邮箱", default="2025681009@mails.szu.edu.cn")
    github = models.URLField("GitHub 链接", blank=True, default="https://github.com/QintaoLi")
    year = models.PositiveSmallIntegerField("轨迹年份", default=2026, validators=[MinValueValidator(1900), MaxValueValidator(9999)])


class Project(models.Model):
    name = models.CharField("项目名称", max_length=80)
    english = models.CharField("英文名", max_length=80, blank=True)
    url = models.URLField("访问链接")
    summary = models.TextField("简介")
    features = models.TextField("功能介绍", blank=True, help_text="每行一项，用竖线分隔标题和说明")

    @property
    def rows(self):
        return [(line.partition("|")[0], line.partition("|")[2]) for line in self.features.splitlines() if line.strip()]


class Day(models.Model):
    date = models.DateField(primary_key=True)
    hits = models.PositiveIntegerField(default=0)
    reads = models.PositiveIntegerField(default=0)


# 记录修改前的字段快照，供编辑器查看历史版本。
class Revision(models.Model):
    post = models.ForeignKey(BlogPost, related_name="versions", on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    data = models.JSONField()
