import mimetypes
import os
from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.http import FileResponse, Http404
from django.utils._os import safe_join


def _is_readonly_env():
    return bool(
        os.environ.get('VERCEL')
        or os.environ.get('VERCEL_ENV')
        or not os.access(str(settings.BASE_DIR), os.W_OK)
    )


class VercelMediaStorage(FileSystemStorage):
    def __init__(self, location=None, base_url=None):
        if _is_readonly_env():
            location = '/tmp/media'
            os.makedirs(location, exist_ok=True)
        super().__init__(location=location, base_url=base_url)

    def _repo_media_path(self, name):
        try:
            return safe_join(str(settings.BASE_DIR / 'media'), name)
        except ValueError:
            return None

    def exists(self, name):
        if super().exists(name):
            return True
        if _is_readonly_env():
            fallback = self._repo_media_path(name)
            return bool(fallback and os.path.exists(fallback))
        return False

    def _open(self, name, mode='rb'):
        if super().exists(name):
            return super()._open(name, mode)
        if _is_readonly_env():
            fallback = self._repo_media_path(name)
            if fallback and os.path.exists(fallback):
                return open(fallback, mode)
        return super()._open(name, mode)


def serve_media(request, path):
    search_roots = []
    if _is_readonly_env():
        search_roots.append('/tmp/media')
    search_roots.append(str(settings.BASE_DIR / 'media'))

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