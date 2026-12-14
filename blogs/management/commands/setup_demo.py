"""为本地权限演示创建两个由操作者命名的账号。"""
from getpass import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from blogs.models import BlogPost


class Command(BaseCommand):
    help = "在空数据库中交互式创建管理员和普通用户，分别设置用户名和密码"

    def check_empty(self):
        if get_user_model().objects.exists() or BlogPost.objects.exists():
            raise CommandError("已有账号或博文，未修改数据库。")

    def read_account(self, role):
        try:
            form = UserCreationForm(data={
                "username": input(f"{role}用户名：").strip(),
                "password1": getpass(f"{role}密码："),
                "password2": getpass("再次输入密码："),
            })
        except (EOFError, KeyboardInterrupt):
            raise CommandError("已取消，未创建账号。") from None
        if not form.is_valid():
            raise CommandError(form.errors.as_text())
        return form.save(commit=False)

    def handle(self, **options):
        self.check_empty()
        admin = self.read_account("管理员")
        member = self.read_account("普通用户")
        if admin.username.casefold() == member.username.casefold():
            raise CommandError("两个账号的用户名必须不同，未创建账号。")
        admin.is_staff = admin.is_superuser = True

        # 等待输入期间不占用数据库事务，写入时再次确认数据库为空。
        with transaction.atomic():
            self.check_empty()
            admin.save()
            member.save()
        self.stdout.write(self.style.SUCCESS("两个账号已创建，请使用各自设置的用户名和密码登录。"))
