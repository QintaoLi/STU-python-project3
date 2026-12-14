from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import BlogPost


class BlogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.author = users.create_user("mina")
        cls.reader = users.create_user("kai")
        cls.post = BlogPost.objects.create(title="记录", text="正文", owner=cls.author)
        cls.detail = reverse("detail", args=[cls.post.pk])
        cls.edit = reverse("edit", args=[cls.post.pk])
        cls.new = reverse("new")

    def test_public_index_and_detail(self):
        recent = BlogPost.objects.create(title="新文", text="内容", owner=self.reader)
        response = self.client.get(reverse("home"))
        self.assertEqual(list(response.context["posts"]), [recent, self.post])
        self.assertContains(response, "<time", count=2)
        self.assertContains(self.client.get(self.detail), "正文")

    def test_guest_must_login(self):
        for path in (self.new, self.edit):
            for method in (self.client.get, self.client.post):
                self.assertRedirects(method(path), reverse("login") + "?next=" + path)
        self.assertEqual(BlogPost.objects.count(), 1)

    def test_only_current_user_owns_new_post(self):
        self.client.force_login(self.reader)
        self.assertIsNone(self.client.get(self.new).context["form"]["title"].value())
        response = self.client.post(self.new, {"title": "记录", "text": "同名",
                                               "owner": self.author.pk})
        post = BlogPost.objects.get(text="同名")
        self.assertEqual(post.owner, self.reader)
        self.assertRedirects(response, reverse("detail", args=[post.pk]))
        self.assertEqual(BlogPost.objects.count(), 2)

    def test_edit_preloads_and_updates_in_place(self):
        self.client.force_login(self.author)
        form = self.client.get(self.edit).context["form"]
        self.assertEqual(form["title"].value(), self.post.title)
        self.assertEqual(form["text"].value(), self.post.text)
        created = self.post.date_added
        response = self.client.post(self.edit, {"title": "新标题", "text": "修改",
                                                "owner": self.reader.pk})
        self.assertRedirects(response, self.detail)
        self.post.refresh_from_db()
        self.assertEqual((self.post.title, self.post.text), ("新标题", "修改"))
        self.assertEqual((self.post.date_added, self.post.owner), (created, self.author))
        self.assertEqual(BlogPost.objects.count(), 1)

    def test_others_cannot_open_or_submit_editor(self):
        self.client.force_login(self.reader)
        self.assertNotContains(self.client.get(self.detail), self.edit)
        self.assertEqual(self.client.get(self.edit).status_code, 403)
        response = self.client.post(self.edit, {"title": "改名", "text": "修改"})
        self.assertEqual(response.status_code, 403)
        self.post.refresh_from_db()
        self.assertEqual((self.post.title, self.post.text), ("记录", "正文"))

    def test_invalid_forms_do_not_write(self):
        self.client.force_login(self.author)
        for path in (self.new, self.edit):
            response = self.client.post(path, {"title": "   ", "text": "内容"})
            self.assertTrue(response.context["form"].errors)
        self.post.refresh_from_db()
        self.assertEqual(self.post.text, "正文")
        self.assertEqual(BlogPost.objects.count(), 1)

    def test_admin_can_publish_but_cannot_edit_others(self):
        admin = get_user_model().objects.create_superuser("admin")
        self.client.force_login(admin)
        self.client.post(reverse("admin:blogs_blogpost_add"), {"title": "后台", "text": "测试"})
        self.assertEqual(BlogPost.objects.get(title="后台").owner, admin)
        url = reverse("admin:blogs_blogpost_change", args=[self.post.pk])
        self.assertEqual(self.client.post(url, {"title": "改名", "text": "修改"}).status_code, 403)

    def test_missing_post(self):
        self.client.force_login(self.author)
        for route in ("detail", "edit"):
            self.assertEqual(self.client.get(reverse(route, args=[999])).status_code, 404)

    def test_logout_revokes_edit_access(self):
        self.client.force_login(self.author)
        self.client.post(reverse("logout"))
        self.assertRedirects(self.client.get(self.edit), reverse("login") + "?next=" + self.edit)


class ProjectPageTests(TestCase):
    def test_projects_is_public_and_in_navigation(self):
        projects = reverse("projects")
        self.assertContains(self.client.get(reverse("home")), f'href="{projects}"')
        page = self.client.get(projects)
        self.assertTemplateUsed(page, "blogs/projects.html")
        self.assertContains(page, f'href="{projects}" aria-current="page"')
        self.assertContains(page, "LiyuanFinder")
        self.assertContains(page, 'href="https://荔园寻物通.szu.best/"')
        self.assertNotContains(page, "liyuanfinder.webp")
        self.assertNotContains(page, "<figure")
        self.assertContains(page, '<img ', count=1)  # 全站导航的荔枝标志

    def test_profile_keeps_bio_without_project(self):
        page = self.client.get(reverse("about"))
        for removed in ("项目经历", "荔园寻物通", "liyuanfinder.webp"):
            self.assertNotContains(page, removed)
        for heading in ("研究兴趣", "竞赛与荣誉", "技术与技能", "联系我"):
            self.assertContains(page, heading)
