import os
import sys
from datetime import timedelta
from pathlib import Path


def get_setting(name: str, allow_null: bool = False) -> str:
    """Return a setting from the environment variables.

    Raises an error if the setting is not definied.
    """
    ret = os.environ.get(name)
    if ret is None:
        if allow_null:
            return ""
        raise RuntimeError(f"Missing configuration variable {name}")
    return ret


def get_bool_setting(name: str, default: bool = False, **kwargs) -> bool:
    value = get_setting(name, **kwargs)
    if not value:
        return default
    return value.lower() in {"true", "yes", "y", "1"}


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("DATA_DIR", BASE_DIR))
CACHE_DIR = DATA_DIR / "cache"
REDIS_URL = os.environ.get("REDIS_URL", "redis://trcustoms-redis:6379")

SECRET_KEY = get_setting("SECRET_KEY")
DEBUG = get_bool_setting("DEBUG")
DEBUG_SQL = get_bool_setting("DEBUG_SQL")
TESTING = get_bool_setting("TESTING", allow_null=True) or any(
    arg.endswith("test") for arg in sys.argv
)
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "django_unused_media",
    "django_cleanup.apps.CleanupConfig",
    "storages",
    "trcustoms.audit_logs",
    "trcustoms.awards",
    "trcustoms.common",
    "trcustoms.config",
    "trcustoms.direct_messages",
    "trcustoms.engines",
    "trcustoms.genres",
    "trcustoms.levels",
    "trcustoms.news",
    "trcustoms.playlists",
    "trcustoms.ratings",
    "trcustoms.reviews",
    "trcustoms.tags",
    "trcustoms.uploads",
    "trcustoms.community_events",
    "trcustoms.users",
    "trcustoms.walkthroughs",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "trcustoms.common.middleware.TimezoneMiddleware",
    "trcustoms.levels.preferences.CreativeAIPreferenceMiddleware",
]

ROOT_URLCONF = "trcustoms.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "require_debug_true": {
            "()": "django.utils.log.RequireDebugTrue",
        }
    },
    "handlers": {
        "console": {
            "filters": None,
            "class": "logging.StreamHandler",
        },
        "sql_console": {
            "class": "logging.StreamHandler",
            "filters": ["require_debug_true"],
        },
    },
    "loggers": {
        "celery": {
            "level": "INFO",
            "handlers": ["console"],
        },
        "trcustoms": {
            "level": "DEBUG",
            "handlers": ["console"],
        },
        "django": {
            "level": "INFO",
            "handlers": ["console"],
        },
        "django.db.backends": {
            "level": "DEBUG" if DEBUG_SQL else "INFO",
            "handlers": ["sql_console"],
        },
    },
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
    }
}

WSGI_APPLICATION = "trcustoms.wsgi.application"

DB_STATEMENT_TIMEOUT = os.environ.get("DB_STATEMENT_TIMEOUT", "15000")

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql_psycopg2",
        "NAME": get_setting("POSTGRES_DB"),
        "USER": get_setting("POSTGRES_USER"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
        "HOST": os.environ.get("POSTGRES_HOST", "trcustoms-db"),
        "PORT": int(os.environ.get("POSTGRES_PORT", "5432")),
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {
            "options": f"-c statement_timeout={DB_STATEMENT_TIMEOUT}",
        },
    }
}

AUTHENTICATION_BACKENDS = ["trcustoms.users.authentication.CustomBackend"]

AUTH_USER_MODEL = "users.User"
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "UserAttributeSimilarityValidator"
        ),
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation.MinimumLengthValidator"
        ),
        "OPTIONS": {
            "min_length": 7,
        },
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation.CommonPasswordValidator"
        ),
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation.NumericPasswordValidator"
        )
    },
    {"NAME": "trcustoms.users.validators.PasswordLetterValidator"},
    {"NAME": "trcustoms.users.validators.PasswordDigitValidator"},
    {"NAME": "trcustoms.users.validators.PasswordSpecialCharValidator"},
]

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_FILTER_BACKENDS": [
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "trcustoms.users.authentication.CustomAuthentication",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "trcustoms.common.throttling.UnsafeOperationsRateThrottle"
    ],
    "DEFAULT_THROTTLE_RATES": {
        "unsafe_operations": "10/min",
    },
    "DEFAULT_PAGINATION_CLASS": "trcustoms.common.pagination.CustomPagination",
    "ORDERING_PARAM": "sort",
    "PAGE_SIZE": 20,
}

SIMPLE_JWT = {
    "UPDATE_LAST_LOGIN": True,
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=1),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=365),
    "USER_AUTHENTICATION_RULE": (
        "trcustoms.users.authentication.user_authentication_rule"
    ),
    "AUTH_HEADER_NAME": "HTTP_X_ACCESS_TOKEN",
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

USE_X_FORWARDED_HOST = True

