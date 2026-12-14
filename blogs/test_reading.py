from datetime import datetime
from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .models import BlogPost, Comment, Milestone


class ReadingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.author = users.create_user("writer")
        cls.reader = users.create_user("guest")
        cls.other = users.create_user("other")
        cls.post = BlogPost.objects.create(owner=cls.author, title="测试文章", text="文章内容")
        cls.detail = reverse("detail", args=[cls.post.pk])

    def test_count_once_per_session_and_skip_owner(self):
        self.client.force_login(self.author)
        self.client.get(self.detail)
        self.post.refresh_from_db()
        self.assertEqual(self.post.views, 0)
        self.client.logout()
        for _ in range(2):
            self.client.get(self.detail)
        self.post.refresh_from_db()
        self.assertEqual(self.post.views, 1)
        self.client.force_login(self.reader)
        self.client.get(self.detail)
        self.assertEqual(BlogPost.objects.get().views, 1)
        Client().get(self.detail)
        self.assertEqual(BlogPost.objects.get().views, 2)

    def test_reactions_are_idempotent_and_personal(self):
        for route, relation in (("like", self.post.liked_by), ("save", self.post.saved_by)):
            url = reverse(route, args=[self.post.pk])
            self.client.logout()
            self.assertEqual(self.client.post(url).status_code, 302)
            self.client.force_login(self.reader)
            self.assertEqual(self.client.get(url).status_code, 405)
            for _ in range(2):
                self.client.post(url, {"state": "on"})
            self.assertEqual(list(relation.all()), [self.reader])
            if route == "save":
                self.assertContains(self.client.get(reverse("workspace")), self.post.title)
                self.client.force_login(self.other)
                self.assertNotContains(self.client.get(reverse("workspace")), self.post.title)
                self.client.force_login(self.reader)
            self.client.post(url, {"state": "off"})
            self.assertFalse(relation.exists())

    def test_comments_escaped_and_moderated(self):
        self.client.force_login(self.reader)
        url = reverse("comment", args=[self.post.pk])
        for invalid in ["   ", "字" * 501]:
            self.client.post(url, {"text": invalid})
        self.assertFalse(Comment.objects.exists())
        self.client.post(url, {"text": "<b>评论</b>", "author": self.author.pk})
        item = Comment.objects.get()
        self.assertEqual(item.author, self.reader)
        self.assertContains(self.client.get(self.detail), "&lt;b&gt;评论&lt;/b&gt;")
        remove = reverse("delete_comment", args=[self.post.pk, item.pk])
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(remove).status_code, 404)
        self.assertTrue(Comment.objects.exists())
        self.client.force_login(self.author)
        self.client.post(remove)
        self.assertFalse(Comment.objects.exists())

    def test_private_articles_do_not_leak(self):
        self.client.force_login(self.reader)
        self.post.saved_by.add(self.reader)
        for state in ("is_draft", "in_trash"):
            BlogPost.objects.update(**{state: True})
            for route in ("like", "save", "comment"):
                response = self.client.post(reverse(route, args=[self.post.pk]), {"text": "测试"})
                self.assertEqual(response.status_code, 404)
            for route in ("workspace", "archive", "timeline", "home"):
                self.assertNotContains(self.client.get(reverse(route)), self.post.title)
            BlogPost.objects.update(**{state: False})

    def test_preview_is_private_and_does_not_save(self):
        self.client.force_login(self.reader)
        url = reverse("preview")
        data = {"post": self.post.pk, "text": "## 标题\n\n**示例** $x$\n\n<script>bad()</script>"}
        self.assertEqual(self.client.post(url, data).status_code, 404)
        self.client.force_login(self.author)
        result = self.client.post(url, data)
        self.assertContains(result, "<strong>示例</strong>")
        self.assertContains(result, '<span class="math">x</span>')
        self.assertNotContains(result, "<script>")
        self.assertEqual(BlogPost.objects.get().text, "文章内容")

    def test_timeline_uses_all_six_profile_awards_once(self):
        honors = [
            ("2026 机器人技能大赛", "一等奖 · 队长"),
            ("ROBOTAC", "全国二等奖"),
            ("睿抗机器人开发者大赛", "全国三等奖 · 队长"),
            ("蓝桥杯 C/C++ 程序设计大学 B 组", "全国三等奖"),
            ("深圳大学学习之星", "二等奖"),
            ("深圳大学双创之星", "三等奖"),
        ]
        self.assertFalse(Milestone.objects.filter(year=2025, title="入读深圳大学").exists())
        page = self.client.get(reverse("timeline"), {"show": "events"})
        self.assertEqual([(row["event"].title, row["event"].description)
                          for row in page.context["entries"] if "event" in row], honors)
        self.assertNotContains(page, "入读深圳大学")
        for name, award in honors:
            self.assertContains(page, f"<h3>{name}</h3>", count=1)
            self.assertContains(page, f"<p>{award}</p>")

    def test_only_2026_is_visible_in_timeline(self):
        Milestone.objects.create(year=2025, title="往年事件")
        Milestone.objects.create(year=2027, title="其他年份事件")
        for year in [2025, 2026, 2027]:
            stamp = timezone.make_aware(datetime(year, 1, 1, 0, 15))
            BlogPost.objects.filter(pk=self.post.pk).update(date_added=stamp)
            for show in ("posts", "all", "events"):
                page = self.client.get(reverse("timeline"), {"show": show})
                self.assertNotContains(page, "往年事件")
                self.assertNotContains(page, "其他年份事件")
                if year == 2026:
                    self.assertContains(page, self.post.title)
                else:
                    self.assertNotContains(page, self.post.title)
            self.assertContains(self.client.get(reverse("archive")), self.post.title)

    def test_unified_timeline(self):
        Milestone.objects.create(year=2026, month=4, title="新成长事件")
        url = reverse("timeline")
        events = self.client.get(url, {"show": "events"})
        self.assertContains(events, "新成长事件")
        self.assertNotContains(events, "轨迹类型")
        self.assertContains(self.client.get(url, {"show": "posts"}), "新成长事件")

    @staticmethod
    def upload():
        data = BytesIO()
        Image.new("RGB", (11, 11)).save(data, "PNG")
        return SimpleUploadedFile("upload.png", data.getvalue(), "image/png")

    def test_gallery_positions_removal_and_access(self):
        self.client.force_login(self.author)
        key1, key2 = "photo-" + "1" * 32, "photo-" + "2" * 32
        with TemporaryDirectory() as temp, self.settings(MEDIA_ROOT=temp):
            url = reverse("edit", args=[self.post.pk])
            data = {"title": "相册", "text": f"![第二张]({key2})\n\n中间文字",
                    "action": "draft", "photos": [self.upload(), self.upload()], "photo_key": [key1, key2]}
            self.client.post(url, data)
            first, second = self.post.photos.all()
            page = self.client.get(self.detail).content.decode()
            self.assertLess(page.index(second.file.url), page.index("中间文字"))
            self.assertLess(page.index("中间文字"), page.index(first.file.url))
            self.client.force_login(self.reader)
            self.assertEqual(self.client.get(first.file.url).status_code, 404)
            self.client.force_login(self.author)
            self.client.post(url, {"title": "相册", "text": "公开", "remove_photo": key2})
            self.client.logout()
            self.assertEqual(self.client.get(second.file.url).status_code, 404)
            response = self.client.get(first.file.url)
            self.assertEqual(response.status_code, 200)
            response.close()
            BlogPost.objects.update(in_trash=True)
            self.assertEqual(self.client.get(first.file.url).status_code, 404)

    def test_invalid_gallery_does_not_publish(self):
        self.client.force_login(self.author)
        data = {"title": "相册", "text": "正文", "photos": [self.upload(), SimpleUploadedFile("bad.png", b"bad")]}
        response = self.client.post(reverse("new"), data)
        self.assertTrue(response.context["gallery"].errors)
        self.assertEqual(BlogPost.objects.count(), 1)

    def test_excerpt_omits_markdown_and_code(self):
        self.post.text = "## 笔记\n\n**说明**\n\n```python\nprint(1)\n```\n![示例](attachment)"
        self.assertEqual(self.post.excerpt, "说明")
