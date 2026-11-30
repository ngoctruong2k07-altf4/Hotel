from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from phongtro.storage import serve_media

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('phongtro.urls')),
    re_path(r'^media/(?P<path>.*)$', serve_media),
]

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)