from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .dashboard import SECTIONS
from .models import BlogPost, Comment, Day, Milestone, Project, SiteProfile


class PanelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.admin = users.create_superuser("boss")
        cls.author = users.create_user("writer")
        cls.post = BlogPost.objects.create(title="原创", text="文字", owner=cls.author)
        cls.detail = reverse("detail", args=[cls.post.pk])
        cls.edit = reverse("edit", args=[cls.post.pk])

    def test_private_dashboard(self):
        self.assertEqual(self.client.get("/dashboard/").status_code, 302)
        self.client.force_login(self.author)
        self.assertNotContains(self.client.get("/"), "管理中心")
        for key in SECTIONS:
            url = reverse("panel", args=[key])
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(self.client.post(url, {"action": "save"}).status_code, 403)
        self.client.force_login(self.admin)
        for key in SECTIONS:
            self.assertEqual(self.client.get(reverse("panel", args=[key])).status_code, 200)

    def test_pin_without_editing(self):
        self.client.force_login(self.admin)
        self.client.post("/dashboard/posts/", {"id": self.post.pk, "action": "pin"})
        self.client.post("/dashboard/posts/", {"selected": [self.post.pk], "action": "category", "category": "life"})
        self.post.refresh_from_db()
        self.assertTrue(self.post.pinned)
        self.assertFalse(self.post.category)
        self.assertEqual(self.client.post(self.edit, {"title":"替换", "text":"改动"}).status_code, 403)
        self.assertEqual(self.client.get(reverse("markdown_file", args=[self.post.pk])).status_code, 404)

    def test_schedule_and_history(self):
        self.client.force_login(self.author)
        schedule = (timezone.localtime() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
        self.client.post(self.edit, {"title":"预约文章","text":"正文","schedule":schedule})
        self.post.refresh_from_db()
        self.assertTrue(self.post.scheduled)
        self.assertEqual(self.post.versions.get().data["title"], "原创")
        self.assertContains(self.client.get("/mine/"), "预约文章")
        self.client.logout()
        for path in ("/", "/timeline/", "/archive/"):
            self.assertNotContains(self.client.get(path), "预约文章")
        self.assertEqual(self.client.get(self.detail).status_code, 404)
        BlogPost.objects.update(publish_at=timezone.now()-timedelta(minutes=1))
        self.assertContains(self.client.get(self.detail), "预约文章")

    def test_milestone_sync(self):
        self.client.force_login(self.admin)
        data = {"action":"save","title":"一项荣誉","description":"一等奖","year":2026,"honor":"on"}
        self.client.post("/dashboard/events/", data)
        for path in ("/about/", "/timeline/"):
            self.assertContains(self.client.get(path), "一项荣誉")
        self.client.post("/dashboard/events/", {"action":"delete","id":Milestone.objects.get(title="一项荣誉").pk})
        self.assertNotContains(self.client.get("/about/"), "一项荣誉")

    def test_public_profile_and_project(self):
        self.client.force_login(self.admin)
        self.client.post("/dashboard/projects/", {"action":"save","name":"项目甲","summary":"说明","url":"https://example.org"})
        self.assertContains(self.client.get("/projects/"), "项目甲")
        self.client.post("/dashboard/settings/", {"action":"save","intro":"新的首页","name":"作者","bio":"简介",
                                                   "email":"test@example.org","year":2026})
        self.assertContains(self.client.get("/"), "新的首页")
        self.assertContains(self.client.get("/about/"), "test@example.org")

    def test_public_visit_and_comment(self):
        self.client.get("/")
        self.client.get(self.detail)
        day = Day.objects.get()
        self.assertEqual((day.hits,day.reads),(2,1))
        self.client.force_login(self.admin)
        self.client.get("/")
        day.refresh_from_db()
        self.assertEqual(day.hits,2)
        item = Comment.objects.create(post=self.post,author=self.author,text="评论")
        self.client.post("/dashboard/comments/", {"id":item.pk, "action":"delete"})
        self.assertFalse(Comment.objects.exists())

    def test_stats_and_access_for_admin(self):
        self.client.force_login(self.admin)
        self.client.get(self.detail)
        self.post.refresh_from_db()
        self.assertEqual(self.post.views, 0)
        self.assertFalse(Day.objects.exists())
        response = self.client.get("/dashboard/?days=30")
        self.assertEqual(len(response.context["series"]), 30)
        self.assertEqual(self.client.post("/dashboard/users/", {"action":"disable","id":self.admin.pk}).status_code, 404)

    def test_private_draft_hidden_in_panel(self):
        BlogPost.objects.update(is_draft=True)
        self.client.force_login(self.admin)
        self.assertNotContains(self.client.get("/dashboard/posts/"), self.post.title)
        response = self.client.post("/dashboard/posts/", {"action":"pin","id":self.post.pk})
        self.assertEqual(response.status_code, 404)

    def test_pagination_and_filter(self):
        BlogPost.objects.bulk_create([BlogPost(title=f"论文分享{i}",text="内容",category="papers",owner=self.author)
                                      for i in range(10)])
        url="/archive/?category=papers&q=论文&page=2"
        self.assertEqual(len(self.client.get(url).context["posts"]),2)
        self.assertEqual(len(self.client.get("/").context["posts"]),11)
