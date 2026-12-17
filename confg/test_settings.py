"""Изолированное тестирование ORM и API на SQLite, без изменения рабочей БД.

PostGIS и MobilityDB проверяются отдельными тестами на PostgreSQL.
"""
import os

os.environ.setdefault("DJANGO_SECRET_KEY", "coldchain-isolated-test-secret")
from .settings import *  # noqa: F401,F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
ALLOWED_HOSTS = ["testserver", "localhost"]
