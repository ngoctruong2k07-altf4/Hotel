import mimetypes
import os
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.db import connection
from django.http import FileResponse, Http404, HttpResponse
from django.utils._os import safe_join


def _ensure_media_table():
    with connection.cursor() as cursor:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS phongtro_media_blob (
                name VARCHAR(500) PRIMARY KEY,
                content_type VARCHAR(100) NOT NULL,
                data BYTEA NOT NULL
            )
        """)


class VercelMediaStorage(FileSystemStorage):
    """Lưu file upload trực tiếp vào PostgreSQL (Neon) để hiển thị vĩnh viễn trên Vercel."""

    def __init__(self, location=None, base_url=None):
        if os.environ.get('VERCEL') or os.environ.get('VERCEL_ENV') or not os.access(str(settings.BASE_DIR), os.W_OK):
            location = '/tmp/media'
            os.makedirs(location, exist_ok=True)
        super().__init__(location=location, base_url=base_url)

    def _normalize(self, name):
        return name.replace('\\', '/').lstrip('/')

    def _repo_media_path(self, name):
        try:
            return safe_join(str(settings.BASE_DIR / 'media'), name)
        except ValueError:
            return None

    def _save(self, name, content):
        norm_name = self._normalize(name)
        content.seek(0)
        raw_bytes = content.read()
        content_type, _ = mimetypes.guess_type(norm_name)
        content_type = content_type or 'application/octet-stream'

        _ensure_media_table()
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO phongtro_media_blob (name, content_type, data)
                VALUES (%s, %s, %s)
                ON CONFLICT (name) DO UPDATE
                SET content_type = EXCLUDED.content_type, data = EXCLUDED.data
                """,
                [norm_name, content_type, raw_bytes],
            )
        return norm_name

    def exists(self, name):
        norm_name = self._normalize(name)
        try:
            _ensure_media_table()
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1 FROM phongtro_media_blob WHERE name = %s", [norm_name])
                if cursor.fetchone():
                    return True
        except Exception:
            pass

        fallback = self._repo_media_path(norm_name)
        return bool(fallback and os.path.exists(fallback))

    def _open(self, name, mode='rb'):
        norm_name = self._normalize(name)
        try:
            _ensure_media_table()
            with connection.cursor() as cursor:
                cursor.execute("SELECT data FROM phongtro_media_blob WHERE name = %s", [norm_name])
                row = cursor.fetchone()
                if row:
                    return ContentFile(bytes(row[0]), name=norm_name)
        except Exception:
            pass

        fallback = self._repo_media_path(norm_name)
        if fallback and os.path.exists(fallback):
            return open(fallback, mode)
        return super()._open(name, mode)

    def delete(self, name):
        norm_name = self._normalize(name)
        try:
            _ensure_media_table()
            with connection.cursor() as cursor:
                cursor.execute("DELETE FROM phongtro_media_blob WHERE name = %s", [norm_name])
        except Exception:
            pass

    def url(self, name):
        norm_name = self._normalize(name)
        base = (settings.MEDIA_URL or '/media/').rstrip('/')
        return f"{base}/{norm_name}"


def serve_media(request, path):
    norm_path = path.replace('\\', '/').lstrip('/')

    # 1. Đọc ảnh từ Database Neon (hoạt động xuyên suốt mọi server Vercel)
    try:
        _ensure_media_table()
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT data, content_type FROM phongtro_media_blob WHERE name = %s",
                [norm_path],
            )
            row = cursor.fetchone()
            if row:
                response = HttpResponse(bytes(row[0]), content_type=row[1] or 'application/octet-stream')
                response['Cache-Control'] = 'public, max-age=86400'
                return response
    except Exception:
        pass

    # 2. Dự phòng đọc ảnh có sẵn trong thư mục media/ của dự án
    for root in ['/tmp/media', str(settings.BASE_DIR / 'media')]:
        try:
            full_path = safe_join(root, norm_path)
        except ValueError:
            raise Http404("Đường dẫn không hợp lệ.")

        if os.path.isfile(full_path):
            content_type, _ = mimetypes.guess_type(full_path)
            return FileResponse(
                open(full_path, 'rb'),
                content_type=content_type or 'application/octet-stream',
            )

    raise Http404("Không tìm thấy tệp hình ảnh.")