import unicodedata
from datetime import date, timedelta
from urllib.parse import quote

from django.conf import settings
from django.db import models


def _strip_accents(text):
    if not text:
        return ""
    text = text.replace("đ", "d").replace("Đ", "D")
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


class UserProfile(models.Model):
    ROLE_LANDLORD = "landlord"
    ROLE_TENANT = "tenant"

    ROLE_CHOICES = [
        (ROLE_LANDLORD, "Chủ trọ"),
        (ROLE_TENANT, "Người thuê"),
    ]

    THEME_CHOICES = [
        ("blue", "Xanh dương"),
        ("purple", "Tím"),
        ("pink", "Hồng"),
        ("slate", "Mực đen"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
        verbose_name="Tài khoản",
    )
    business_name = models.CharField(
        "Tên đơn vị cho thuê", max_length=120, blank=True, default=""
    )
    full_name = models.CharField("Họ và tên / Người đại diện", max_length=120, blank=True, default="")
    cccd = models.CharField("CCCD người đại diện", max_length=20, blank=True, default="")
    phone = models.CharField("Số điện thoại", max_length=20, blank=True, default="")
    address = models.CharField("Địa chỉ thường trú", max_length=255, blank=True, default="")
    logo = models.ImageField("Logo đơn vị", upload_to="logos/", null=True, blank=True)
    theme_color = models.CharField(
        "Màu chủ đề", max_length=20, choices=THEME_CHOICES, default="blue"
    )
    invoice_due_days = models.PositiveIntegerField(
        "Số ngày hạn thanh toán hóa đơn", default=10
    )
    contract_alert_days = models.PositiveIntegerField(
        "Cảnh báo hợp đồng sắp hết hạn (ngày)", default=30
    )
    role = models.CharField(
        "Vai trò", max_length=20, choices=ROLE_CHOICES, default=ROLE_TENANT
    )
    bank_code = models.CharField(
        "Mã ngân hàng (VietQR)", max_length=20, blank=True, default=""
    )
    bank_account = models.CharField(
        "Số tài khoản ngân hàng", max_length=40, blank=True, default=""
    )
    bank_account_name = models.CharField(
        "Tên chủ tài khoản", max_length=120, blank=True, default=""
    )
    qr_image = models.ImageField(
        "Ảnh QR cá nhân", upload_to="qr_codes/", null=True, blank=True
    )
    transfer_template = models.CharField(
        "Mẫu nội dung chuyển khoản",
        max_length=120,
        blank=True,
        default="Thanh toan {room} {month} {code}",
    )

    class Meta:
        verbose_name = "Hồ sơ tài khoản"
        verbose_name_plural = "Danh sách hồ sơ tài khoản"

    def __str__(self):
        return f"{self.full_name or self.user.username} ({self.get_role_display()})"


class Room(models.Model):
    STATUS_AVAILABLE = "Trống"
    STATUS_OCCUPIED = "Đang thuê"
    STATUS_MAINTENANCE = "Bảo trì"

    STATUS_CHOICES = [
        (STATUS_AVAILABLE, "Trống"),
        (STATUS_OCCUPIED, "Đang thuê"),
        (STATUS_MAINTENANCE, "Bảo trì"),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rooms",
        verbose_name="Chủ trọ",
    )
    code = models.CharField("Mã phòng", max_length=20, unique=True)
    district = models.CharField("Khu vực / Quận", max_length=100, blank=True, default="")
    address = models.CharField("Địa chỉ cụ thể", max_length=255, blank=True, default="")
    latitude = models.FloatField("Vĩ độ", null=True, blank=True)
    longitude = models.FloatField("Kinh độ", null=True, blank=True)
    floor = models.PositiveIntegerField("Tầng", default=1)
    area = models.FloatField("Diện tích (m²)", default=20.0)
    price = models.PositiveIntegerField("Giá thuê (VNĐ/tháng)")
    max_occupants = models.PositiveIntegerField("Số người tối đa", default=2)
    status = models.CharField(
        "Trạng thái", max_length=20, choices=STATUS_CHOICES, default=STATUS_AVAILABLE
    )
    amenities = models.CharField("Tiện nghi", max_length=255, blank=True, default="")
    description = models.TextField("Mô tả chi tiết", blank=True, default="")

    class Meta:
        ordering = ["floor", "code"]
        verbose_name = "Phòng trọ"
        verbose_name_plural = "Danh sách phòng trọ"

    def __str__(self):
        return f"{self.code} ({self.status})"

    @property
    def cover_image(self):
        return self.images.first()


class RoomImage(models.Model):
    room = models.ForeignKey(
        Room, on_delete=models.CASCADE, related_name="images", verbose_name="Phòng trọ"
    )
    image = models.ImageField("Ảnh phòng", upload_to="room_images/")
    uploaded_at = models.DateTimeField("Ngày tải lên", auto_now_add=True)

    class Meta:
        ordering = ["id"]
        verbose_name = "Ảnh phòng trọ"
        verbose_name_plural = "Danh sách ảnh phòng trọ"

    def __str__(self):
        return f"Ảnh phòng {self.room.code} #{self.id}"


class Tenant(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="managed_tenants",
        verbose_name="Chủ trọ quản lý",
    )
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tenant_profile",
        verbose_name="Tài khoản người thuê",
    )
    full_name = models.CharField("Họ và tên", max_length=120)
    cccd = models.CharField("Số CCCD/CMND", max_length=20, unique=True)
    phone = models.CharField("Số điện thoại", max_length=20)
    hometown = models.CharField("Quê quán", max_length=120, blank=True, default="")
    dob = models.DateField("Ngày sinh", null=True, blank=True)
    created_at = models.DateTimeField("Ngày tạo", auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        verbose_name = "Khách thuê"
        verbose_name_plural = "Danh sách khách thuê"

    def __str__(self):
        return f"{self.full_name} - {self.phone}"

    @property
    def current_room(self):
        active_contract = (
            self.contracts.filter(status=Contract.STATUS_ACTIVE)
            .select_related("room")
            .first()
        )
        return active_contract.room.code if active_contract else None


class Contract(models.Model):
    STATUS_ACTIVE = "Hiệu lực"
    STATUS_TERMINATED = "Đã thanh lý"

    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Hiệu lực"),
        (STATUS_TERMINATED, "Đã thanh lý"),
    ]

    room = models.ForeignKey(
        Room, on_delete=models.CASCADE, related_name="contracts", verbose_name="Phòng"
    )
    tenant = models.ForeignKey(
        Tenant, on_delete=models.CASCADE, related_name="contracts", verbose_name="Khách thuê"
    )
    start_date = models.DateField("Ngày bắt đầu")
    end_date = models.DateField("Ngày kết thúc")
    monthly_rent = models.PositiveIntegerField("Giá thuê/tháng (VNĐ)")
    deposit = models.PositiveIntegerField("Tiền cọc (VNĐ)", default=0)
    status = models.CharField(
        "Trạng thái", max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE
    )
    note = models.CharField("Ghi chú", max_length=255, blank=True, default="")

    class Meta:
        ordering = ["-id"]
        verbose_name = "Hợp đồng"
        verbose_name_plural = "Danh sách hợp đồng"

    def __str__(self):
        return f"HĐ {self.room.code} - {self.tenant.full_name} ({self.status})"

    @property
    def pending_checkout(self):
        return self.checkout_requests.filter(status=CheckoutRequest.STATUS_PENDING).first()

    @property
    def latest_checkout(self):
        return self.checkout_requests.first()

    @property
    def total_occupants(self):
        return 1 + self.roommates.count()

    @property
    def unpaid_invoices_total(self):
        return (
            self.invoices.filter(status=Invoice.STATUS_UNPAID).aggregate(
                total=models.Sum("total_amount")
            )["total"]
            or 0
        )


