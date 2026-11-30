import mimetypes
import os

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.db import connection
from django.http import FileResponse, Http404, HttpResponse
from django.utils._os import safe_join
from django.utils.deconstruct import deconstructible


def _ensure_media_table():
    with connection.cursor() as cursor:
        if connection.vendor == "postgresql":
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS phongtro_db_media (
                    path VARCHAR(255) PRIMARY KEY,
                    content_type VARCHAR(120) NOT NULL DEFAULT 'application/octet-stream',
                    data BYTEA NOT NULL
                )
                """
            )
        else:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS phongtro_db_media (
                    path VARCHAR(255) PRIMARY KEY,
                    content_type VARCHAR(120) NOT NULL DEFAULT 'application/octet-stream',
                    data BLOB NOT NULL
                )
                """
            )


@deconstructible
class DatabaseMediaStorage(Storage):
    def _clean_name(self, name):
        return (name or "").replace("\\", "/").lstrip("/")

    def _open(self, name, mode="rb"):
        clean_name = self._clean_name(name)
        _ensure_media_table()
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT data FROM phongtro_db_media WHERE path = %s",
                [clean_name],
            )
            row = cursor.fetchone()
        if row:
            return ContentFile(bytes(row[0]), name=clean_name)
        raise FileNotFoundError(clean_name)

    def _save(self, name, content):
        clean_name = self._clean_name(name)
        _ensure_media_table()
        content.seek(0)
        raw_bytes = content.read()
        content_type = (
            mimetypes.guess_type(clean_name)[0] or "application/octet-stream"
        )
        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM phongtro_db_media WHERE path = %s",
                [clean_name],
            )
            cursor.execute(
                "INSERT INTO phongtro_db_media (path, content_type, data) VALUES (%s, %s, %s)",
                [clean_name, content_type, connection.Database.Binary(raw_bytes)],
            )
        return clean_name

    def delete(self, name):
        clean_name = self._clean_name(name)
        if not clean_name:
            return
        _ensure_media_table()
        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM phongtro_db_media WHERE path = %s",
                [clean_name],
            )

    def exists(self, name):
        clean_name = self._clean_name(name)
        if not clean_name:
            return False
        _ensure_media_table()
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT 1 FROM phongtro_db_media WHERE path = %s",
                [clean_name],
            )
            return cursor.fetchone() is not None

    def size(self, name):
        clean_name = self._clean_name(name)
        _ensure_media_table()
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT LENGTH(data) FROM phongtro_db_media WHERE path = %s",
                [clean_name],
            )
            row = cursor.fetchone()
        return int(row[0]) if row else 0

    def url(self, name):
        clean_name = self._clean_name(name)
        base = settings.MEDIA_URL.rstrip("/")
        return f"{base}/{clean_name}"


def serve_media(request, path):
    clean_name = (path or "").replace("\\", "/").lstrip("/")
    _ensure_media_table()
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT content_type, data FROM phongtro_db_media WHERE path = %s",
            [clean_name],
        )
        row = cursor.fetchone()
    if row:
        return HttpResponse(bytes(row[1]), content_type=row[0])

    # Dự phòng cho các ảnh mẫu có sẵn trong thư mục media/ trên GitHub
    try:
        full_path = safe_join(str(settings.MEDIA_ROOT), clean_name)
    except ValueError:
        raise Http404("Đường dẫn không hợp lệ.")

    if os.path.isfile(full_path):
        return FileResponse(open(full_path, "rb"))

    raise Http404("Không tìm thấy tệp.")