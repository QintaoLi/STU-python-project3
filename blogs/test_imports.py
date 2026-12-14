from io import BytesIO
from zipfile import ZipFile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from .models import BlogPost
from .rendering import render_post


class ImportTests(TestCase):
    def setUp(self):
        self.author = get_user_model().objects.create_user("author")
        self.post = BlogPost.objects.create(owner=self.author, title="笔记", text="测试")
        self.client.force_login(self.author)

    def test_multiline_math(self):
        self.post.text = r"""$x^2$

$\left\{
\begin{align}
a &= b\notag \\
c &= d
\end{align}
\right.$

$$y=2$$"""
        html = render_post(self.post)
        self.assertEqual(html.count('class="math"'), 3)
        self.assertIn(r"\begin{aligned}", html)
        self.assertNotIn(r"\notag", html)
        self.assertIn("a &amp;= b", html)

    def test_author_controls(self):
        url = reverse("detail", args=[self.post.pk])
        self.assertContains(self.client.get(url), "删除文章")
        self.assertContains(self.client.get(reverse("workspace")), "删除文章")
        self.client.force_login(get_user_model().objects.create_user("other"))
        self.assertNotContains(self.client.get(url), "删除文章")
        self.assertEqual(self.client.post(reverse("trash", args=[self.post.pk])).status_code, 404)
        self.post.refresh_from_db()
        self.assertFalse(self.post.in_trash)

    def test_archive_and_animation(self):
        gif, data = BytesIO(), BytesIO()
        Image.new("RGB", (8, 8), "blue").save(
            gif, "GIF", save_all=True, append_images=[Image.new("RGB", (8, 8), "red")])
        with ZipFile(data, "w") as z:
            z.writestr("笔记.md", "![动画](images/a.gif)")
            z.writestr("images/a.gif", gif.getvalue())
        payload = self.client.post(reverse("unpack"), {
            "archive": SimpleUploadedFile("a.zip", data.getvalue())}).json()
        self.assertEqual(payload["title"], "笔记")
        self.assertEqual(payload["images"][0]["type"], "image/gif")
        key = "photo-" + "b"*32
        import tempfile
        with tempfile.TemporaryDirectory() as tmp, self.settings(MEDIA_ROOT=tmp):
            self.client.post(reverse("edit", args=[self.post.pk]), {
                "title": "笔记", "text": f"前文\n\n![动画]({key})\n\n后文", "photo_key": key,
                "photos": SimpleUploadedFile("a.gif", gif.getvalue(), "image/gif")})
            self.post.refresh_from_db()
            html = render_post(self.post)
            self.assertLess(html.index("前文"), html.index("<img"))
            self.assertLess(html.index("<img"), html.index("后文"))
            with self.post.photos.get().file.open("rb") as stream, Image.open(stream) as image:
                self.assertEqual(image.n_frames, 2)

    def test_bad_zip(self):
        response = self.client.post(reverse("unpack"), {"archive": SimpleUploadedFile("x.zip", b"x")})
        self.assertEqual(response.status_code, 400)
