"""Django settings: environment → Django settings + one typed AppConfig (BA-6).

Stateless API: no database, no sessions, no auth (D-008, BA-11).
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

from trips.config import ConfigError, load_app_config, parse_bool

BASE_DIR = Path(__file__).resolve().parent.parent

# backend/.env is git-ignored. Real environment variables always win (override=False).
if not parse_bool(os.environ.get("DJANGO_SKIP_DOTENV", "false")):
    load_dotenv(BASE_DIR / ".env", override=False)

# Strip accidental whitespace around variable names (e.g. "Api_key =…").
ENV: dict[str, str] = {k.strip(): v for k, v in os.environ.items()}

APP_CONFIG = load_app_config(ENV)
DEBUG = APP_CONFIG.debug

SECRET_KEY = ENV.get("DJANGO_SECRET_KEY", "").strip()
if not SECRET_KEY:
    if not DEBUG:
        raise ConfigError("DJANGO_SECRET_KEY is required when DJANGO_DEBUG=false")
    SECRET_KEY = "dev-only-insecure-key"  # never used in production (startup fails above)

ALLOWED_HOSTS = [h.strip() for h in ENV.get("DJANGO_ALLOWED_HOSTS", "").split(",") if h.strip()]
if DEBUG and not ALLOWED_HOSTS:
    ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]
if not DEBUG and not ALLOWED_HOSTS:
    raise ConfigError("DJANGO_ALLOWED_HOSTS is required when DJANGO_DEBUG=false")

INSTALLED_APPS = [
    "corsheaders",
    "rest_framework",
    "trips",
]

MIDDLEWARE = [
    "trips.observability.RequestIdMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

DATABASES: dict = {}  # stateless (D-008)

USE_TZ = True
TIME_ZONE = "UTC"
USE_I18N = False

DATA_UPLOAD_MAX_MEMORY_SIZE = int(ENV.get("REQUEST_MAX_BODY_BYTES", "1048576"))  # BIA-10

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}  # throttles only (BIA-19)

CORS_ALLOWED_ORIGINS = [
    o.strip() for o in ENV.get("CORS_ALLOWED_ORIGINS", "http://localhost:5173").split(",") if o.strip()
]
CORS_EXPOSE_HEADERS = ["X-Request-ID", "Retry-After"]  # C-6

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "EXCEPTION_HANDLER": "trips.api.exception_handler.handle_exception",
    "DEFAULT_THROTTLE_RATES": {
        "plan": ENV.get("THROTTLE_PLAN", "20/min"),
        "heatmap": ENV.get("THROTTLE_HEATMAP", "20/min"),
        "geocode": ENV.get("THROTTLE_GEOCODE", "60/min"),
    },
    "NUM_PROXIES": int(ENV.get("TRUSTED_PROXY_COUNT", "0")),
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_context": {"()": "trips.observability.RequestContextFilter"},
        "redact": {"()": "trips.observability.RedactionFilter"},
    },
    "formatters": {
        # S-5: plain text (request id + redaction kept); JSON format deferred.
        "plain": {"format": "%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "plain",
            "filters": ["request_context", "redact"],
        },
    },
    "root": {"handlers": ["console"], "level": ENV.get("LOG_LEVEL", "INFO")},
    "loggers": {
        "django.server": {"level": "WARNING"},
        # httpx logs full request URLs (including credentials) at INFO: silence + redact.
        "httpx": {"level": "WARNING", "filters": ["redact"]},
        "httpcore": {"level": "WARNING", "filters": ["redact"]},
    },
}

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_CONTENT_TYPE_NOSNIFF = True
