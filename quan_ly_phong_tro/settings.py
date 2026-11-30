import os
from pathlib import Path
import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent

ALLOWED_HOSTS = ['127.0.0.1', 'localhost', '.vercel.app']

CSRF_TRUSTED_ORIGINS = [
    'https://hotel-inky-one.vercel.app',
    'https://*.vercel.app',
]

# Bắt buộc có để đăng nhập được vào trang /admin/ trên Vercel
CSRF_TRUSTED_ORIGINS = [
    'https://hotel-inky-one.vercel.app',
    'https://*.vercel.app',
]

# Giữ nguyên dòng này để Vercel tự nhận diện entrypoint
WSGI_APPLICATION = 'ten_project.wsgi.application'

# Kết nối Database Cloud (PostgreSQL từ Neon / Supabase)
DATABASES = {
    'default': dj_database_url.config(
        default=os.environ.get('DATABASE_URL', f"sqlite:///{BASE_DIR / 'db.sqlite3'}"),
        conn_max_age=600,
        ssl_require=bool(os.environ.get('DATABASE_URL'))
    )
}

STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')