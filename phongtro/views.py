import calendar
import csv
import io
from datetime import date, timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth import (
    authenticate,
    get_user_model,
    login,
    logout,
    update_session_auth_hash,
)
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Case, IntegerField, Q, Sum, Value, When
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import (
    CheckoutRequest,
    Contract,
    ContractMember,
    Invoice,
    MaintenanceRequest,
    Room,
    RoomImage,
    Tenant,
    UserProfile,
)

User = get_user_model()

BANK_CHOICES = [
    ("MB", "MB Bank (Quân Đội)"),
    ("VCB", "Vietcombank"),
    ("TCB", "Techcombank"),
    ("BIDV", "BIDV"),
    ("ICB", "VietinBank"),
    ("ACB", "ACB"),
    ("VPB", "VPBank"),
    ("TPB", "TPBank"),
    ("SACOMBANK", "Sacombank"),
    ("VIB", "VIB"),
    ("MSB", "MSB"),
    ("OCB", "OCB"),
    ("SHB", "SHB"),
    ("HDB", "HDBank"),
    ("AGRIBANK", "Agribank"),
]


def is_landlord(user):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    profile = getattr(user, "profile", None)
    return bool(profile and profile.role == UserProfile.ROLE_LANDLORD)


def get_landlord_rooms(user):
    if user.is_superuser:
        return Room.objects.all()
    return Room.objects.filter(owner=user)


def get_landlord_contracts(user):
    if user.is_superuser:
        return Contract.objects.all()
    return Contract.objects.filter(room__owner=user)


def get_landlord_invoices(user):
    if user.is_superuser:
        return Invoice.objects.all()
    return Invoice.objects.filter(contract__room__owner=user)


def get_landlord_tenants(user):
    if user.is_superuser:
        return Tenant.objects.all()
    return Tenant.objects.filter(
        Q(owner=user) | Q(contracts__room__owner=user)
    ).distinct()


def get_landlord_maintenance(user):
    if user.is_superuser:
        return MaintenanceRequest.objects.all()
    return MaintenanceRequest.objects.filter(room__owner=user)


def get_landlord_checkouts(user):
    if user.is_superuser:
        return CheckoutRequest.objects.all()
    return CheckoutRequest.objects.filter(contract__room__owner=user)


def landlord_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.warning(request, "Vui lòng đăng nhập bằng tài khoản Chủ trọ để tiếp tục.")
            return redirect("phongtro:login")
        if not is_landlord(request.user):
            messages.error(request, "Chức năng này chỉ dành cho tài khoản Chủ trọ.")
            return redirect("phongtro:rooms")
        return view_func(request, *args, **kwargs)

    return _wrapped


def register_view(request):
    if request.user.is_authenticated:
        return redirect("phongtro:dashboard" if is_landlord(request.user) else "phongtro:rooms")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        full_name = request.POST.get("full_name", "").strip()
        phone = request.POST.get("phone", "").strip()
        role = request.POST.get("role", UserProfile.ROLE_TENANT)
        password = request.POST.get("password", "")
        confirm_password = request.POST.get("confirm_password", "")

        if not username or not full_name or not phone or not password:
            messages.error(request, "Vui lòng điền đầy đủ thông tin đăng ký.")
        elif role not in (UserProfile.ROLE_LANDLORD, UserProfile.ROLE_TENANT):
            messages.error(request, "Vai trò không hợp lệ.")
        elif len(password) < 6:
            messages.error(request, "Mật khẩu phải có ít nhất 6 ký tự.")
        elif password != confirm_password:
            messages.error(request, "Mật khẩu xác nhận không khớp.")
        elif User.objects.filter(username=username).exists():
            messages.error(request, "Tên đăng nhập đã tồn tại, vui lòng chọn tên khác.")
        else:
            user = User.objects.create_user(username=username, password=password)
            UserProfile.objects.create(
                user=user,
                full_name=full_name,
                phone=phone,
                role=role,
            )
            login(request, user)
            messages.success(request, f"Đăng ký thành công! Chào mừng {full_name}.")
            return redirect("phongtro:dashboard" if is_landlord(user) else "phongtro:rooms")

    return render(request, "phongtro/register.html", {"active_nav": "register"})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("phongtro:dashboard" if is_landlord(request.user) else "phongtro:rooms")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user is None:
            messages.error(request, "Sai tên đăng nhập hoặc mật khẩu.")
        else:
            login(request, user)
            messages.success(request, "Đăng nhập thành công.")
            return redirect("phongtro:dashboard" if is_landlord(user) else "phongtro:rooms")

    return render(request, "phongtro/login.html", {"active_nav": "login"})


@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, "Bạn đã đăng xuất.")
    return redirect("phongtro:login")


@login_required
def profile_view(request):
    profile, _ = UserProfile.objects.get_or_create(
        user=request.user,
        defaults={
            "full_name": request.user.get_full_name() or request.user.username,
            "role": UserProfile.ROLE_LANDLORD if request.user.is_superuser else UserProfile.ROLE_TENANT,
        },
    )

    if request.method == "POST":
        action = request.POST.get("action", "update_info")

        if action == "update_info":
            business_name = request.POST.get("business_name", "").strip()
            full_name = request.POST.get("full_name", "").strip()
            cccd = request.POST.get("cccd", "").strip()
            phone = request.POST.get("phone", "").strip()
            address = request.POST.get("address", "").strip()
            email = request.POST.get("email", "").strip()
            theme_color = request.POST.get("theme_color", profile.theme_color).strip()
            logo_file = request.FILES.get("logo")
            qr_file = request.FILES.get("qr_image")
            remove_qr = request.POST.get("remove_qr") == "1"

            if not full_name or not phone:
                messages.error(request, "Người đại diện / Họ tên và Số điện thoại không được để trống.")
            else:
                profile.full_name = full_name
                profile.cccd = cccd
                profile.phone = phone
                profile.address = address
                if theme_color in ("blue", "purple", "pink", "slate"):
                    profile.theme_color = theme_color

                if logo_file:
                    if profile.logo:
                        profile.logo.delete(save=False)
                    profile.logo = logo_file

                if is_landlord(request.user):
                    profile.business_name = business_name
                    profile.bank_code = request.POST.get("bank_code", "").strip()
                    profile.bank_account = request.POST.get("bank_account", "").strip()
                    profile.bank_account_name = (
                        request.POST.get("bank_account_name", "").strip().upper()
                    )
                    transfer_tpl = request.POST.get("transfer_template", "").strip()
                    profile.transfer_template = (
                        transfer_tpl or "Thanh toan {room} {month} {code}"
                    )
                    due_days = int(request.POST.get("invoice_due_days") or 10)
                    alert_days = int(request.POST.get("contract_alert_days") or 30)
                    profile.invoice_due_days = max(1, min(60, due_days))
                    profile.contract_alert_days = max(1, min(180, alert_days))

                    if remove_qr and profile.qr_image:
                        profile.qr_image.delete(save=False)
                        profile.qr_image = None
                    elif qr_file:
                        if profile.qr_image:
                            profile.qr_image.delete(save=False)
                        profile.qr_image = qr_file

                profile.save()

                tenant_obj = getattr(request.user, "tenant_profile", None)
                if tenant_obj:
                    tenant_obj.full_name = full_name
                    tenant_obj.phone = phone
                    if cccd:
                        tenant_obj.cccd = cccd
                    if address:
                        tenant_obj.hometown = address
                    tenant_obj.save()

                request.user.email = email
                request.user.save(update_fields=["email"])
                messages.success(request, "Đã lưu tất cả cài đặt và thông tin cá nhân.")
            return redirect("phongtro:profile")

        elif action == "change_password":
            old_password = request.POST.get("old_password", "")
            new_password = request.POST.get("new_password", "")
            confirm_password = request.POST.get("confirm_password", "")

            if not request.user.check_password(old_password):
                messages.error(request, "Mật khẩu hiện tại không chính xác.")
            elif len(new_password) < 6:
                messages.error(request, "Mật khẩu mới phải có ít nhất 6 ký tự.")
            elif new_password != confirm_password:
                messages.error(request, "Mật khẩu xác nhận không khớp.")
            else:
                request.user.set_password(new_password)
                request.user.save()
                update_session_auth_hash(request, request.user)
                messages.success(request, "Đã đổi mật khẩu thành công.")
            return redirect(f"{reverse('phongtro:profile')}?tab=password")

    active_tab = request.GET.get("tab", "general").strip() or "general"

    return render(
        request,
        "phongtro/profile.html",
        {
            "profile": profile,
            "bank_choices": BANK_CHOICES,
            "is_landlord_user": is_landlord(request.user),
            "active_tab": active_tab,
            "active_nav": "profile",
        },
    )


