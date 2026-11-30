document.addEventListener("DOMContentLoaded", () => {
  // 1. Tự động điền giá thuê & tiền cọc khi chọn phòng lập hợp đồng
  const roomSelect = document.getElementById("contract-room-select");
  const rentInput = document.getElementById("contract-monthly-rent");
  const depositInput = document.getElementById("contract-deposit");
  if (roomSelect && rentInput) {
    const syncPrice = () => {
      const opt = roomSelect.options[roomSelect.selectedIndex];
      const price = opt ? opt.getAttribute("data-price") : "";
      if (price) {
        rentInput.value = price;
        if (depositInput) depositInput.value = price;
      }
    };
    roomSelect.addEventListener("change", syncPrice);
    syncPrice();
  }

  // 2. Tính tạm tổng hóa đơn điện nước theo thời gian thực
  const invForm = document.getElementById("invoice-form");
  const previewEl = document.getElementById("invoice-preview");
  if (invForm && previewEl) {
    const calcTotal = () => {
      const contractSel = invForm.querySelector('[name="contract_id"]');
      const opt = contractSel.options[contractSel.selectedIndex];
      const roomPrice = Number(opt?.getAttribute("data-rent") || 0);
      const eOld = Number(invForm.querySelector('[name="elec_old"]').value || 0);
      const eNew = Number(invForm.querySelector('[name="elec_new"]').value || 0);
      const ePrice = Number(invForm.querySelector('[name="elec_unit_price"]').value || 0);
      const wOld = Number(invForm.querySelector('[name="water_old"]').value || 0);
      const wNew = Number(invForm.querySelector('[name="water_new"]').value || 0);
      const wPrice = Number(invForm.querySelector('[name="water_unit_price"]').value || 0);
      const service = Number(invForm.querySelector('[name="service_fee"]').value || 0);

      const elecCost = Math.max(0, eNew - eOld) * ePrice;
      const waterCost = Math.max(0, wNew - wOld) * wPrice;
      const total = roomPrice + elecCost + waterCost + service;

      const fmt = (n) => n.toLocaleString("vi-VN") + " đ";
      previewEl.textContent =
        `Tạm tính: Phòng ${fmt(roomPrice)} + Điện ${fmt(elecCost)} + Nước ${fmt(waterCost)} + Dịch vụ ${fmt(service)} = TỔNG: ${fmt(total)}`;
    };
    invForm.addEventListener("input", calcTotal);
    invForm.addEventListener("change", calcTotal);
    calcTotal();
  }

  // 3. Mở / đóng khung đăng phòng mới cho gọn giao diện
  const toggleBtn = document.getElementById("toggle-add-room");
  const addPanel = document.getElementById("add-room-panel");
  if (toggleBtn && addPanel) {
    toggleBtn.addEventListener("click", () => {
      const isOpen = addPanel.classList.toggle("open");
      toggleBtn.textContent = isOpen ? "Đóng form" : "+ Đăng phòng mới";
    });
  }

  // 4. Xem trước nhiều ảnh ngay khi chọn file
  const fileInput = document.getElementById("room-images-input");
  const previewWrap = document.getElementById("room-images-preview");
  if (fileInput && previewWrap) {
    fileInput.addEventListener("change", () => {
      previewWrap.innerHTML = "";
      Array.from(fileInput.files || []).forEach((file) => {
        if (!file.type.startsWith("image/")) return;
        const img = document.createElement("img");
        img.src = URL.createObjectURL(file);
        img.alt = file.name;
        previewWrap.appendChild(img);
      });
    });
  }

  // 5. Đổi ảnh lớn khi bấm vào ảnh nhỏ ở trang chi tiết phòng
  const mainImg = document.getElementById("gallery-main-img");
  const mainLink = document.getElementById("gallery-main-link");
  const thumbs = document.querySelectorAll(".js-gallery-thumb");
  if (mainImg && thumbs.length) {
    thumbs.forEach((thumb) => {
      thumb.addEventListener("click", () => {
        thumbs.forEach((t) => t.classList.remove("active"));
        thumb.classList.add("active");
        mainImg.src = thumb.src;
        if (mainLink) mainLink.href = thumb.src;
      });
    });
  }

  // 6. Menu mobile & nút đóng thông báo
  const menuBtn = document.getElementById("mobile-menu-btn");
  const sidebar = document.getElementById("app-sidebar");
  if (menuBtn && sidebar) {
    menuBtn.addEventListener("click", () => sidebar.classList.toggle("open"));
  }

  document.querySelectorAll(".alert-close").forEach((btn) => {
    btn.addEventListener("click", () => btn.closest(".alert")?.remove());
  });
});