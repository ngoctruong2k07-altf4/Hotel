import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'quan_ly_phong_tro.settings')

application = get_wsgi_application()

# Biến bắt buộc để Vercel nhận diện ứng dụng Django
app = application