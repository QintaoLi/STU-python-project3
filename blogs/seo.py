from django.contrib.sitemaps import Sitemap
from django.http import HttpResponse
from django.urls import reverse

from .models import BlogPost


class Pages(Sitemap):
    def items(self):
        return ["home", "about", "projects", "timeline", "archive"]

    def location(self, item):
        return reverse(item)


class Articles(Sitemap):
    def items(self):
        return BlogPost.objects.published().only("pk", "updated", "publish_at")

    def location(self, item):
        return reverse("detail", args=[item.pk])

    def lastmod(self, item):
        return max(item.updated, item.publish_at)


def robots(request):
    sitemap = request.build_absolute_uri(reverse("sitemap"))
    private = ["admin", "dashboard", "drafts", "mine", "login", "logout", "posts/new", "posts/preview"]
    rules = "".join(f"Disallow: /{path}/\n" for path in private)
    return HttpResponse(f"User-agent: *\n{rules}Sitemap: {sitemap}\n", content_type="text/plain")