def dashboard(request):
    if not is_landlord(request.user):
        return redirect("phongtro:rooms")

    rooms_qs = get_landlord_rooms(request.user)
    contracts_qs = get_landlord_contracts(request.user)
    invoices_qs = get_landlord_invoices(request.user)
    tenants_qs = get_landlord_tenants(request.user)

    total_rooms = rooms_qs.count()
    occupied_rooms = rooms_qs.filter(status=Room.STATUS_OCCUPIED).count()
    available_rooms_qs = rooms_qs.filter(status=Room.STATUS_AVAILABLE)
    maintenance_rooms = rooms_qs.filter(status=Room.STATUS_MAINTENANCE).count()

    paid_revenue = (
        invoices_qs.filter(status=Invoice.STATUS_PAID).aggregate(total=Sum("total_amount"))["total"]
        or 0
    )
    unpaid_revenue = (
        invoices_qs.filter(status=Invoice.STATUS_UNPAID).aggregate(total=Sum("total_amount"))["total"]
        or 0
    )

    profile = getattr(request.user, "profile", None)
    alert_days = profile.contract_alert_days if profile and profile.contract_alert_days else 30

    today = date.today()
    current_month = today.strftime("%Y-%m")
    soon_date = today + timedelta(days=alert_days)

    expiring_contracts = list(
        contracts_qs.filter(status=Contract.STATUS_ACTIVE, end_date__lte=soon_date)
        .select_related("room", "tenant")
        .order_by("end_date")
    )
    for c in expiring_contracts:
        c.days_left = (c.end_date - today).days

    billed_contract_ids = invoices_qs.filter(billing_month=current_month).values_list(
        "contract_id", flat=True
    )
    unbilled_contracts = (
        contracts_qs.filter(status=Contract.STATUS_ACTIVE)
        .exclude(id__in=billed_contract_ids)
        .select_related("room", "tenant")
        .order_by("room__code")
    )

    chart_labels = [f"T{m}" for m in range(1, 13)]
    chart_paid = []
    chart_unpaid = []
    for m in range(1, 13):
        m_str = f"{today.year}-{m:02d}"
        m_paid = (
            invoices_qs.filter(billing_month=m_str, status=Invoice.STATUS_PAID).aggregate(
                total=Sum("total_amount")
            )["total"]
            or 0
        )
        m_unpaid = (
            invoices_qs.filter(billing_month=m_str, status=Invoice.STATUS_UNPAID).aggregate(
                total=Sum("total_amount")
            )["total"]
            or 0
        )
        chart_paid.append(m_paid)
        chart_unpaid.append(m_unpaid)

    stats = {
        "total_rooms": total_rooms,
        "occupied_rooms": occupied_rooms,
        "available_rooms": available_rooms_qs.count(),
        "maintenance_rooms": maintenance_rooms,
        "total_tenants": tenants_qs.count(),
        "active_contracts": contracts_qs.filter(status=Contract.STATUS_ACTIVE).count(),
        "paid_revenue": paid_revenue,
        "unpaid_revenue": unpaid_revenue,
        "occupancy_rate": round(occupied_rooms / total_rooms * 100, 1) if total_rooms > 0 else 0,
        "pending_checkouts": get_landlord_checkouts(request.user)
        .filter(status=CheckoutRequest.STATUS_PENDING)
        .count(),
        "pending_maintenance": get_landlord_maintenance(request.user)
        .filter(status=MaintenanceRequest.STATUS_PENDING)
        .count(),
    }

    unpaid_invoices = (
        invoices_qs.filter(status=Invoice.STATUS_UNPAID)
        .select_related("contract__room", "contract__tenant")
        .order_by("-tenant_reported_paid", "-billing_month", "-id")
    )

    return render(
        request,
        "phongtro/dashboard.html",
        {
            "stats": stats,
            "unpaid_invoices": unpaid_invoices,
            "available_rooms": available_rooms_qs,
            "expiring_contracts": expiring_contracts,
            "unbilled_contracts": unbilled_contracts,
            "current_month": current_month,
            "alert_days": alert_days,
            "chart_year": today.year,
            "chart_data": {
                "labels": chart_labels,
                "paid": chart_paid,
                "unpaid": chart_unpaid,
            },
            "active_nav": "dashboard",
        },
    )


def _parse_coord(raw_value):
    raw_value = (raw_value or "").strip()
    if not raw_value:
        return None
    try:
        return float(raw_value)
    except ValueError:
        return None


def room_list(request):
    if request.method == "POST":
        if not is_landlord(request.user):
            messages.error(request, "Chỉ Chủ trọ mới có quyền đăng phòng mới.")
            return redirect("phongtro:rooms")

        code = request.POST.get("code", "").strip().upper()
        district = request.POST.get("district", "").strip()
        address = request.POST.get("address", "").strip()
        latitude = _parse_coord(request.POST.get("latitude"))
        longitude = _parse_coord(request.POST.get("longitude"))
        floor = int(request.POST.get("floor") or 1)
        area = float(request.POST.get("area") or 20)
        price = int(request.POST.get("price") or 0)
        max_occupants = int(request.POST.get("max_occupants") or 2)
        status = request.POST.get("status", Room.STATUS_AVAILABLE)
        amenities = request.POST.get("amenities", "").strip()
        description = request.POST.get("description", "").strip()
        uploaded_images = request.FILES.getlist("images")

        if not code or price <= 0:
            messages.error(request, "Vui lòng nhập mã phòng và giá thuê hợp lệ.")
        else:
            try:
                room = Room.objects.create(
                    owner=request.user,
                    code=code,
                    district=district,
                    address=address,
                    latitude=latitude,
                    longitude=longitude,
                    floor=floor,
                    area=area,
                    price=price,
                    max_occupants=max_occupants,
                    status=status,
                    amenities=amenities,
                    description=description,
                )
                for img in uploaded_images:
                    RoomImage.objects.create(room=room, image=img)
                messages.success(
                    request,
                    f"Đã đăng phòng {code} thành công ({len(uploaded_images)} ảnh kèm theo).",
                )
            except IntegrityError:
                messages.error(request, f"Mã phòng {code} đã tồn tại!")
        return redirect("phongtro:rooms")

    can_manage = is_landlord(request.user)
    status_filter = request.GET.get("status", "").strip() if can_manage else Room.STATUS_AVAILABLE
    district_filter = request.GET.get("district", "").strip()
    price_range = request.GET.get("price_range", "").strip()
    sort_by = request.GET.get("sort", "").strip()
    keyword = request.GET.get("q", "").strip()

    if can_manage:
        rooms = get_landlord_rooms(request.user).select_related("owner__profile").prefetch_related("images")
        if status_filter:
            rooms = rooms.filter(status=status_filter)
    else:
        rooms = (
            Room.objects.filter(status=Room.STATUS_AVAILABLE)
            .select_related("owner__profile")
            .prefetch_related("images")
        )

    if district_filter:
        rooms = rooms.filter(district__iexact=district_filter)

    if price_range == "under_2m":
        rooms = rooms.filter(price__lt=2000000)
    elif price_range == "2m_3_5m":
        rooms = rooms.filter(price__gte=2000000, price__lte=3500000)
    elif price_range == "3_5m_5m":
        rooms = rooms.filter(price__gt=3500000, price__lte=5000000)
    elif price_range == "over_5m":
        rooms = rooms.filter(price__gt=5000000)

    if keyword:
        rooms = rooms.filter(
            Q(code__icontains=keyword)
            | Q(district__icontains=keyword)
            | Q(address__icontains=keyword)
            | Q(amenities__icontains=keyword)
            | Q(description__icontains=keyword)
        )

    if sort_by == "price_asc":
        rooms = rooms.order_by("price", "code")
    elif sort_by == "price_desc":
        rooms = rooms.order_by("-price", "code")
    elif sort_by == "area_desc":
        rooms = rooms.order_by("-area", "code")

    district_qs = (
        get_landlord_rooms(request.user)
        if can_manage
        else Room.objects.filter(status=Room.STATUS_AVAILABLE)
    ).exclude(district="")
    districts = district_qs.values_list("district", flat=True).distinct().order_by("district")

    map_rooms = []
    for r in rooms:
        if r.latitude is not None and r.longitude is not None:
            map_rooms.append(
                {
                    "id": r.id,
                    "code": r.code,
                    "price": f"{r.price:,}".replace(",", ".") + " đ/tháng",
                    "status": r.status,
                    "district": r.district,
                    "address": r.address or r.district or f"Tầng {r.floor}",
                    "lat": r.latitude,
                    "lng": r.longitude,
                    "url": reverse("phongtro:room_detail", args=[r.id]),
                }
            )

    return render(
        request,
        "phongtro/rooms.html",
        {
            "rooms": rooms,
            "districts": districts,
            "district_filter": district_filter,
            "status_filter": status_filter,
            "price_range": price_range,
            "sort_by": sort_by,
            "keyword": keyword,
            "map_rooms": map_rooms,
            "can_manage": can_manage,
            "active_nav": "rooms",
        },
    )


