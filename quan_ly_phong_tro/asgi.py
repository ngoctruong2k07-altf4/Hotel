import os
from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "quan_ly_phong_tro.settings")
application = get_asgi_application()
