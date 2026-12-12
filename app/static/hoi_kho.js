// GĐ5: sau khi trang hiện kết quả của chương trình, hỏi AI (mặc định Gemma) xác nhận ở phía sau.
(function () {
  const hop = document.getElementById('gemma');
  if (!hop) return;
  const TEN = hop.dataset.ten || 'Bé Mây - Trợ Lý';
  const tao = (the, lop, chu) => { const e = document.createElement(the); if (lop) e.className = lop; if (chu) e.textContent = chu; return e; };
  const lienKet = (hs) => { const a = tao('a', '', hs.ten); a.href = '/ho-so/' + hs.id; return a; };
  function hien(kq) {
    hop.className = 'gemma';
    hop.replaceChildren();
    if (kq.trang_thai === 'khong_can') { hop.remove(); return; }
    if (kq.trang_thai === 'tat' || kq.trang_thai === 'loi') {
      hop.classList.add('nhat');
      hop.append(tao('span', 'mo', (kq.trang_thai === 'tat' ? 'Chưa bật AI' : TEN + ' đang bận') + ', kết quả dưới đây do chương trình tự tìm. '));
      if (kq.trang_thai === 'loi') { const b = tao('button', 'nut-vien nho', 'Hỏi lại'); b.type = 'button'; b.onclick = hoi; hop.append(b); }
      return;
    }
    hop.classList.add(kq.ket_luan);
    const tren = document.querySelector('.ket-luan');
    if (tren && !tren.classList.contains(kq.ket_luan)) {   // AI khác chương trình: kết luận trên cùng theo AI
      tren.className = 'ket-luan ' + kq.ket_luan;
      const nhanTren = tren.querySelector('.nhan'), chuTren = nhanTren && nhanTren.nextElementSibling;
      if (nhanTren) { nhanTren.className = 'nhan ' + {co: 'da_duyet', gan_giong: 'dang_chay', khong: 'loi'}[kq.ket_luan];
        nhanTren.textContent = {co: 'Có trong kho', gan_giong: 'Chưa chắc', khong: 'Không có trong kho'}[kq.ket_luan]; }
      if (chuTren) chuTren.textContent = 'Theo ' + TEN + ' (chương trình tìm ban đầu cho kết quả khác)';
    }
    const dau = tao('p', 'gemma-dau');
    const nhan = tao('span', 'nhan ' + {co: 'da_duyet', gan_giong: 'dang_chay', khong: 'loi'}[kq.ket_luan],
      {co: TEN + ': đúng hồ sơ cần tìm', gan_giong: TEN + ': chỉ gần giống', khong: TEN + ': không có hồ sơ đúng'}[kq.ket_luan]);
    dau.append(nhan);
    if (kq.ket_luan === 'co') {
      dau.append(' ', kq.khac_chuong_trinh ? 'Hồ sơ đúng nhất là ' : (kq.dung.length > 1 ? 'Các hồ sơ đúng: ' : ''));
      if (kq.khac_chuong_trinh || kq.dung.length > 1) kq.dung.forEach((hs, i) => { if (i) dau.append(', '); dau.append(lienKet(hs)); });
    }
    hop.append(dau);
    if (kq.nhan_xet) hop.append(tao('p', 'gemma-nx', kq.nhan_xet));
    const giay = kq.ms < 1000 ? 'chưa tới 1' : (kq.ms / 1000).toFixed(1).replace('.', ',');
    hop.append(tao('p', 'mo nho', kq.tu_bo_nho ? 'Câu này đã hỏi trước đây, dùng lại nhận định cũ (không gọi AI).'
      : TEN + ' xem tên của ' + document.querySelectorAll('.ket-qua-chinh, .ds-khac li').length + ' hồ sơ, trả lời trong ' + giay + ' giây.'));
  }
  function hoi() {
    hop.className = 'gemma cho';
    hop.replaceChildren(tao('span', 'xoay'), ' ', tao('span', 'mo', 'Đang kiểm tra lại…'));
    fetch('/hoi-kho/ai?q=' + encodeURIComponent(hop.dataset.q) + '&n=' + (hop.dataset.n || 0))
      .then(r => r.ok ? r.json() : {trang_thai: 'loi'}).then(hien).catch(() => hien({trang_thai: 'loi'}));
  }
  hoi();
})();