def room_detail(request, room_id):
    room = get_object_or_404(
        Room.objects.select_related("owner__profile").prefetch_related("images"),
        pk=room_id,
    )
    can_manage = is_landlord(request.user)

    if can_manage and not request.user.is_superuser and room.owner_id != request.user.id:
        messages.error(request, "Bạn không có quyền truy cập phòng của chủ trọ khác.")
        return redirect("phongtro:rooms")

    if not can_manage and room.status != Room.STATUS_AVAILABLE:
        is_current_renter = (
            request.user.is_authenticated
            and Contract.objects.filter(
                room=room,
                tenant__user=request.user,
                status=Contract.STATUS_ACTIVE,
            ).exists()
        )
        if not is_current_renter:
            messages.warning(request, "Phòng này hiện không còn trống.")
            return redirect("phongtro:rooms")

    tenant_profile = getattr(request.user, "tenant_profile", None) if request.user.is_authenticated else None
    today = date.today()
    default_end_date = today + timedelta(days=180)

    return render(
        request,
        "phongtro/room_detail.html",
        {
            "room": room,
            "can_manage": can_manage,
            "tenant_profile": tenant_profile,
            "today": today.isoformat(),
            "default_end_date": default_end_date.isoformat(),
            "active_nav": "rooms",
        },
    )


@login_required
@require_POST
def room_rent(request, room_id):
    if is_landlord(request.user):
        messages.error(request, "Tài khoản Chủ trọ không dùng chức năng đăng ký thuê phòng.")
        return redirect("phongtro:room_detail", room_id=room_id)

    detail_url = reverse("phongtro:room_detail", args=[room_id])
    full_name = request.POST.get("full_name", "").strip()
    cccd = request.POST.get("cccd", "").strip()
    phone = request.POST.get("phone", "").strip()
    hometown = request.POST.get("hometown", "").strip()
    dob_raw = request.POST.get("dob", "").strip()
    start_date_raw = request.POST.get("start_date", "").strip()
    end_date_raw = request.POST.get("end_date", "").strip()
    note = request.POST.get("note", "").strip()

    if not full_name or not cccd or not phone or not start_date_raw or not end_date_raw:
        messages.error(request, "Vui lòng điền đầy đủ Họ tên, CCCD, Số điện thoại và Thời hạn thuê.")
        return redirect(f"{detail_url}?rent=1")

    try:
        start_date = date.fromisoformat(start_date_raw)
        end_date = date.fromisoformat(end_date_raw)
        dob = date.fromisoformat(dob_raw) if dob_raw else None
    except ValueError:
        messages.error(request, "Định dạng ngày tháng không hợp lệ.")
        return redirect(f"{detail_url}?rent=1")

    if end_date <= start_date:
        messages.error(request, "Ngày kết thúc thuê phải sau ngày bắt đầu.")
        return redirect(f"{detail_url}?rent=1")

    with transaction.atomic():
        room = get_object_or_404(Room.objects.select_for_update(), pk=room_id)
        if room.status != Room.STATUS_AVAILABLE or room.contracts.filter(status=Contract.STATUS_ACTIVE).exists():
            messages.error(request, f"Rất tiếc, phòng {room.code} vừa có người thuê hoặc không còn trống.")
            return redirect("phongtro:rooms")

        tenant = getattr(request.user, "tenant_profile", None)
        existing_by_cccd = Tenant.objects.filter(cccd=cccd).first()

        if existing_by_cccd and existing_by_cccd.user_id and existing_by_cccd.user_id != request.user.id:
            messages.error(request, "Số CCCD này đã được đăng ký bởi một tài khoản khác.")
            return redirect(f"{detail_url}?rent=1")

        if tenant is None and existing_by_cccd is not None:
            tenant = existing_by_cccd

        try:
            if tenant is not None:
                tenant.user = request.user
                tenant.full_name = full_name
                tenant.cccd = cccd
                tenant.phone = phone
                tenant.hometown = hometown
                tenant.dob = dob
                tenant.save()
            else:
                tenant = Tenant.objects.create(
                    owner=room.owner,
                    user=request.user,
                    full_name=full_name,
                    cccd=cccd,
                    phone=phone,
                    hometown=hometown,
                    dob=dob,
                )
        except IntegrityError:
            messages.error(request, "Số CCCD này đã tồn tại trong hệ thống.")
            return redirect(f"{detail_url}?rent=1")

        profile = getattr(request.user, "profile", None)
        if profile:
            profile.full_name = full_name
            profile.phone = phone
            profile.save(update_fields=["full_name", "phone"])

        Contract.objects.create(
            room=room,
            tenant=tenant,
            start_date=start_date,
            end_date=end_date,
            monthly_rent=room.price,
            deposit=room.price,
            status=Contract.STATUS_ACTIVE,
            note=note or "Người thuê đăng ký trực tuyến",
        )
        room.status = Room.STATUS_OCCUPIED
        room.save(update_fields=["status"])

    messages.success(
        request,
        f"Thuê phòng {room.code} thành công! Hợp đồng đã được tạo và kích hoạt.",
    )
    return redirect("phongtro:my_rental")


@login_required
def my_rental(request):
    if is_landlord(request.user):
        return redirect("phongtro:contracts")

    tenant = getattr(request.user, "tenant_profile", None)
    active_contracts = Contract.objects.none()
    past_contracts = Contract.objects.none()
    invoices = Invoice.objects.none()
    maintenance_requests = MaintenanceRequest.objects.none()

    if tenant:
        active_contracts = (
            tenant.contracts.filter(status=Contract.STATUS_ACTIVE)
            .select_related("room__owner__profile")
            .prefetch_related("room__images", "checkout_requests", "roommates")
        )
        past_contracts = (
            tenant.contracts.filter(status=Contract.STATUS_TERMINATED)
            .select_related("room")
            .prefetch_related("checkout_requests")
        )
        invoices = (
            Invoice.objects.filter(contract__tenant=tenant)
            .select_related("contract__room__owner__profile")
            .order_by("-billing_month", "-id")
        )
        maintenance_requests = (
            tenant.maintenance_requests.select_related("room")
            .order_by("-created_at", "-id")
        )

    today = date.today()
    default_checkout_date = today + timedelta(days=7)

    return render(
        request,
        "phongtro/my_rental.html",
        {
            "tenant": tenant,
            "active_contracts": active_contracts,
            "past_contracts": past_contracts,
            "invoices": invoices,
            "maintenance_requests": maintenance_requests,
            "today": today.isoformat(),
            "default_checkout_date": default_checkout_date.isoformat(),
            "active_nav": "my_rental",
        },
    )


