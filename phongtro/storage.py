import mimetypes
import os
from pathlib import Path
from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.http import FileResponse, Http404
from django.utils._os import safe_join


class VercelMediaStorage(FileSystemStorage):
    """Lưu file upload vào /tmp/media trên Vercel để tránh lỗi Read-only filesystem."""

    def __init__(self, location=None, base_url=None):
        if os.environ.get('VERCEL'):
            location = '/tmp/media'
            os.makedirs(location, exist_ok=True)
        super().__init__(location=location, base_url=base_url)

    def _fallback_path(self, name):
        try:
            return safe_join(str(settings.MEDIA_ROOT), name)
        except ValueError:
            return None

    def exists(self, name):
        if super().exists(name):
            return True
        if os.environ.get('VERCEL'):
            fallback = self._fallback_path(name)
            return bool(fallback and os.path.exists(fallback))
        return False

    def _open(self, name, mode='rb'):
        if super().exists(name):
            return super()._open(name, mode)
        if os.environ.get('VERCEL'):
            fallback = self._fallback_path(name)
            if fallback and os.path.exists(fallback):
                return open(fallback, mode)
        return super()._open(name, mode)


def serve_media(request, path):
    """Phục vụ file media trên Vercel (ưu tiên /tmp/media, dự phòng thư mục media gốc)."""
    search_roots = []
    if os.environ.get('VERCEL'):
        search_roots.append('/tmp/media')
    search_roots.append(str(settings.MEDIA_ROOT))

    for root in search_roots:
        try:
            full_path = safe_join(root, path)
        except ValueError:
            raise Http404("Đường dẫn không hợp lệ.")

        if os.path.isfile(full_path):
            content_type, _ = mimetypes.guess_type(full_path)
            return FileResponse(
                open(full_path, 'rb'),
                content_type=content_type or 'application/octet-stream'
            )

    raise Http404("Không tìm thấy tệp hình ảnh.")