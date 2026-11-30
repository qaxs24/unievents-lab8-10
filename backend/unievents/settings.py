import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
DEBUG = os.getenv("UNIEVENTS_DEBUG", "1") == "1"
SECRET_KEY = os.getenv("UNIEVENTS_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ValueError("Set UNIEVENTS_SECRET_KEY before deploying")
    key_path = BASE_DIR / ".secret_key"
    try:
        with key_path.open("x", encoding="utf-8") as handle:
            handle.write(secrets.token_urlsafe(64))
    except FileExistsError:
        pass
    SECRET_KEY = key_path.read_text(encoding="utf-8").strip()

ALLOWED_HOSTS = os.getenv("UNIEVENTS_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
CSRF_TRUSTED_ORIGINS = os.getenv(
    "UNIEVENTS_TRUSTED_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173" if DEBUG else ""
).split(",") if (DEBUG or os.getenv("UNIEVENTS_TRUSTED_ORIGINS")) else []
ROOT_URLCONF = "unievents.urls"
INSTALLED_APPS = ["django.contrib.contenttypes", "django.contrib.auth", "django.contrib.sessions", "unievents"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "unievents.http.RequestMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
]
AUTH_USER_MODEL = "unievents.User"
CSRF_FAILURE_VIEW = "unievents.http.csrf_failure"
SESSION_COOKIE_NAME = "unievents_session"
CSRF_COOKIE_NAME = "unievents_csrf"
SESSION_COOKIE_HTTPONLY = CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_AGE = 3600
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = "Lax"
SECURE_REFERRER_POLICY = "same-origin"
DATA_UPLOAD_MAX_MEMORY_SIZE = 64 * 1024
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
     "OPTIONS": {"user_attributes": ["name", "email"]}},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "unievents.password_validators.RequiredCharacterClassesValidator"},
]
db = os.getenv("UNIEVENTS_DB", "postgresql")
if db == "sqlite" and DEBUG:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "local.sqlite3",
                             "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 15},
                             "TEST": {"NAME": BASE_DIR / "test_unievents.sqlite3"}}}
else:
    if db != "postgresql":
        raise ValueError("UNIEVENTS_DB must be postgresql or, in development, sqlite")
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("PGDATABASE", "unievents_lab810"),
        "USER": os.getenv("PGUSER", "unievents"),
        "PASSWORD": os.getenv("PGPASSWORD", ""),
        "HOST": os.getenv("PGHOST", "127.0.0.1"),
        "PORT": os.getenv("PGPORT", "55433"),
        "CONN_MAX_AGE": 0 if DEBUG else 60,
        "CONN_HEALTH_CHECKS": True,
    }}
LANGUAGE_CODE = "uk"
TIME_ZONE = "Europe/Kyiv"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
EMAIL_BACKEND = os.getenv("UNIEVENTS_EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = os.getenv("EMAIL_HOST", "localhost")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "1") == "1"
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "accounts@unievents.example")
PASSWORD_RESET_TIMEOUT = 30 * 60
PUBLIC_BASE_URL = os.getenv("UNIEVENTS_PUBLIC_URL", "http://127.0.0.1:5173")
LOGIN_LOCK_SECONDS = 15 * 60
LOGIN_FAILURE_LIMIT = 5
IP_FAILURE_LIMIT = 30
LOGGING = {
    "version": 1, "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"unievents": {"handlers": ["console"], "level": "INFO", "propagate": False}},
}