@login_required
@require_POST
def invoice_report_paid(request, invoice_id):
    tenant = getattr(request.user, "tenant_profile", None)
    invoice = get_object_or_404(Invoice, pk=invoice_id, contract__tenant=tenant)

    if invoice.status == Invoice.STATUS_UNPAID:
        invoice.tenant_reported_paid = True
        invoice.reported_at = timezone.now()
        invoice.save(update_fields=["tenant_reported_paid", "reported_at"])
        messages.success(
            request,
            f"Đã gửi xác nhận chuyển khoản cho hóa đơn tháng {invoice.billing_month}. Chủ trọ sẽ kiểm tra và duyệt.",
        )
    return redirect("phongtro:my_rental")


@login_required
@require_POST
def checkout_create(request):
    if is_landlord(request.user):
        messages.error(request, "Tài khoản Chủ trọ không dùng chức năng này.")
        return redirect("phongtro:contracts")

    tenant = getattr(request.user, "tenant_profile", None)
    if not tenant:
        messages.error(request, "Bạn chưa có hợp đồng thuê phòng nào.")
        return redirect("phongtro:my_rental")

    contract_id = request.POST.get("contract_id")
    desired_date_raw = request.POST.get("desired_date", "").strip()
    reason = request.POST.get("reason", "").strip()

    contract = get_object_or_404(
        Contract,
        pk=contract_id,
        tenant=tenant,
        status=Contract.STATUS_ACTIVE,
    )

    if contract.checkout_requests.filter(status=CheckoutRequest.STATUS_PENDING).exists():
        messages.warning(
            request,
            f"Bạn đã gửi yêu cầu trả phòng {contract.room.code} và đang chờ chủ trọ duyệt.",
        )
        return redirect("phongtro:my_rental")

    if not desired_date_raw:
        messages.error(request, "Vui lòng chọn ngày dự kiến trả phòng.")
        return redirect("phongtro:my_rental")

    try:
        desired_date = date.fromisoformat(desired_date_raw)
    except ValueError:
        messages.error(request, "Ngày dự kiến trả phòng không hợp lệ.")
        return redirect("phongtro:my_rental")

    CheckoutRequest.objects.create(
        contract=contract,
        desired_date=desired_date,
        reason=reason,
    )
    messages.success(
        request,
        f"Đã gửi yêu cầu trả phòng {contract.room.code} (ngày dự kiến {desired_date.strftime('%d/%m/%Y')}). Vui lòng chờ chủ trọ xác nhận.",
    )
    return redirect("phongtro:my_rental")


@login_required
@require_POST
def checkout_cancel(request, req_id):
    tenant = getattr(request.user, "tenant_profile", None)
    req = get_object_or_404(CheckoutRequest, pk=req_id, contract__tenant=tenant)

    if req.status == CheckoutRequest.STATUS_PENDING:
        req.delete()
        messages.success(request, "Đã hủy yêu cầu trả phòng.")
    else:
        messages.error(request, "Không thể hủy yêu cầu đã được chủ trọ xử lý.")
    return redirect("phongtro:my_rental")


@landlord_required
@require_POST
def checkout_handle(request, req_id):
    action = request.POST.get("action")
    landlord_note = request.POST.get("landlord_note", "").strip()
    deduction_amount = max(0, int(request.POST.get("deduction_amount") or 0))

    with transaction.atomic():
        req = get_object_or_404(
            get_landlord_checkouts(request.user).select_for_update(), pk=req_id
        )
        if req.status != CheckoutRequest.STATUS_PENDING:
            messages.warning(request, "Yêu cầu trả phòng này đã được xử lý trước đó.")
            return redirect("phongtro:contracts")

        contract = req.contract
        if action == "approve":
            refund_amount = max(0, contract.deposit - deduction_amount)
            req.status = CheckoutRequest.STATUS_APPROVED
            req.deduction_amount = deduction_amount
            req.refund_amount = refund_amount
            req.landlord_note = landlord_note
            req.save(
                update_fields=[
                    "status",
                    "deduction_amount",
                    "refund_amount",
                    "landlord_note",
                ]
            )

            if contract.status == Contract.STATUS_ACTIVE:
                contract.status = Contract.STATUS_TERMINATED
                contract.save(update_fields=["status"])
                contract.room.status = Room.STATUS_AVAILABLE
                contract.room.save(update_fields=["status"])

            refund_fmt = f"{refund_amount:,}".replace(",", ".") + " đ"
            messages.success(
                request,
                f"Đã duyệt trả phòng {contract.room.code}, hoàn trả cọc {refund_fmt} và mở lại phòng Trống.",
            )
        elif action == "reject":
            req.status = CheckoutRequest.STATUS_REJECTED
            req.landlord_note = landlord_note
            req.save(update_fields=["status", "landlord_note"])
            messages.success(
                request,
                f"Đã từ chối yêu cầu trả phòng {contract.room.code}.",
            )

    return redirect("phongtro:contracts")


@login_required
@require_POST
def maintenance_create(request):
    if is_landlord(request.user):
        messages.error(request, "Tài khoản Chủ trọ không sử dụng chức năng gửi báo cáo sự cố.")
        return redirect("phongtro:maintenance")

    tenant = getattr(request.user, "tenant_profile", None)
    if not tenant:
        messages.error(request, "Bạn chưa có hợp đồng thuê phòng nào.")
        return redirect("phongtro:my_rental")

    room_id = request.POST.get("room_id")
    title = request.POST.get("title", "").strip()
    description = request.POST.get("description", "").strip()
    priority = request.POST.get("priority", MaintenanceRequest.PRIORITY_MEDIUM)
    image = request.FILES.get("image")

    active_contract = tenant.contracts.filter(
        room_id=room_id, status=Contract.STATUS_ACTIVE
    ).select_related("room").first()

    if not active_contract:
        messages.error(request, "Phòng được chọn không nằm trong hợp đồng đang hiệu lực của bạn.")
        return redirect("phongtro:my_rental")

    if not title:
        messages.error(request, "Vui lòng nhập tiêu đề sự cố cần sửa chữa.")
        return redirect("phongtro:my_rental")

    if priority not in (
        MaintenanceRequest.PRIORITY_LOW,
        MaintenanceRequest.PRIORITY_MEDIUM,
        MaintenanceRequest.PRIORITY_HIGH,
    ):
        priority = MaintenanceRequest.PRIORITY_MEDIUM

    MaintenanceRequest.objects.create(
        room=active_contract.room,
        tenant=tenant,
        title=title,
        description=description,
        priority=priority,
        image=image,
    )
    messages.success(
        request,
        f"Đã gửi yêu cầu sửa chữa cho phòng {active_contract.room.code}. Chủ trọ sẽ sớm phản hồi.",
    )
    return redirect("phongtro:my_rental")


@landlord_required
def maintenance_list(request):
    status_filter = request.GET.get("status", "").strip()
    keyword = request.GET.get("q", "").strip()

    base_qs = get_landlord_maintenance(request.user)
    requests_qs = base_qs.select_related("room", "tenant").annotate(
        sort_order=Case(
            When(status=MaintenanceRequest.STATUS_PENDING, then=Value(0)),
            When(status=MaintenanceRequest.STATUS_IN_PROGRESS, then=Value(1)),
            default=Value(2),
            output_field=IntegerField(),
        )
    ).order_by("sort_order", "-created_at", "-id")

    if status_filter:
        requests_qs = requests_qs.filter(status=status_filter)
    if keyword:
        requests_qs = requests_qs.filter(
            Q(room__code__icontains=keyword)
            | Q(tenant__full_name__icontains=keyword)
            | Q(title__icontains=keyword)
            | Q(description__icontains=keyword)
        )

    pending_count = base_qs.filter(status=MaintenanceRequest.STATUS_PENDING).count()

    return render(
        request,
        "phongtro/maintenance.html",
        {
            "maintenance_requests": requests_qs,
            "status_filter": status_filter,
            "keyword": keyword,
            "pending_count": pending_count,
            "active_nav": "maintenance",
        },
    )


