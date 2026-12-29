// Dùng ở mọi trang: nút "Thêm…"/"Lọc" (details.m) và hộp thoại (dialog).
(function () {
  "use strict";
  // Bấm ra ngoài hoặc Esc thì đóng các bảng đang thả xuống
  const dong = tru => document.querySelectorAll("details.m[open]").forEach(d => { if (d !== tru && !d.contains(tru)) d.open = false; });
  document.addEventListener("click", ev => dong(ev.target));
  document.addEventListener("keydown", ev => {
    if (ev.key !== "Escape") return;
    const d = ev.target.closest && ev.target.closest("details.m[open]");
    dong(null); if (d) d.querySelector("summary").focus();
  });
  // data-mo-hop="id": mở hộp thoại; data-dong-hop: đóng hộp thoại chứa nút
  document.addEventListener("click", ev => {
    const mo = ev.target.closest("[data-mo-hop]"), d = ev.target.closest("[data-dong-hop]");
    if (mo) { const h = document.getElementById(mo.dataset.moHop); if (h) { ev.preventDefault(); h.showModal(); } }
    if (d) d.closest("dialog").close();
  });
  // Hộp thoại máy chủ vẽ sẵn ở trạng thái mở (vừa nộp xong, form báo lỗi): chuyển thành hộp thoại thật
  document.addEventListener("DOMContentLoaded", () => document.querySelectorAll("dialog[open]").forEach(h => { h.removeAttribute("open"); h.showModal(); }));
})();