STATIC_URL = "/django_static/"
STATICFILES_DIRS = [
    BASE_DIR / "trcustoms" / "static",
]
STATIC_ROOT = DATA_DIR / "django_static"

ADMIN_DIR = get_setting("ADMIN_DIR")
MEDIA_URL = "/uploads/"
MEDIA_ROOT = DATA_DIR / "uploads"

CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", REDIS_URL)
CELERY_RESULT_BACKEND = CELERY_BROKER_URL
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 30 * 60
CELERY_IMPORTS = ("trcustoms.tasks",)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

HOST_SITE = get_setting("HOST_SITE").rstrip("/")
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o755
FILE_UPLOAD_PERMISSIONS = 0o644

MIN_GENRES = 1
MAX_GENRES = 5
MIN_TAGS = 0
MAX_TAGS = 10
MIN_SCREENSHOTS = 3
MAX_SCREENSHOTS = 9
MIN_SHOWCASE_LINKS = 0
MAX_SHOWCASE_LINKS = 2
MIN_AUTHORS = 1
MAX_AUTHORS = 25
MAX_RELEASE_DELAY_DAYS = 7
MESSAGES_ADMINISTRATOR_USERNAME = "Administration"
MESSAGES_BASE_DAILY_LIMIT = 5
MESSAGES_DAILY_LIMIT_BONUS = 5
MAX_TAG_LENGTH = 20

# Fingerprint expiration for download counter (in timedelta hours)
DOWNLOAD_FINGERPRINT_EXPIRATION: timedelta = timedelta(hours=2)

EMAIL_HOST = get_setting("EMAIL_HOST")
EMAIL_PORT = int(get_setting("EMAIL_PORT"))
EMAIL_HOST_USER = get_setting("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = get_setting("EMAIL_HOST_PASSWORD")
EMAIL_USE_TLS = get_setting("EMAIL_USE_TLS") == "1"
EMAIL_USE_SSL = get_setting("EMAIL_USE_SSL") == "1"

AWS_ACCESS_KEY_ID = get_setting("AWS_ACCESS_KEY_ID", allow_null=True)
AWS_SECRET_ACCESS_KEY = get_setting("AWS_SECRET_ACCESS_KEY", allow_null=True)
AWS_STORAGE_BUCKET_NAME = get_setting(
    "AWS_STORAGE_BUCKET_NAME", allow_null=True
)
AWS_S3_ENDPOINT_URL = get_setting("AWS_S3_ENDPOINT_URL", allow_null=True)
AWS_S3_CUSTOM_DOMAIN = get_setting("AWS_S3_CUSTOM_DOMAIN", allow_null=True)
AWS_S3_OBJECT_PARAMETERS = {"CacheControl": "max-age=86400"}
AWS_MEDIA_LOCATION = "media"
USE_AWS_STORAGE = get_bool_setting("USE_AWS_STORAGE")

USE_PRESIGNED_UPLOADS = get_bool_setting(
    "USE_PRESIGNED_UPLOADS", default=True, allow_null=True
)

CSRF_TRUSTED_ORIGINS = [
    "http://localhost:8000",
    "https://trcustoms.org",
    "https://staging.trcustoms.org",
]

# Don't let browsers MIME-sniff Django responses into a different type.
SECURE_CONTENT_TYPE_NOSNIFF = True

# In production the site is served over HTTPS at the edge, so scope the
# session/CSRF cookies to HTTPS. Left off in development (DEBUG), which runs
# over plain HTTP. SSL redirect / HSTS are intentionally not enabled here:
# this nginx terminates plain HTTP and rewrites X-Forwarded-Proto, so Django
# can't reliably tell HTTPS apart and would risk a redirect loop.
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

SPECTACULAR_SETTINGS = {
    "TITLE": "TRCustoms",
    "DESCRIPTION": "An API for TRCustoms.org",
    "SERVE_INCLUDE_SCHEMA": True,
    "SCHEMA_PATH_PREFIX": r"/api",
}

DISCORD_WEBHOOK_MOD_URL = get_setting(
    "DISCORD_WEBHOOK_MOD_URL", allow_null=True
)
DISCORD_WEBHOOK_LEVEL_URL = get_setting(
    "DISCORD_WEBHOOK_LEVEL_URL", allow_null=True
)
DISCORD_WEBHOOK_USERNAME = "Winston"
DISCORD_WEBHOOK_AVATAR = "https://winston.wind.garden/static/avatar.jpg"

if TESTING:
    CACHES["default"]["KEY_PREFIX"] = os.environ.get(
        "PYTEST_XDIST_WORKER", "gw"
    )
    del REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"]
    del REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
    CELERY_TASK_ALWAYS_EAGER = True
    PASSWORD_HASHERS = ("django.contrib.auth.hashers.MD5PasswordHasher",)
    os.environ["TESTING"] = "1"  # for xdist, which destroys sys.argv