@landlord_required
@require_POST
def maintenance_update(request, req_id):
    req = get_object_or_404(get_landlord_maintenance(request.user), pk=req_id)
    new_status = request.POST.get("status", req.status)
    landlord_note = request.POST.get("landlord_note", "").strip()

    if new_status in (
        MaintenanceRequest.STATUS_PENDING,
        MaintenanceRequest.STATUS_IN_PROGRESS,
        MaintenanceRequest.STATUS_COMPLETED,
    ):
        req.status = new_status
        req.landlord_note = landlord_note
        req.save(update_fields=["status", "landlord_note", "updated_at"])
        messages.success(
            request,
            f"Đã cập nhật trạng thái sự cố phòng {req.room.code} sang '{req.status}'.",
        )
    return redirect("phongtro:maintenance")


@login_required
@require_POST
def maintenance_delete(request, req_id):
    if is_landlord(request.user):
        req = get_object_or_404(get_landlord_maintenance(request.user), pk=req_id)
        if req.image:
            req.image.delete(save=False)
        req.delete()
        messages.success(request, "Đã xóa yêu cầu sửa chữa.")
        return redirect("phongtro:maintenance")

    req = get_object_or_404(MaintenanceRequest, pk=req_id)
    tenant = getattr(request.user, "tenant_profile", None)
    if tenant and req.tenant_id == tenant.id and req.status == MaintenanceRequest.STATUS_PENDING:
        if req.image:
            req.image.delete(save=False)
        req.delete()
        messages.success(request, "Đã hủy yêu cầu báo cáo sự cố.")
    else:
        messages.error(request, "Bạn không thể xóa yêu cầu này vì chủ trọ đã tiếp nhận xử lý.")
    return redirect("phongtro:my_rental")


@landlord_required
@require_POST
def room_edit(request, room_id):
    room = get_object_or_404(get_landlord_rooms(request.user), pk=room_id)
    detail_url = reverse("phongtro:room_detail", args=[room.id])

    code = request.POST.get("code", "").strip().upper()
    district = request.POST.get("district", "").strip()
    address = request.POST.get("address", "").strip()
    clear_location = request.POST.get("clear_location") == "1"
    latitude = None if clear_location else _parse_coord(request.POST.get("latitude"))
    longitude = None if clear_location else _parse_coord(request.POST.get("longitude"))
    floor = int(request.POST.get("floor") or 1)
    area = float(request.POST.get("area") or 20)
    price = int(request.POST.get("price") or 0)
    max_occupants = int(request.POST.get("max_occupants") or 2)
    status = request.POST.get("status", room.status)
    amenities = request.POST.get("amenities", "").strip()
    description = request.POST.get("description", "").strip()

    if not code or price <= 0:
        messages.error(request, "Vui lòng nhập mã phòng và giá thuê hợp lệ.")
        return redirect(f"{detail_url}?edit=1")

    if (
        status == Room.STATUS_AVAILABLE
        and room.contracts.filter(status=Contract.STATUS_ACTIVE).exists()
    ):
        messages.error(
            request,
            f"Phòng {room.code} đang có hợp đồng hiệu lực, vui lòng thanh lý hợp đồng trước khi chuyển sang Trống.",
        )
        return redirect(f"{detail_url}?edit=1")

    try:
        room.code = code
        room.district = district
        room.address = address
        room.latitude = latitude
        room.longitude = longitude
        room.floor = floor
        room.area = area
        room.price = price
        room.max_occupants = max_occupants
        room.status = status
        room.amenities = amenities
        room.description = description
        room.save()
        messages.success(request, f"Đã cập nhật thông tin phòng {room.code}.")
    except IntegrityError:
        messages.error(request, f"Mã phòng {code} đã tồn tại!")
        return redirect(f"{detail_url}?edit=1")

    return redirect(detail_url)


@landlord_required
@require_POST
def room_add_images(request, room_id):
    room = get_object_or_404(get_landlord_rooms(request.user), pk=room_id)
    uploaded_images = request.FILES.getlist("images")
    if not uploaded_images:
        messages.warning(request, "Vui lòng chọn ít nhất 1 ảnh để tải lên.")
    else:
        for img in uploaded_images:
            RoomImage.objects.create(room=room, image=img)
        messages.success(request, f"Đã thêm {len(uploaded_images)} ảnh cho phòng {room.code}.")
    return redirect("phongtro:room_detail", room_id=room.id)


@landlord_required
@require_POST
def room_image_delete(request, image_id):
    img = get_object_or_404(
        RoomImage.objects.filter(room__in=get_landlord_rooms(request.user)), pk=image_id
    )
    room_id = img.room_id
    if img.image:
        img.image.delete(save=False)
    img.delete()
    messages.success(request, "Đã xóa ảnh phòng.")
    return redirect("phongtro:room_detail", room_id=room_id)


@landlord_required
@require_POST
def room_delete(request, room_id):
    room = get_object_or_404(get_landlord_rooms(request.user), pk=room_id)

    has_active_contract = room.contracts.filter(status=Contract.STATUS_ACTIVE).exists()
    has_unpaid_invoice = Invoice.objects.filter(
        contract__room=room, status=Invoice.STATUS_UNPAID
    ).exists()

    if has_active_contract or has_unpaid_invoice:
        messages.error(
            request,
            f"Không thể xóa phòng {room.code} vì đang có hợp đồng hiệu lực hoặc hóa đơn chưa thanh toán.",
        )
        return redirect("phongtro:rooms")

    code = room.code
    for img in room.images.all():
        if img.image:
            img.image.delete(save=False)
    room.delete()
    messages.success(request, f"Đã xóa vĩnh viễn phòng {code} và các dữ liệu cũ liên quan.")
    return redirect("phongtro:rooms")


@landlord_required
def tenant_list(request):
    if request.method == "POST":
        full_name = request.POST.get("full_name", "").strip()
        cccd = request.POST.get("cccd", "").strip()
        phone = request.POST.get("phone", "").strip()
        hometown = request.POST.get("hometown", "").strip()
        dob = request.POST.get("dob", "").strip() or None

        if not full_name or not cccd or not phone:
            messages.error(request, "Vui lòng nhập đầy đủ Họ tên, số CCCD và Số điện thoại.")
        else:
            try:
                Tenant.objects.create(
                    owner=request.user,
                    full_name=full_name,
                    cccd=cccd,
                    phone=phone,
                    hometown=hometown,
                    dob=dob,
                )
                messages.success(request, f"Đã thêm khách thuê {full_name}.")
            except IntegrityError:
                messages.error(request, "Số CCCD này đã tồn tại trong hệ thống.")
        return redirect("phongtro:tenants")

    keyword = request.GET.get("q", "").strip()
    tenants = get_landlord_tenants(request.user).prefetch_related("contracts__room")
    if keyword:
        tenants = tenants.filter(
            Q(full_name__icontains=keyword)
            | Q(cccd__icontains=keyword)
            | Q(phone__icontains=keyword)
        )

    return render(
        request,
        "phongtro/tenants.html",
        {
            "tenants": tenants,
            "keyword": keyword,
            "active_nav": "tenants",
        },
    )


