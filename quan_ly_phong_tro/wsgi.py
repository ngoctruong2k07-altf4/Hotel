import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'ten_project.settings')

application = get_wsgi_application()

# Tự động chạy migrate và tạo tài khoản Admin nếu chưa có
try:
    from django.core.management import call_command
    from django.contrib.auth import get_user_model

    call_command('migrate', interactive=False)

    User = get_user_model()
    admin_user = os.environ.get('DJANGO_SUPERUSER_USERNAME', 'admin')
    admin_email = os.environ.get('DJANGO_SUPERUSER_EMAIL', 'admin@hotel.com')
    admin_pass = os.environ.get('DJANGO_SUPERUSER_PASSWORD', 'Admin@123456')

    if not User.objects.filter(username=admin_user).exists():
        User.objects.create_superuser(
            username=admin_user,
            email=admin_email,
            password=admin_pass
        )
except Exception as e:
    print("Loi khoi tao Admin:", e)