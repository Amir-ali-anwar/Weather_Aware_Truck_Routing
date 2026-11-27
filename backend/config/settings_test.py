"""Test settings: never reads backend/.env, so tests never see real credentials."""
import os

os.environ["DJANGO_SKIP_DOTENV"] = "true"
os.environ.setdefault("DJANGO_DEBUG", "true")
os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-key")

from config.settings import *  # noqa: E402,F401,F403
