"""
Django settings for the vocabulary learning site.
Works for local development and Render production.
"""
import os
from pathlib import Path
from urllib.parse import urlparse

from django.contrib.messages import constants as message_constants
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.getenv('SECRET_KEY', 'dev-only-insecure-key')

# Render sets RENDER_EXTERNAL_HOSTNAME for web services.
RENDER_HOSTNAME = os.getenv('RENDER_EXTERNAL_HOSTNAME', '').strip()
ON_RENDER = bool(RENDER_HOSTNAME) or os.getenv('RENDER', '').lower() in ('1', 'true', 'yes')

# Default DEBUG=False on Render, True locally unless overridden.
DEBUG = os.getenv('DEBUG', 'False' if ON_RENDER else 'True').lower() in ('1', 'true', 'yes')

default_hosts = [
    'localhost',
    '127.0.0.1',
    'testserver',
    'learn-words-2.onrender.com',
    '.onrender.com',
]
if RENDER_HOSTNAME:
    default_hosts.append(RENDER_HOSTNAME)

ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv('ALLOWED_HOSTS', ','.join(default_hosts)).split(',')
    if h.strip()
]
if RENDER_HOSTNAME and RENDER_HOSTNAME not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(RENDER_HOSTNAME)

default_csrf = [
    'https://learn-words-2.onrender.com',
    'http://localhost',
    'http://127.0.0.1',
    'http://localhost:8000',
    'http://127.0.0.1:8000',
]
if RENDER_HOSTNAME:
    default_csrf.append(f'https://{RENDER_HOSTNAME}')

CSRF_TRUSTED_ORIGINS = [
    o.strip().rstrip('/')
    for o in os.getenv('CSRF_TRUSTED_ORIGINS', ','.join(default_csrf)).split(',')
    if o.strip()
]

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'vocabulary.apps.VocabularyConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# Database selection:
# 1) DATABASE_URL (recommended on Render)
# 2) Explicit Postgres env vars with a real remote host
# 3) SQLite fallback (local dev, or Render emergency if DATABASE_URL missing)
DATABASE_URL = os.getenv('DATABASE_URL', '').strip()
DB_ENGINE = os.getenv('DB_ENGINE', '').lower()
DB_HOST = os.getenv('DB_HOST', '').strip()


def _postgres_from_env():
    return {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.getenv('DB_NAME', 'vocab_db'),
            'USER': os.getenv('DB_USER', 'postgres'),
            'PASSWORD': os.getenv('DB_PASSWORD', 'postgres'),
            'HOST': DB_HOST or 'localhost',
            'PORT': os.getenv('DB_PORT', '5432'),
            'CONN_MAX_AGE': 600,
            'OPTIONS': {'sslmode': 'require'} if ON_RENDER else {},
        }
    }


def _sqlite():
    return {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }


if DATABASE_URL:
    try:
        import dj_database_url

        DATABASES = {
            'default': dj_database_url.parse(
                DATABASE_URL,
                conn_max_age=600,
                ssl_require=ON_RENDER,
            )
        }
    except Exception:
        url = urlparse(DATABASE_URL)
        DATABASES = {
            'default': {
                'ENGINE': 'django.db.backends.postgresql',
                'NAME': (url.path or '/').lstrip('/') or 'vocab_db',
                'USER': url.username,
                'PASSWORD': url.password,
                'HOST': url.hostname,
                'PORT': url.port or 5432,
                'CONN_MAX_AGE': 600,
                'OPTIONS': {'sslmode': 'require'} if ON_RENDER else {},
            }
        }
elif DB_ENGINE == 'postgresql' and DB_HOST and DB_HOST not in ('localhost', '127.0.0.1'):
    DATABASES = _postgres_from_env()
elif ON_RENDER:
    # Avoid connecting to localhost Postgres on Render (common misconfig -> signup 500).
    # SQLite keeps the site available until DATABASE_URL is configured.
    print('WARNING: DATABASE_URL is not set on Render. Falling back to SQLite.')
    DATABASES = _sqlite()
elif DB_ENGINE == 'postgresql':
    DATABASES = _postgres_from_env()
else:
    DATABASES = _sqlite()

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
# App static files live in vocabulary/static and are found automatically.
STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        # Non-manifest storage avoids hard 500s if a hashed file is missing after deploy.
        'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage',
    },
}
# Serve app static files even if collectstatic was skipped on a previous deploy.
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = DEBUG

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'home'
LOGOUT_REDIRECT_URL = 'login'

MESSAGE_TAGS = {
    message_constants.DEBUG: 'secondary',
    message_constants.INFO: 'info',
    message_constants.SUCCESS: 'success',
    message_constants.WARNING: 'warning',
    message_constants.ERROR: 'danger',
}

# Render / reverse-proxy HTTPS
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
if ON_RENDER and not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = os.getenv('SECURE_SSL_REDIRECT', 'True').lower() in ('1', 'true', 'yes')

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'console': {'class': 'logging.StreamHandler'},
    },
    'root': {
        'handlers': ['console'],
        'level': os.getenv('LOG_LEVEL', 'INFO'),
    },
}
