"""Production settings for an HTTPS site served behind a trusted web server."""
import os

from django.core.exceptions import ImproperlyConfigured

if len(os.environ.get("DJANGO_SECRET_KEY", "")) < 50:
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY to a random secret of at least 50 characters.")
host = os.environ.get("DJANGO_HOST", "").strip()
if not host or any(ch in host for ch in "*/: ,") or host.startswith("."):
    raise ImproperlyConfigured("Set DJANGO_HOST to your website hostname without scheme or port.")

from .settings import *  # noqa: E402,F403

DEBUG = False
ALLOWED_HOSTS = [host]
STATIC_ROOT = BASE_DIR / "staticfiles"
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 3600
if os.environ.get("DJANGO_TRUST_PROXY") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
