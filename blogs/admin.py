from django.contrib import admin

from .forms import PostForm
from .models import BlogPost, Milestone


@admin.register(BlogPost)
class BlogPostAdmin(admin.ModelAdmin):
    form = PostForm
    list_display = ("title", "category", "owner", "date_added", "is_draft", "in_trash")
    list_filter = ("category", "is_draft", "in_trash")
    search_fields = ("title", "text", "tags")
    fields = (*PostForm.Meta.fields, "is_draft", "in_trash")

    def get_queryset(self, request):
        posts = super().get_queryset(request)
        return posts.published() | posts.filter(owner=request.user)

    def save_model(self, request, obj, form, change):
        if not change:
            obj.owner = request.user
        super().save_model(request, obj, form, change)

    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) and (
            obj is None or request.user.pk == obj.owner_id
        )

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Milestone)
class MilestoneAdmin(admin.ModelAdmin):
    list_display = ("title", "year", "month", "honor")
    list_filter = ("year", "honor")