@landlord_required
@require_POST
def tenant_edit(request, tenant_id):
    tenant = get_object_or_404(get_landlord_tenants(request.user), pk=tenant_id)
    full_name = request.POST.get("full_name", "").strip()
    cccd = request.POST.get("cccd", "").strip()
    phone = request.POST.get("phone", "").strip()
    hometown = request.POST.get("hometown", "").strip()
    dob = request.POST.get("dob", "").strip() or None

    if not full_name or not cccd or not phone:
        messages.error(request, "Vui lòng nhập đầy đủ Họ tên, số CCCD và Số điện thoại.")
        return redirect("phongtro:tenants")

    try:
        tenant.full_name = full_name
        tenant.cccd = cccd
        tenant.phone = phone
        tenant.hometown = hometown
        tenant.dob = dob
        tenant.save()

        if tenant.user and hasattr(tenant.user, "profile"):
            tenant.user.profile.full_name = full_name
            tenant.user.profile.phone = phone
            tenant.user.profile.save(update_fields=["full_name", "phone"])

        messages.success(request, f"Đã cập nhật thông tin khách thuê {full_name}.")
    except IntegrityError:
        messages.error(request, "Số CCCD này đã thuộc về một khách thuê khác.")

    return redirect("phongtro:tenants")


@landlord_required
@require_POST
def tenant_delete(request, tenant_id):
    tenant = get_object_or_404(get_landlord_tenants(request.user), pk=tenant_id)

    has_active_contract = tenant.contracts.filter(status=Contract.STATUS_ACTIVE).exists()
    has_unpaid_invoice = Invoice.objects.filter(
        contract__tenant=tenant, status=Invoice.STATUS_UNPAID
    ).exists()

    if has_active_contract or has_unpaid_invoice:
        messages.error(
            request,
            f"Không thể xóa khách thuê {tenant.full_name} vì đang có hợp đồng hiệu lực hoặc hóa đơn chưa thanh toán.",
        )
        return redirect("phongtro:tenants")

    name = tenant.full_name
    tenant.delete()
    messages.success(request, f"Đã xóa vĩnh viễn hồ sơ khách thuê {name}.")
    return redirect("phongtro:tenants")