class ContractMember(models.Model):
    contract = models.ForeignKey(
        Contract,
        on_delete=models.CASCADE,
        related_name="roommates",
        verbose_name="Hợp đồng",
    )
    full_name = models.CharField("Họ và tên", max_length=120)
    cccd = models.CharField("Số CCCD/CMND", max_length=20, blank=True, default="")
    phone = models.CharField("Số điện thoại", max_length=20, blank=True, default="")
    dob = models.DateField("Ngày sinh", null=True, blank=True)
    relationship = models.CharField(
        "Quan hệ / Ghi chú", max_length=80, blank=True, default="Ở ghép"
    )
    created_at = models.DateTimeField("Ngày thêm", auto_now_add=True)

    class Meta:
        ordering = ["id"]
        verbose_name = "Người ở ghép"
        verbose_name_plural = "Danh sách người ở ghép"

    def __str__(self):
        return f"{self.full_name} (Phòng {self.contract.room.code})"


class CheckoutRequest(models.Model):
    STATUS_PENDING = "Chờ duyệt"
    STATUS_APPROVED = "Đã duyệt"
    STATUS_REJECTED = "Từ chối"

    STATUS_CHOICES = [
        (STATUS_PENDING, "Chờ duyệt"),
        (STATUS_APPROVED, "Đã duyệt"),
        (STATUS_REJECTED, "Từ chối"),
    ]

    contract = models.ForeignKey(
        Contract,
        on_delete=models.CASCADE,
        related_name="checkout_requests",
        verbose_name="Hợp đồng",
    )
    desired_date = models.DateField("Ngày dự kiến trả phòng")
    reason = models.CharField("Lý do trả phòng", max_length=255, blank=True, default="")
    status = models.CharField(
        "Trạng thái", max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING
    )
    deduction_amount = models.PositiveIntegerField("Tiền khấu trừ cọc (VNĐ)", default=0)
    refund_amount = models.PositiveIntegerField("Tiền cọc hoàn trả (VNĐ)", default=0)
    landlord_note = models.CharField(
        "Phản hồi của chủ trọ", max_length=255, blank=True, default=""
    )
    created_at = models.DateTimeField("Ngày gửi", auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Yêu cầu trả phòng"
        verbose_name_plural = "Danh sách yêu cầu trả phòng"

    def __str__(self):
        return f"Trả phòng {self.contract.room.code} - {self.contract.tenant.full_name} ({self.status})"


class Invoice(models.Model):
    STATUS_UNPAID = "Chưa thanh toán"
    STATUS_PAID = "Đã thanh toán"

    STATUS_CHOICES = [
        (STATUS_UNPAID, "Chưa thanh toán"),
        (STATUS_PAID, "Đã thanh toán"),
    ]

    contract = models.ForeignKey(
        Contract, on_delete=models.CASCADE, related_name="invoices", verbose_name="Hợp đồng"
    )
    billing_month = models.CharField("Tháng (YYYY-MM)", max_length=7)
    room_price = models.PositiveIntegerField("Tiền phòng")
    elec_old = models.PositiveIntegerField("Chỉ số điện cũ", default=0)
    elec_new = models.PositiveIntegerField("Chỉ số điện mới", default=0)
    elec_unit_price = models.PositiveIntegerField("Đơn giá điện (đ/kWh)", default=3500)
    water_old = models.PositiveIntegerField("Chỉ số nước cũ", default=0)
    water_new = models.PositiveIntegerField("Chỉ số nước mới", default=0)
    water_unit_price = models.PositiveIntegerField("Đơn giá nước (đ/m³)", default=20000)
    service_fee = models.PositiveIntegerField("Phí dịch vụ", default=100000)
    total_amount = models.PositiveIntegerField("Tổng tiền", default=0)
    status = models.CharField(
        "Trạng thái", max_length=20, choices=STATUS_CHOICES, default=STATUS_UNPAID
    )
    is_sent = models.BooleanField("Đã gửi thông báo", default=False)
    sent_at = models.DateTimeField("Thời điểm gửi", null=True, blank=True)
    tenant_reported_paid = models.BooleanField(
        "Người thuê báo đã chuyển khoản", default=False
    )
    reported_at = models.DateTimeField(
        "Thời điểm báo chuyển khoản", null=True, blank=True
    )
    created_at = models.DateField("Ngày lập", auto_now_add=True)
    paid_at = models.DateField("Ngày thanh toán", null=True, blank=True)

    class Meta:
        ordering = ["-billing_month", "-id"]
        unique_together = ("contract", "billing_month")
        verbose_name = "Hóa đơn"
        verbose_name_plural = "Danh sách hóa đơn"

    @property
    def invoice_code(self):
        return f"HD-IV-{self.id:05d}"

    @property
    def due_date(self):
        owner = self.contract.room.owner
        profile = getattr(owner, "profile", None) if owner else None
        days = profile.invoice_due_days if profile and profile.invoice_due_days else 10
        base = self.created_at or date.today()
        return base + timedelta(days=days)

    @property
    def prev_debt(self):
        return (
            self.contract.invoices.filter(
                status=Invoice.STATUS_UNPAID, billing_month__lt=self.billing_month
            ).aggregate(total=models.Sum("total_amount"))["total"]
            or 0
        )

    @property
    def grand_total(self):
        return self.total_amount + self.prev_debt

    @property
    def elec_used(self):
        return max(0, self.elec_new - self.elec_old)

    @property
    def elec_cost(self):
        return self.elec_used * self.elec_unit_price

    @property
    def water_used(self):
        return max(0, self.water_new - self.water_old)

    @property
    def water_cost(self):
        return self.water_used * self.water_unit_price

    @property
    def transfer_content(self):
        owner = self.contract.room.owner
        profile = getattr(owner, "profile", None) if owner else None
        template = (
            profile.transfer_template
            if profile and profile.transfer_template
            else "Thanh toan {room} {month} {code}"
        )
        parts = self.billing_month.split("-")
        month_fmt = f"{parts[1]}/{parts[0]}" if len(parts) == 2 else self.billing_month
        building = (profile.business_name if profile and profile.business_name else "QLPT")
        raw = (
            template.replace("{room}", self.contract.room.code)
            .replace("{month}", month_fmt)
            .replace("{building}", building)
            .replace("{code}", self.invoice_code)
            .replace("{tenant}", self.contract.tenant.full_name)
        )
        return _strip_accents(raw)[:90]

    @property
    def vietqr_url(self):
        owner = self.contract.room.owner
        profile = getattr(owner, "profile", None) if owner else None
        if not profile:
            return ""
        # Ưu tiên ảnh QR cá nhân nếu chủ trọ đã tải lên
        if profile.qr_image:
            return profile.qr_image.url
        if not profile.bank_code or not profile.bank_account:
            return ""
        acc_name = profile.bank_account_name or profile.full_name or ""
        return (
            f"https://img.vietqr.io/image/{quote(profile.bank_code)}-{quote(profile.bank_account)}-compact2.png"
            f"?amount={self.grand_total}&addInfo={quote(self.transfer_content)}&accountName={quote(acc_name)}"
        )

    def save(self, *args, **kwargs):
        self.total_amount = (
            self.room_price + self.elec_cost + self.water_cost + self.service_fee
        )
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.invoice_code} - {self.contract.room.code} ({self.billing_month})"


