from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from .models import BlogPost


class JournalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = get_user_model().objects.create_user("author")
        cls.reader = get_user_model().objects.create_user("reader")

    def setUp(self):
        self.client.force_login(self.author)

    def test_categories_and_editor(self):
        labels = ["人工智能", "具身智能", "论文分享", "算法学习", "竞赛记录", "项目实践", "生活感悟"]
        self.assertEqual(BlogPost.Category.labels, labels)
        for route in ("new", "archive"):
            response = self.client.get(reverse(route))
            for label in labels:
                self.assertContains(response, label, count=1)
        self.client.post(reverse("new"), {
            "title": "读书", "text": "笔记", "category": "papers", "tags": "VLA， #OpenVLA, vla"
        })
        post = BlogPost.objects.get()
        self.assertEqual(post.tags, "VLA,OpenVLA")
        self.assertContains(self.client.get(reverse("detail", args=[post.pk])), "论文分享")
        edit = reverse("edit", args=[post.pk])
        self.assertEqual(self.client.get(edit).context["form"]["category"].value(), "papers")
        self.client.post(edit, {"title": "读书", "text": "感悟", "category": "life"})
        post.refresh_from_db()
        self.assertEqual(post.get_category_display(), "生活感悟")
        self.assertContains(self.client.get(reverse("home")), "生活感悟")

    def test_combined_filters_and_sort(self):
        def add(name, category, tags):
            return BlogPost.objects.create(title=name, owner=self.author, category=category,
                                           tags=tags, text="观察")
        first = add("一", "papers", "VLA,Python")
        last = add("二", "papers", "机器人,VLA")
        add("三", "life", "VLA")
        add("四", "papers", "OpenVLA")
        filters = {"category": "papers", "tag": "vla", "q": "观察", "sort": "oldest"}
        response = self.client.get(reverse("archive"), filters)
        self.assertEqual(list(response.context["posts"]), [first, last])
        filters.update(q="无匹配")
        self.assertContains(self.client.get(reverse("archive"), filters), "没有符合条件")

    def test_draft_only_visible_to_author(self):
        self.client.post(reverse("new"), {"title": "私密文章", "text": "正文", "action": "draft"})
        post = BlogPost.objects.get()
        self.assertTrue(post.is_draft)
        self.assertContains(self.client.get(reverse("workspace")), post.title)
        for reader in (self.reader, None):
            if reader:
                self.client.force_login(reader)
            else:
                self.client.logout()
            for route in ("home", "archive", "timeline"):
                self.assertNotContains(self.client.get(reverse(route)), post.title)
            self.assertEqual(self.client.get(reverse("detail", args=[post.pk])).status_code, 404)
        self.client.force_login(self.author)
        self.client.post(reverse("edit", args=[post.pk]), {"title": post.title, "text": post.text,
                                                            "action": "publish"})
        self.client.logout()
        self.assertContains(self.client.get(reverse("home")), post.title)

    def test_trash_and_restore_are_owner_only(self):
        post = BlogPost.objects.create(owner=self.author, title="文稿", text="正文")
        trash = reverse("trash", args=[post.pk])
        restore = reverse("restore", args=[post.pk])
        self.assertEqual(self.client.get(trash).status_code, 405)
        self.client.force_login(self.reader)
        self.assertEqual(self.client.post(trash).status_code, 404)
        self.client.force_login(self.author)
        self.assertRedirects(self.client.post(trash), reverse("workspace"))
        self.assertFalse(BlogPost.objects.published().exists())
        self.client.force_login(self.reader)
        self.assertEqual(self.client.post(restore).status_code, 404)
        self.client.force_login(self.author)
        self.client.post(restore)
        self.assertEqual(BlogPost.objects.published().get(), post)

    def test_attachment_follows_visibility(self):
        buf = BytesIO()
        Image.new("RGB", (12, 10)).save(buf, "PNG")
        with TemporaryDirectory() as directory, self.settings(MEDIA_ROOT=directory):
            self.client.post(reverse("new"), {
                "title": "图片", "text": "![插图](attachment)", "action": "draft",
                "illustration": SimpleUploadedFile("photo.png", buf.getvalue(), "image/png")
            })
            post = BlogPost.objects.get()
            path = post.illustration.url
            self.assertContains(self.client.get(reverse("detail", args=[post.pk])), path, count=1)
            response = self.client.get(path)
            self.assertEqual(response["Content-Type"], "image/webp")
            response.close()
            self.client.logout()
            self.assertEqual(self.client.get(path).status_code, 404)

    def test_markdown_is_escaped_and_formulas_are_preserved(self):
        post = BlogPost.objects.create(owner=self.author, title="分享",
            text="## 标题\n\n**加粗** $x^2$\n\n<script>alert(1)</script>\n\n```python\nprint(42)\n```")
        page = self.client.get(reverse("detail", args=[post.pk]))
        self.assertContains(page, "<strong>加粗</strong>")
        self.assertContains(page, '<span class="math">x^2</span>')
        self.assertContains(page, "复制代码")
        self.assertNotContains(page, "<script>alert(1)</script>")

    def test_admin_category(self):
        admin = get_user_model().objects.create_superuser("admin")
        self.client.force_login(admin)
        self.client.post(reverse("admin:blogs_blogpost_add"),
                         {"title": "后台", "text": "测试", "category": "life", "tags": "a，b"})
        post = BlogPost.objects.get()
        self.assertEqual((post.owner, post.category, post.tags), (admin, "life", "a,b"))