@landlord_required
def contract_list(request):
    if request.method == "POST":
        room_id = request.POST.get("room_id")
        tenant_id = request.POST.get("tenant_id")
        start_date = request.POST.get("start_date", "").strip()
        end_date = request.POST.get("end_date", "").strip()
        monthly_rent = int(request.POST.get("monthly_rent") or 0)
        deposit = int(request.POST.get("deposit") or 0)
        note = request.POST.get("note", "").strip()

        if not room_id or not tenant_id or not start_date or not end_date or monthly_rent <= 0:
            messages.error(request, "Vui lòng điền đầy đủ thông tin hợp đồng.")
        else:
            room = get_object_or_404(get_landlord_rooms(request.user), pk=room_id)
            tenant = get_object_or_404(get_landlord_tenants(request.user), pk=tenant_id)
            Contract.objects.create(
                room=room,
                tenant=tenant,
                start_date=start_date,
                end_date=end_date,
                monthly_rent=monthly_rent,
                deposit=deposit,
                status=Contract.STATUS_ACTIVE,
                note=note,
            )
            room.status = Room.STATUS_OCCUPIED
            room.save(update_fields=["status"])
            messages.success(
                request,
                f"Đã tạo hợp đồng cho phòng {room.code} và cập nhật sang trạng thái Đang thuê.",
            )
        return redirect("phongtro:contracts")

    contracts = (
        get_landlord_contracts(request.user)
        .select_related("room", "tenant")
        .prefetch_related("checkout_requests", "roommates")
        .annotate(
            sort_order=Case(
                When(status=Contract.STATUS_ACTIVE, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )
        .order_by("sort_order", "-id")
    )
    pending_checkouts = (
        get_landlord_checkouts(request.user)
        .filter(status=CheckoutRequest.STATUS_PENDING)
        .select_related("contract__room", "contract__tenant")
        .order_by("desired_date", "created_at")
    )
    available_rooms = get_landlord_rooms(request.user).filter(status=Room.STATUS_AVAILABLE)
    tenants = get_landlord_tenants(request.user).order_by("full_name")

    return render(
        request,
        "phongtro/contracts.html",
        {
            "contracts": contracts,
            "pending_checkouts": pending_checkouts,
            "available_rooms": available_rooms,
            "tenants": tenants,
            "today": date.today().isoformat(),
            "active_nav": "contracts",
        },
    )


@landlord_required
@require_POST
def contract_extend(request, contract_id):
    contract = get_object_or_404(
        get_landlord_contracts(request.user), pk=contract_id, status=Contract.STATUS_ACTIVE
    )
    new_end_date_raw = request.POST.get("end_date", "").strip()
    new_rent = int(request.POST.get("monthly_rent") or contract.monthly_rent)
    note = request.POST.get("note", "").strip()

    try:
        new_end_date = date.fromisoformat(new_end_date_raw)
    except ValueError:
        messages.error(request, "Ngày kết thúc gia hạn không hợp lệ.")
        return redirect("phongtro:contracts")

    if new_end_date <= contract.start_date:
        messages.error(request, "Ngày kết thúc mới phải sau ngày bắt đầu hợp đồng.")
        return redirect("phongtro:contracts")

    contract.end_date = new_end_date
    if new_rent > 0:
        contract.monthly_rent = new_rent
    if note:
        contract.note = note
    contract.save(update_fields=["end_date", "monthly_rent", "note"])
    messages.success(
        request,
        f"Đã gia hạn hợp đồng phòng {contract.room.code} đến ngày {new_end_date.strftime('%d/%m/%Y')}.",
    )
    return redirect("phongtro:contracts")


@landlord_required
def contract_print(request, contract_id):
    contract = get_object_or_404(
        get_landlord_contracts(request.user)
        .select_related("room__owner__profile", "tenant")
        .prefetch_related("roommates"),
        pk=contract_id,
    )
    return render(request, "phongtro/contract_print.html", {"c": contract})


@landlord_required
@require_POST
def roommate_add(request, contract_id):
    contract = get_object_or_404(
        get_landlord_contracts(request.user), pk=contract_id, status=Contract.STATUS_ACTIVE
    )
    full_name = request.POST.get("full_name", "").strip()
    cccd = request.POST.get("cccd", "").strip()
    phone = request.POST.get("phone", "").strip()
    dob = request.POST.get("dob", "").strip() or None
    relationship = request.POST.get("relationship", "").strip() or "Ở ghép"

    if not full_name:
        messages.error(request, "Vui lòng nhập họ tên người ở ghép.")
        return redirect("phongtro:contracts")

    if contract.total_occupants >= contract.room.max_occupants:
        messages.warning(
            request,
            f"Phòng {contract.room.code} đã đạt sức chứa tối đa ({contract.room.max_occupants} người).",
        )
        return redirect("phongtro:contracts")

    ContractMember.objects.create(
        contract=contract,
        full_name=full_name,
        cccd=cccd,
        phone=phone,
        dob=dob,
        relationship=relationship,
    )
    messages.success(
        request, f"Đã thêm người ở ghép {full_name} vào phòng {contract.room.code}."
    )
    return redirect("phongtro:contracts")


@landlord_required
@require_POST
def roommate_delete(request, member_id):
    member = get_object_or_404(
        ContractMember.objects.filter(contract__in=get_landlord_contracts(request.user)),
        pk=member_id,
    )
    name = member.full_name
    room_code = member.contract.room.code
    member.delete()
    messages.success(request, f"Đã xóa {name} khỏi danh sách ở ghép phòng {room_code}.")
    return redirect("phongtro:contracts")


@landlord_required
@require_POST
def contract_terminate(request, contract_id):
    contract = get_object_or_404(get_landlord_contracts(request.user), pk=contract_id)
    if contract.status == Contract.STATUS_ACTIVE:
        contract.status = Contract.STATUS_TERMINATED
        contract.save(update_fields=["status"])
        contract.room.status = Room.STATUS_AVAILABLE
        contract.room.save(update_fields=["status"])
        contract.checkout_requests.filter(status=CheckoutRequest.STATUS_PENDING).update(
            status=CheckoutRequest.STATUS_APPROVED,
            refund_amount=contract.deposit,
        )
        messages.success(
            request,
            f"Đã thanh lý hợp đồng phòng {contract.room.code} và chuyển phòng về trạng thái Trống.",
        )
    return redirect("phongtro:contracts")


def _shift_month(ym_str, delta):
    try:
        y, m = map(int, ym_str.split("-"))
    except ValueError:
        today = date.today()
        y, m = today.year, today.month
    m += delta
    while m > 12:
        m -= 12
        y += 1
    while m < 1:
        m += 12
        y -= 1
    return f"{y:04d}-{m:02d}"


@landlord_required
def invoice_list(request):
    contracts_qs = get_landlord_contracts(request.user)
    invoices_qs = get_landlord_invoices(request.user)

    if request.method == "POST":
        contract_id = request.POST.get("contract_id")
        billing_month = request.POST.get("billing_month", "").strip()
        elec_old = int(request.POST.get("elec_old") or 0)
        elec_new = int(request.POST.get("elec_new") or 0)
        elec_unit_price = int(request.POST.get("elec_unit_price") or 3500)
        water_old = int(request.POST.get("water_old") or 0)
        water_new = int(request.POST.get("water_new") or 0)
        water_unit_price = int(request.POST.get("water_unit_price") or 20000)
        service_fee = int(request.POST.get("service_fee") or 0)

        contract = contracts_qs.filter(pk=contract_id, status=Contract.STATUS_ACTIVE).first()
        if not contract or not billing_month:
            messages.error(request, "Vui lòng chọn hợp đồng hiệu lực và tháng lập hóa đơn.")
        elif elec_new < elec_old or water_new < water_old:
            messages.error(request, "Chỉ số điện/nước mới không được nhỏ hơn chỉ số cũ.")
        else:
            try:
                Invoice.objects.create(
                    contract=contract,
                    billing_month=billing_month,
                    room_price=contract.monthly_rent,
                    elec_old=elec_old,
                    elec_new=elec_new,
                    elec_unit_price=elec_unit_price,
                    water_old=water_old,
                    water_new=water_new,
                    water_unit_price=water_unit_price,
                    service_fee=service_fee,
                    status=Invoice.STATUS_UNPAID,
                )
                messages.success(request, f"Đã lập hóa đơn tháng {billing_month} thành công.")
            except IntegrityError:
                messages.error(request, f"Phòng này đã có hóa đơn cho tháng {billing_month}.")
        return redirect(f"{reverse('phongtro:invoices')}?month={billing_month or date.today().strftime('%Y-%m')}")

    today = date.today()
    selected_month = request.GET.get("month", "").strip() or today.strftime("%Y-%m")
    try:
        sel_year, sel_month_num = map(int, selected_month.split("-"))
        last_day = calendar.monthrange(sel_year, sel_month_num)[1]
    except ValueError:
        selected_month = today.strftime("%Y-%m")
        sel_year, sel_month_num = today.year, today.month
        last_day = calendar.monthrange(sel_year, sel_month_num)[1]

    prev_month = _shift_month(selected_month, -1)
    next_month = _shift_month(selected_month, 1)
    period_short = f"01/{sel_month_num:02d} → {last_day:02d}/{sel_month_num:02d}"
    period_full = f"01/{sel_month_num:02d}/{sel_year} – {last_day:02d}/{sel_month_num:02d}/{sel_year}"
    month_label_vi = f"Tháng {sel_month_num:02d}/{sel_year}"
    invoice_period_label = f"{sel_month_num:02d}/{sel_year}"

    active_tab = request.GET.get("tab", "rooms").strip() or "rooms"
    room_filter = request.GET.get("filter", "all").strip() or "all"
    keyword = request.GET.get("q", "").strip()

    month_invoices = list(
        invoices_qs.filter(billing_month=selected_month)
        .select_related("contract__room__owner__profile", "contract__tenant")
        .prefetch_related("contract__roommates")
    )
    invoice_by_contract = {inv.contract_id: inv for inv in month_invoices}

    active_contracts = list(
        contracts_qs.filter(status=Contract.STATUS_ACTIVE)
        .select_related("room__owner__profile", "tenant")
        .prefetch_related("roommates")
        .order_by("room__code")
    )

    room_rows = []
    total_receivable = 0
    total_collected = 0
    total_remaining = 0

    for c in active_contracts:
        inv = invoice_by_contract.get(c.id)
        prev_inv = (
            c.invoices.filter(billing_month__lt=selected_month)
            .order_by("-billing_month", "-id")
            .first()
        )
        default_elec_old = inv.elec_old if inv else (prev_inv.elec_new if prev_inv else 0)
        default_water_old = inv.water_old if inv else (prev_inv.water_new if prev_inv else 0)

        prev_debt = (
            c.invoices.filter(
                status=Invoice.STATUS_UNPAID, billing_month__lt=selected_month
            ).aggregate(total=Sum("total_amount"))["total"]
            or 0
        )

        if inv:
            amount = inv.total_amount
            paid_amt = inv.total_amount if inv.status == Invoice.STATUS_PAID else 0
            debt_amt = (inv.total_amount if inv.status == Invoice.STATUS_UNPAID else 0) + prev_debt
            total_receivable += amount
            total_collected += paid_amt
            if inv.status == Invoice.STATUS_UNPAID:
                total_remaining += inv.total_amount
        else:
            amount = c.monthly_rent
            paid_amt = 0
            debt_amt = prev_debt

        is_missing = inv is None
        is_unsent = inv is not None and not inv.is_sent
        is_unpaid = (inv is not None and inv.status == Invoice.STATUS_UNPAID) or prev_debt > 0

        room_rows.append(
            {
                "contract": c,
                "invoice": inv,
                "default_elec_old": default_elec_old,
                "default_water_old": default_water_old,
                "prev_debt": prev_debt,
                "amount": amount,
                "paid_amt": paid_amt,
                "debt_amt": debt_amt,
                "is_missing": is_missing,
                "is_unsent": is_unsent,
                "is_unpaid": is_unpaid,
            }
        )

    if keyword:
        kw = keyword.lower()
        room_rows = [
            r
            for r in room_rows
            if kw in r["contract"].room.code.lower()
            or kw in r["contract"].tenant.full_name.lower()
            or kw in r["contract"].tenant.phone.lower()
            or (r["invoice"] and kw in r["invoice"].invoice_code.lower())
        ]

    count_all = len(room_rows)
    count_missing = sum(1 for r in room_rows if r["is_missing"])
    count_unsent = sum(1 for r in room_rows if r["is_unsent"])
    count_unpaid = sum(1 for r in room_rows if r["is_unpaid"])

    if room_filter == "missing":
        filtered_room_rows = [r for r in room_rows if r["is_missing"]]
    elif room_filter == "unsent":
        filtered_room_rows = [r for r in room_rows if r["is_unsent"]]
    elif room_filter == "unpaid":
        filtered_room_rows = [r for r in room_rows if r["is_unpaid"]]
    else:
        filtered_room_rows = room_rows

    all_invoices = invoices_qs.select_related("contract__room", "contract__tenant").order_by(
        "-billing_month", "contract__room__code"
    )
    if keyword:
        all_invoices = all_invoices.filter(
            Q(contract__room__code__icontains=keyword)
            | Q(contract__tenant__full_name__icontains=keyword)
            | Q(contract__tenant__phone__icontains=keyword)
        )

    return render(
        request,
        "phongtro/invoices.html",
        {
            "selected_month": selected_month,
            "prev_month": prev_month,
            "next_month": next_month,
            "month_label_vi": month_label_vi,
            "invoice_period_label": invoice_period_label,
            "period_short": period_short,
            "period_full": period_full,
            "active_tab": active_tab,
            "room_filter": room_filter,
            "keyword": keyword,
            "room_rows": filtered_room_rows,
            "all_room_rows": room_rows,
            "all_invoices": all_invoices,
            "summary": {
                "receivable": total_receivable,
                "collected": total_collected,
                "remaining": total_remaining,
                "active_rooms": len(active_contracts),
                "count_all": count_all,
                "count_missing": count_missing,
                "count_unsent": count_unsent,
                "count_unpaid": count_unpaid,
            },
            "active_nav": "invoices",
        },
    )


@landlord_required
@require_POST
def invoice_bulk_create(request):
    billing_month = request.POST.get("billing_month", "").strip() or date.today().strftime("%Y-%m")
    elec_unit_price = int(request.POST.get("elec_unit_price") or 3500)
    water_unit_price = int(request.POST.get("water_unit_price") or 20000)
    service_fee = int(request.POST.get("service_fee") or 100000)

    contract_ids = request.POST.getlist("contract_ids")
    contracts_map = {
        str(c.id): c
        for c in get_landlord_contracts(request.user).filter(
            pk__in=contract_ids, status=Contract.STATUS_ACTIVE
        )
    }

    created_count = 0
    updated_count = 0
    error_rooms = []

    for cid in contract_ids:
        contract = contracts_map.get(str(cid))
        if not contract:
            continue
        elec_new_raw = request.POST.get(f"elec_new_{cid}", "").strip()
        water_new_raw = request.POST.get(f"water_new_{cid}", "").strip()
        if elec_new_raw == "" and water_new_raw == "":
            continue

        elec_old = int(request.POST.get(f"elec_old_{cid}") or 0)
        water_old = int(request.POST.get(f"water_old_{cid}") or 0)
        elec_new = int(elec_new_raw) if elec_new_raw != "" else elec_old
        water_new = int(water_new_raw) if water_new_raw != "" else water_old
        room_service = int(request.POST.get(f"service_fee_{cid}") or service_fee)

        if elec_new < elec_old or water_new < water_old:
            error_rooms.append(contract.room.code)
            continue

        existing = Invoice.objects.filter(contract=contract, billing_month=billing_month).first()
        if existing:
            existing.elec_old = elec_old
            existing.elec_new = elec_new
            existing.elec_unit_price = elec_unit_price
            existing.water_old = water_old
            existing.water_new = water_new
            existing.water_unit_price = water_unit_price
            existing.service_fee = room_service
            existing.save()
            updated_count += 1
        else:
            Invoice.objects.create(
                contract=contract,
                billing_month=billing_month,
                room_price=contract.monthly_rent,
                elec_old=elec_old,
                elec_new=elec_new,
                elec_unit_price=elec_unit_price,
                water_old=water_old,
                water_new=water_new,
                water_unit_price=water_unit_price,
                service_fee=room_service,
                status=Invoice.STATUS_UNPAID,
            )
            created_count += 1

    if created_count or updated_count:
        messages.success(
            request,
            f"Đã lưu chỉ số & lập {created_count} hóa đơn mới, cập nhật {updated_count} hóa đơn cho tháng {billing_month}.",
        )
    elif not error_rooms:
        messages.warning(request, "Bạn chưa nhập chỉ số mới cho phòng nào.")

    if error_rooms:
        messages.error(
            request,
            f"Phòng {', '.join(error_rooms)} có chỉ số mới nhỏ hơn chỉ số cũ nên chưa được lưu.",
        )

    return redirect(f"{reverse('phongtro:invoices')}?month={billing_month}")


@landlord_required
@require_POST
def invoice_mark_sent(request, invoice_id):
    invoice = get_object_or_404(get_landlord_invoices(request.user), pk=invoice_id)
    invoice.is_sent = True
    invoice.sent_at = timezone.now()
    invoice.save(update_fields=["is_sent", "sent_at"])
    messages.success(
        request,
        f"Đã đánh dấu đã gửi hóa đơn {invoice.invoice_code} (Phòng {invoice.contract.room.code}).",
    )
    return redirect(f"{reverse('phongtro:invoices')}?month={invoice.billing_month}")


@landlord_required
@require_POST
def invoice_bulk_send(request):
    billing_month = request.POST.get("billing_month", "").strip() or date.today().strftime("%Y-%m")
    updated = (
        get_landlord_invoices(request.user)
        .filter(billing_month=billing_month, is_sent=False)
        .update(is_sent=True, sent_at=timezone.now())
    )
    if updated:
        messages.success(
            request, f"Đã đánh dấu gửi thành công {updated} hóa đơn của tháng {billing_month}."
        )
    else:
        messages.info(request, "Tất cả hóa đơn đã lập trong tháng này đều đã được gửi.")
    return redirect(f"{reverse('phongtro:invoices')}?month={billing_month}")


@landlord_required
@require_POST
def invoice_pay(request, invoice_id):
    invoice = get_object_or_404(get_landlord_invoices(request.user), pk=invoice_id)
    invoice.status = Invoice.STATUS_PAID
    invoice.paid_at = date.today()
    invoice.save(update_fields=["status", "paid_at"])
    messages.success(
        request,
        f"Đã xác nhận thu tiền hóa đơn {invoice.invoice_code} — Phòng {invoice.contract.room.code}.",
    )
    next_url = request.POST.get("next")
    if next_url == "phongtro:dashboard":
        return redirect("phongtro:dashboard")
    tab = request.POST.get("tab", "rooms")
    return redirect(f"{reverse('phongtro:invoices')}?month={invoice.billing_month}&tab={tab}")


@landlord_required
@require_POST
def invoice_delete(request, invoice_id):
    invoice = get_object_or_404(get_landlord_invoices(request.user), pk=invoice_id)
    room_code = invoice.contract.room.code
    billing_month = invoice.billing_month
    invoice.delete()
    messages.success(
        request,
        f"Đã xóa hóa đơn phòng {room_code} (tháng {billing_month}).",
    )
    return redirect(f"{reverse('phongtro:invoices')}?month={billing_month}&tab=all")


@landlord_required
@require_POST
def invoice_bulk_delete(request):
    invoice_ids = request.POST.getlist("invoice_ids")
    if not invoice_ids:
        messages.warning(request, "Vui lòng chọn ít nhất 1 hóa đơn để xóa.")
        return redirect(f"{reverse('phongtro:invoices')}?tab=all")

    deleted_count, _ = get_landlord_invoices(request.user).filter(pk__in=invoice_ids).delete()
    messages.success(request, f"Đã xóa {deleted_count} hóa đơn đã chọn.")
    return redirect(f"{reverse('phongtro:invoices')}?tab=all")


@landlord_required
def invoice_print(request, invoice_id):
    inv = get_object_or_404(
        get_landlord_invoices(request.user).select_related("contract__room", "contract__tenant"),
        pk=invoice_id,
    )
    return render(request, "phongtro/invoice_print.html", {"inv": inv})


@landlord_required
def invoice_export_csv(request):
    invoices = (
        get_landlord_invoices(request.user)
        .select_related("contract__room", "contract__tenant")
        .order_by("-billing_month", "contract__room__code")
    )
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "MaHD", "Thang", "Phong", "KhachThue", "TienPhong",
        "SoDien(kWh)", "DonGiaDien", "SoNuoc(m3)", "DonGiaNuoc",
        "PhiDichVu", "TongCong", "TrangThai", "NgayThanhToan",
    ])
    for inv in invoices:
        writer.writerow([
            inv.invoice_code,
            inv.billing_month,
            inv.contract.room.code,
            inv.contract.tenant.full_name,
            inv.room_price,
            inv.elec_used,
            inv.elec_unit_price,
            inv.water_used,
            inv.water_unit_price,
            inv.service_fee,
            inv.total_amount,
            inv.status,
            inv.paid_at.isoformat() if inv.paid_at else "",
        ])

    response = HttpResponse(
        output.getvalue().encode("utf-8-sig"),
        content_type="text/csv; charset=utf-8",
    )
    response["Content-Disposition"] = 'attachment; filename="danh_sach_hoa_don.csv"'
    return response