class MaintenanceRequest(models.Model):
    PRIORITY_LOW = "Thấp"
    PRIORITY_MEDIUM = "Trung bình"
    PRIORITY_HIGH = "Khẩn cấp"

    PRIORITY_CHOICES = [
        (PRIORITY_LOW, "Thấp"),
        (PRIORITY_MEDIUM, "Trung bình"),
        (PRIORITY_HIGH, "Khẩn cấp"),
    ]

    STATUS_PENDING = "Chờ xử lý"
    STATUS_IN_PROGRESS = "Đang sửa"
    STATUS_COMPLETED = "Hoàn thành"

    STATUS_CHOICES = [
        (STATUS_PENDING, "Chờ xử lý"),
        (STATUS_IN_PROGRESS, "Đang sửa"),
        (STATUS_COMPLETED, "Hoàn thành"),
    ]

    room = models.ForeignKey(
        Room,
        on_delete=models.CASCADE,
        related_name="maintenance_requests",
        verbose_name="Phòng trọ",
    )
    tenant = models.ForeignKey(
        Tenant,
        on_delete=models.CASCADE,
        related_name="maintenance_requests",
        verbose_name="Người báo cáo",
    )
    title = models.CharField("Tiêu đề sự cố", max_length=150)
    description = models.TextField("Mô tả chi tiết", blank=True, default="")
    priority = models.CharField(
        "Mức độ ưu tiên",
        max_length=20,
        choices=PRIORITY_CHOICES,
        default=PRIORITY_MEDIUM,
    )
    image = models.ImageField(
        "Ảnh minh họa", upload_to="maintenance_images/", null=True, blank=True
    )
    status = models.CharField(
        "Trạng thái",
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
    )
    landlord_note = models.CharField(
        "Phản hồi của chủ trọ", max_length=255, blank=True, default=""
    )
    created_at = models.DateTimeField("Ngày gửi", auto_now_add=True)
    updated_at = models.DateTimeField("Cập nhật lần cuối", auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Yêu cầu sửa chữa"
        verbose_name_plural = "Danh sách yêu cầu sửa chữa"

    def __str__(self):
        return f"[{self.room.code}] {self.title} ({self.status})"