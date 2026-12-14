from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command, CommandError
from django.test import TestCase


class DemoAccountsTest(TestCase):
    def create_accounts(self, names):
        output = StringIO()
        passwords = ["River!27.Fog", "Hill!83.Rain"]
        with patch("builtins.input", side_effect=names), patch(
            "blogs.management.commands.setup_demo.getpass",
            side_effect=[value for value in passwords for _ in range(2)],
        ):
            call_command("setup_demo", stdout=output)
        for password in passwords:
            self.assertNotIn(password, output.getvalue())
        return passwords

    def test_custom_names_login_and_permissions(self):
        names = ["owner_demo", "reader_demo"]
        passwords = self.create_accounts(names)
        for index, name in enumerate(names):
            self.assertTrue(self.client.login(username=name, password=passwords[index]))
            account = get_user_model().objects.get(username=name)
            self.assertEqual(account.is_superuser, index == 0)
            self.assertEqual(account.is_staff, index == 0)
            self.client.logout()
        with self.assertRaises(CommandError):
            call_command("setup_demo")
        self.assertEqual(get_user_model().objects.count(), 2)

    def test_duplicate_names_leave_database_empty(self):
        with self.assertRaises(CommandError):
            self.create_accounts(["writer", "Writer"])
        self.assertFalse(get_user_model().objects.exists())
