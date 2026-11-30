# Hệ Thống Quản Lý Phòng Trọ (Python Django)

Ứng dụng web quản lý phòng trọ hoàn chỉnh xây dựng bằng **Python Django** và **SQLite**, có sẵn file `manage.py`, giao diện quản lý riêng và trang quản trị **Django Admin**.

## Tính năng chính
- **Tổng quan (Dashboard):** Thống kê tỷ lệ lấp đầy, phòng trống, phòng bảo trì, doanh thu đã thu, công nợ chưa thu và thu tiền nhanh.
- **Quản lý Phòng trọ:** Thêm, xóa, lọc theo trạng thái (`Trống`, `Đang thuê`, `Bảo trì`).
- **Quản lý Khách thuê:** Lưu họ tên, CCCD/CMND, SĐT, quê quán, ngày sinh; tìm kiếm nhanh và tự động hiển thị phòng đang ở.
- **Quản lý Hợp đồng:** Lập hợp đồng thuê + tiền cọc, tự động chuyển trạng thái phòng sang `Đang thuê`; thanh lý hợp đồng sẽ trả phòng về `Trống`.
- **Hóa đơn & Điện nước:** Tính tự động tiền điện, nước, dịch vụ; xác nhận thanh toán; in phiếu thu; xuất CSV.
- **Django Admin (`/admin/`):** Quản trị toàn bộ bảng dữ liệu trực quan.

## Hướng dẫn cài đặt và chạy (Windows / macOS / Linux)
Mở Terminal / CMD tại thư mục chứa file `manage.py` (`quan_ly_phong_tro_django`) và chạy lần lượt:

```bash
pip install -r requirements.txt
python manage.py makemigrations
python manage.py migrate
python manage.py seed_data
python manage.py runserver
```

Sau đó mở trình duyệt truy cập:
- **Ứng dụng chính:** `http://127.0.0.1:8000/`
- **Trang Django Admin:** `http://127.0.0.1:8000/admin/` (tài khoản mẫu tạo bởi `seed_data`: `admin` / `admin123`)
