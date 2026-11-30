from datetime import date
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from phongtro.models import Contract, Invoice, Room, Tenant, UserProfile


class Command(BaseCommand):
    help = "Tạo tài khoản mẫu (admin, chutro, nguoithue) và dữ liệu mẫu."

    def handle(self, *args, **options):
        User = get_user_model()

        admin_user, created = User.objects.get_or_create(
            username="admin",
            defaults={"email": "admin@example.com", "is_staff": True, "is_superuser": True},
        )
        if created:
            admin_user.set_password("admin123")
            admin_user.save()
        UserProfile.objects.get_or_create(
            user=admin_user,
            defaults={
                "full_name": "Quản trị viên",
                "phone": "0905000111",
                "role": UserProfile.ROLE_LANDLORD,
            },
        )

        landlord_user, created = User.objects.get_or_create(username="chutro")
        if created:
            landlord_user.set_password("123456")
            landlord_user.save()
        UserProfile.objects.get_or_create(
            user=landlord_user,
            defaults={
                "full_name": "Chú Hùng (Chủ trọ)",
                "phone": "0905888999",
                "role": UserProfile.ROLE_LANDLORD,
            },
        )

        tenant_user, created = User.objects.get_or_create(username="nguoithue")
        if created:
            tenant_user.set_password("123456")
            tenant_user.save()
        UserProfile.objects.get_or_create(
            user=tenant_user,
            defaults={
                "full_name": "Nguyễn Minh Quân",
                "phone": "0905123456",
                "role": UserProfile.ROLE_TENANT,
            },
        )

        self.stdout.write(
            self.style.SUCCESS(
                "Tài khoản mẫu: admin/admin123 | chutro/123456 (Chủ trọ) | nguoithue/123456 (Người thuê)"
            )
        )

        if Room.objects.exists():
            Room.objects.filter(owner__isnull=True).update(owner=landlord_user)
            self.stdout.write(self.style.WARNING("CSDL đã có dữ liệu phòng, đã gán chủ trọ mẫu cho các phòng chưa có chủ."))
            return

        rooms = [
            Room.objects.create(owner=landlord_user, code="P101", floor=1, area=22.0, price=3200000, max_occupants=2, status=Room.STATUS_OCCUPIED, amenities="Máy lạnh, gác lửng, wifi, WC riêng", description="Phòng rộng thoáng, gần cửa sổ, giờ giấc tự do."),
            Room.objects.create(owner=landlord_user, code="P102", floor=1, area=20.0, price=2800000, max_occupants=2, status=Room.STATUS_OCCUPIED, amenities="Quạt trần, gác lửng, wifi, WC riêng", description="Phòng sạch sẽ, có chỗ để xe miễn phí."),
            Room.objects.create(owner=landlord_user, code="P103", floor=1, area=18.0, price=2500000, max_occupants=1, status=Room.STATUS_AVAILABLE, amenities="Quạt tường, wifi, WC riêng", description="Phòng yên tĩnh, phù hợp sinh viên hoặc người đi làm."),
            Room.objects.create(owner=landlord_user, code="P201", floor=2, area=25.0, price=3600000, max_occupants=3, status=Room.STATUS_OCCUPIED, amenities="Máy lạnh, tủ lạnh, ban công, WC riêng", description="Có ban công phơi đồ, ánh sáng tự nhiên tốt."),
            Room.objects.create(owner=landlord_user, code="P202", floor=2, area=24.0, price=3500000, max_occupants=2, status=Room.STATUS_OCCUPIED, amenities="Máy lạnh, nước nóng, ban công", description="Nội thất cơ bản đầy đủ, an ninh có camera."),
            Room.objects.create(owner=landlord_user, code="P203", floor=2, area=20.0, price=3000000, max_occupants=2, status=Room.STATUS_MAINTENANCE, amenities="Đang sơn sửa lại tường và điều hòa", description="Dự kiến hoàn thiện cuối tuần."),
        ]

        tenants = [
            Tenant.objects.create(full_name="Nguyễn Minh Quân", cccd="048201001234", phone="0905123456", hometown="Đà Nẵng", dob=date(2001, 4, 12)),
            Tenant.objects.create(full_name="Trần Thị Thảo Vy", cccd="049302005678", phone="0914987654", hometown="Quảng Nam", dob=date(2002, 9, 25)),
            Tenant.objects.create(full_name="Lê Hoàng Phúc", cccd="046200009911", phone="0988112233", hometown="Thừa Thiên Huế", dob=date(2000, 1, 18)),
            Tenant.objects.create(full_name="Phạm Ngọc Anh", cccd="052301004422", phone="0935445566", hometown="Bình Định", dob=date(2001, 11, 5)),
        ]

        contracts = [
            Contract.objects.create(room=rooms[0], tenant=tenants[0], start_date=date(2026, 1, 1), end_date=date(2026, 12, 31), monthly_rent=3200000, deposit=3200000, status=Contract.STATUS_ACTIVE, note="Thanh toán trước ngày 05 hàng tháng"),
            Contract.objects.create(room=rooms[1], tenant=tenants[1], start_date=date(2026, 3, 1), end_date=date(2027, 2, 28), monthly_rent=2800000, deposit=2800000, status=Contract.STATUS_ACTIVE, note="Gửi 1 xe máy"),
            Contract.objects.create(room=rooms[3], tenant=tenants[2], start_date=date(2026, 6, 1), end_date=date(2027, 5, 31), monthly_rent=3600000, deposit=3600000, status=Contract.STATUS_ACTIVE, note="Ở 2 người, giữ vệ sinh chung"),
            Contract.objects.create(room=rooms[4], tenant=tenants[3], start_date=date(2026, 8, 1), end_date=date(2027, 7, 31), monthly_rent=3500000, deposit=3500000, status=Contract.STATUS_ACTIVE, note="Hợp đồng 12 tháng"),
        ]

        Invoice.objects.create(contract=contracts[0], billing_month="2026-11", room_price=3200000, elec_old=1200, elec_new=1310, elec_unit_price=3500, water_old=45, water_new=51, water_unit_price=20000, service_fee=100000, status=Invoice.STATUS_PAID, paid_at=date(2026, 11, 4))
        Invoice.objects.create(contract=contracts[1], billing_month="2026-11", room_price=2800000, elec_old=840, elec_new=915, elec_unit_price=3500, water_old=30, water_new=35, water_unit_price=20000, service_fee=100000, status=Invoice.STATUS_PAID, paid_at=date(2026, 11, 5))
        Invoice.objects.create(contract=contracts[2], billing_month="2026-11", room_price=3600000, elec_old=1510, elec_new=1650, elec_unit_price=3500, water_old=62, water_new=70, water_unit_price=20000, service_fee=150000, status=Invoice.STATUS_UNPAID)
        Invoice.objects.create(contract=contracts[3], billing_month="2026-11", room_price=3500000, elec_old=410, elec_new=505, elec_unit_price=3500, water_old=18, water_new=23, water_unit_price=20000, service_fee=100000, status=Invoice.STATUS_UNPAID)

        self.stdout.write(self.style.SUCCESS("Đã khởi tạo dữ liệu mẫu thành công!"))