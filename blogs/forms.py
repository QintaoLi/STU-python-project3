import re
from io import BytesIO
from uuid import uuid4

from django import forms
from django.core.files.uploadedfile import SimpleUploadedFile, UploadedFile
from PIL import Image, ImageOps

from .models import BlogPost, Comment


# 仅处理本次上传的文件，编辑其他字段时保留原有图片。
def prepare_image(upload):
    if not isinstance(upload, UploadedFile):
        return upload
    if upload.size > 5 * 1024 * 1024 or upload.image.width * upload.image.height > 20000000:
        raise forms.ValidationError("图片应在 5 MB 和 2000 万像素以内。")
    try:
        upload.seek(0)
        with Image.open(upload) as source:
            # 动图按所有帧的总像素量限制开销，保留原文件以免转换时丢帧。
            if source.format == "GIF" and source.is_animated:
                if source.width * source.height * source.n_frames > 60000000 or source.n_frames > 600:
                    raise forms.ValidationError("动图过长，请压缩后上传。")
                upload.seek(0)
                return SimpleUploadedFile("animation.gif", upload.read(), "image/gif")
            image = ImageOps.exif_transpose(source)
            image.thumbnail((2048, 2048))
            data = BytesIO()
            image.convert("RGBA").save(data, "WEBP", quality=88)
    except (ValueError, OSError, Image.DecompressionBombError):
        raise forms.ValidationError("无法读取图片，请换一张图片。")
    return SimpleUploadedFile("image.webp", data.getvalue(), "image/webp")


class PostForm(forms.ModelForm):
    schedule = forms.DateTimeField(label="定时发布（北京时间）", required=False,
                                   widget=forms.DateTimeInput(attrs={"type": "datetime-local"}))

    class Meta:
        model = BlogPost
        fields = ("title", "category", "tags", "text", "cover_image", "illustration")
        widgets = {
            "tags": forms.TextInput(attrs={"placeholder": "OpenVLA，机器人"}),
            "title": forms.TextInput(attrs={"placeholder": "给文章起个标题", "autofocus": True}),
            "text": forms.Textarea(attrs={"placeholder": "写下想分享的内容……", "rows": 10}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].choices = [("", "选择分类（可选）"), *BlogPost.Category.choices]

    def clean_tags(self):
        tags = self.cleaned_data["tags"].replace("，", ",").split(",")
        unique = {}
        for tag in tags:
            tag = tag.strip().lstrip("#").strip()
            if tag:
                unique.setdefault(tag.casefold(), tag)
        return ",".join(unique.values())

    def clean_cover_image(self):
        return prepare_image(self.cleaned_data["cover_image"])

    def clean_illustration(self):
        return prepare_image(self.cleaned_data["illustration"])


class GalleryForm(forms.Form):
    """独立验证多图，后台和旧版单图表单仍可使用。"""
    def __init__(self, *args, post=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.existing = {photo.key: photo for photo in post.photos.all()} if post else {}

    def clean(self):
        files = self.files.getlist("photos")
        # 删除范围只包含当前文章已有的配图，不能通过外部标识删除其他文章的附件。
        self.remove = set(self.data.getlist("remove_photo")) & self.existing.keys()
        keys = self.data.getlist("photo_key") or ["photo-" + uuid4().hex for _ in files]
        if len(files) + len(self.existing) - len(self.remove) > 12:
            raise forms.ValidationError("每篇文章最多上传 12 张配图。")
        # 每个上传文件必须对应唯一标识，否则替换正文引用时会出现错配。
        if (len(keys) != len(files) or len(set(keys)) != len(keys)
                or any(not re.fullmatch(r"photo-[a-f0-9]{32}", key) or key in self.existing for key in keys)):
            raise forms.ValidationError("配图编号有冲突，请重新选择图片。")
        self.uploads = [(key, prepare_image(forms.ImageField().clean(file))) for key, file in zip(keys, files)]
        return self.cleaned_data

    def save(self, post):
        if self.remove:
            post.photos.filter(key__in=self.remove).delete()
        for key, file in self.uploads:
            post.photos.create(key=key, file=file)


class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ("text",)
        widgets = {"text": forms.Textarea(attrs={"rows": 3, "placeholder": "写下你的想法…", "aria-label": "评论内容"})}
