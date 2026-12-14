from datetime import timedelta
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import BlogPost, Comment, WritingDraft
from .rendering import render_post


class WritingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = get_user_model().objects.create_user("writer")
        cls.reader = get_user_model().objects.create_user("visitor")
        cls.article = BlogPost.objects.create(owner=cls.author, title="原题", text="公开正文")

    def setUp(self):
        self.client.force_login(self.author)
        self.token = str(uuid4())
        self.data = {"draft_token": self.token, "draft_version": "0",
                     "title": "新题", "text": "未公开的修改", "category": "life"}

    def sync(self, **fields):
        return self.client.post(reverse("sync_draft"), {**self.data, **fields})

    def test_home_intro_is_fixed(self):
        page = self.client.get(reverse("home"))
        self.assertContains(page, "深圳大学 · 人工智能专业<br>")
        self.assertContains(page, "在此分享我的所学、所思与所感")
        self.assertNotContains(page, "mailto:")
        self.assertNotContains(page, "次访问")
        self.assertNotContains(page, "篇文章")
        self.assertNotContains(page, "data-roles")
        self.assertNotContains(page, "学习记录 · 算法与机器人")

    def test_private_resume(self):
        self.assertEqual(self.sync(post=self.article.pk).json(), {"version": 1})
        path = reverse("edit", args=[self.article.pk]) + "?resume=" + self.token
        self.assertContains(self.client.get(path), "未公开的修改")
        self.client.force_login(self.reader)
        self.assertNotContains(self.client.get(reverse("workspace")), self.token)
        self.assertEqual(self.sync(post=self.article.pk, draft_version=1).status_code, 404)
        self.assertEqual(self.client.get(reverse("new")+"?resume="+self.token).status_code, 404)
        self.assertEqual(self.client.post(reverse("discard_draft", args=[self.token])).status_code, 404)
        public = self.client.get(reverse("detail", args=[self.article.pk]))
        self.assertContains(public, "公开正文")
        self.assertNotContains(public, "未公开的修改")

    def test_racing_windows(self):
        self.assertEqual(self.sync().status_code, 200)
        self.assertEqual(self.sync(draft_version=1, text="第二版").json(), {"version": 2})
        self.assertEqual(self.sync(draft_version=1).status_code, 409)
        self.assertContains(self.client.post(reverse("new"), dict(self.data, draft_version=1)), "此副本已更新")
        self.assertEqual(BlogPost.objects.count(), 1)
        self.assertEqual(WritingDraft.objects.get(pk=self.token).data["text"], "第二版")
        payload = dict(self.data, draft_version=2, text="第二版")
        self.assertEqual(self.client.post(reverse("new"), payload).status_code, 302)
        self.assertEqual(self.sync(draft_version=2).status_code, 409)
        self.assertNotContains(self.client.get(reverse("workspace")), self.token)
        self.client.post(reverse("new"), payload)
        self.assertEqual(BlogPost.objects.count(), 2)
        self.assertFalse(WritingDraft.objects.get(pk=self.token).data)

    def test_discard(self):
        self.sync()
        self.client.post(reverse("discard_draft", args=[self.token]))
        self.assertEqual(self.sync().status_code, 409)
        self.assertEqual(self.client.get(reverse("new")+"?resume="+self.token).status_code, 404)

    def test_reply(self):
        parent = Comment.objects.create(post=self.article, author=self.reader, text="原评论")
        other = BlogPost.objects.create(owner=self.reader, title="其他", text="其他")
        attrs = {"text": "回复内容", "parent": parent.pk}
        self.assertEqual(self.client.post(reverse("comment", args=[other.pk]), attrs).status_code, 404)
        self.client.post(reverse("comment", args=[self.article.pk]), attrs)
        child = Comment.objects.get(parent=parent)
        self.assertContains(self.client.get(reverse("detail", args=[self.article.pk])), "depth-1")
        self.client.force_login(self.reader)
        self.client.post(reverse("delete_comment", args=[self.article.pk, parent.pk]))
        child.refresh_from_db()
        self.assertIsNone(child.parent)

    def test_sitemap(self):
        for attrs in ({"is_draft": True}, {"in_trash": True},
                      {"publish_at": timezone.now() + timedelta(days=1)}):
            BlogPost.objects.create(owner=self.author, title="不可见", text="未发布", **attrs)
        page = self.client.get("/sitemap.xml")
        self.assertContains(page, "<loc>", count=6)
        self.assertContains(page, reverse("detail", args=[self.article.pk]))
        self.assertContains(self.client.get("/robots.txt"), "Sitemap: http://testserver/sitemap.xml")

    def test_content_cache(self):
        cache.clear()
        self.assertIn("公开正文", render_post(self.article, cache_public=True))
        self.article.text = "更正正文"
        self.assertIn("更正正文", render_post(self.article, cache_public=True))
        self.assertNotIn("公开正文", render_post(self.article, cache_public=True))
