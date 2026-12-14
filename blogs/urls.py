from django.urls import path
from django.contrib.sitemaps.views import sitemap
from . import dashboard, views, seo, imports

urlpatterns = [
    path("posts/import/", imports.unpack, name="unpack"),
    path("sitemap.xml", sitemap, {"sitemaps": {"pages": seo.Pages, "articles": seo.Articles}}, name="sitemap"),
    path("robots.txt", seo.robots, name="robots"),
    path("drafts/sync/", views.sync_draft, name="sync_draft"),
    path("drafts/<uuid:token>/discard/", views.discard_draft, name="discard_draft"),
    path("dashboard/", dashboard.panel, name="dashboard"),
    path("dashboard/<slug:section>/", dashboard.panel, name="panel"),
    path("posts/<int:pk>/markdown/", views.markdown_file, name="markdown_file"),
    path("", views.home, name="home"),
    path("archive/", views.archive, name="archive"),
    path("projects/", views.projects, name="projects"),
    path("timeline/", views.timeline, name="timeline"),
    path("mine/", views.workspace, name="workspace"),
    path("about/", views.about, name="about"),
    path("posts/preview/", views.preview, name="preview"),
    path("posts/<int:pk>/like/", views.react, {"kind": "like"}, name="like"),
    path("posts/<int:pk>/save/", views.react, {"kind": "save"}, name="save"),
    path("posts/<int:pk>/comments/", views.comment, name="comment"),
    path("posts/<int:pk>/comments/<int:comment_id>/delete/", views.delete_comment, name="delete_comment"),
    path("posts/new/", views.editor, name="new"),
    path("posts/<int:pk>/", views.detail, name="detail"),
    path("posts/<int:pk>/edit/", views.editor, name="edit"),
    path("posts/<int:pk>/trash/", views.toggle_trash, name="trash"),
    path("posts/<int:pk>/restore/", views.toggle_trash, {"restore": True}, name="restore"),
    path("media/posts/<str:filename>", views.image, name="image"),
]
