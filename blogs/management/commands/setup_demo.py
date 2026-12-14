"""Create two local accounts on an empty database without publishing posts."""
import secrets

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from blogs.models import BlogPost


class Command(BaseCommand):
    help = "仅在空库创建 QintaoLi 管理员和 user 普通用户，不发布文章"

    def handle(self, **options):
        users = get_user_model().objects
        passwords = {name: secrets.token_urlsafe(15) for name in ("QintaoLi", "user")}
        with transaction.atomic():
            if users.exists() or BlogPost.objects.exists():
                raise CommandError("已有账号或博文，未修改数据库。")
            users.create_superuser("QintaoLi", password=passwords["QintaoLi"])
            users.create_user("user", password=passwords["user"])

        self.stdout.write("请保存以下本地账号和随机密码")
        for name, password in passwords.items():
            self.stdout.write(f"{name}  {password}")
