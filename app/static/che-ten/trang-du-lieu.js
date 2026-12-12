/* Trang "Dữ liệu trường": nạp 3 bảng Excel (tách cột ngay trên máy này) và xem bảng đã lưu trên máy chủ. */
(function () {
  "use strict";
  const CT = window.CheTen, BM = CT.BangMa, DL = CT.DuLieuTruong;
  const $ = id => document.getElementById(id);
  const NAM = $("ba-o").dataset.nam;
  const COT = {
    hoc_sinh: [["ma", "Mã · Họ tên"], ["lop", "Lớp"], ["gioi_tinh", "Giới tính"], ["dan_toc", "Dân tộc"], ["nam_sinh", "Năm sinh"], ["ma_dia_phuong", "Mã địa phương"]],
    giao_vien: [["ho_ten", "Họ tên"], ["gioi_tinh", "Giới tính"], ["chuc_vu", "Chức vụ"], ["trinh_do", "Trình độ"], ["mon_day", "Môn dạy"]],
    lop: [["ten_lop", "Lớp"], ["gvcn", "GVCN"], ["ban_tru", "Bán trú"], ["so_buoi", "Số buổi/tuần"], ["diem_truong", "Điểm trường"]],
  };
  let bang = "hoc_sinh", trang = 1;

  function bao(chu, loi) { $("loi").hidden = !loi; $("bao").hidden = !!loi; (loi ? $("loi") : $("bao")).textContent = chu; }
  const moBangMa = () => BM.daCo() && BM.dangMo();

  function trangThai() {
    const tt = $("tt-bang-ma");
    if (moBangMa()) { tt.textContent = "Máy này có bảng mã: cột Họ tên hiện tên thật. Máy chủ chỉ giữ mã HS, không có tên, ngày sinh, mã định danh học sinh."; tt.className = "bao-xanh"; }
    else if (BM.daCo()) { tt.textContent = "Bảng mã trên máy này đang khóa: chỉ thấy mã HS."; tt.className = "bao-vang"; }
    else { tt.textContent = "Máy này chưa có bảng mã: chỉ thấy mã HS, và không nạp được danh sách học sinh (vào trang Mã hóa danh sách HS)."; tt.className = "bao-vang"; }
    $("f-mo").hidden = !(BM.daCo() && !BM.dangMo());
  }

  async function ve() {
    document.querySelectorAll("#tab button").forEach(b => b.classList.toggle("mo-tab", b.dataset.bang === bang));
    const r = await fetch(`/du-lieu-truong/bang?bang=${bang}&nam_hoc=${encodeURIComponent(NAM)}&trang_so=${trang}`);
    const j = await r.json();
    const th = $("bang").tHead, tb = $("bang").tBodies[0];
    th.textContent = ""; tb.textContent = "";
    const h = th.insertRow(); COT[bang].forEach(([, t]) => { const c = document.createElement("th"); c.textContent = t; h.appendChild(c); });
    for (const d of j.hang || []) {
      const tr = tb.insertRow();
      COT[bang].forEach(([k]) => {
        const td = tr.insertCell();
        if (k === "ma") {
          const b = document.createElement("b"); b.className = "ma"; b.textContent = d.ma; td.appendChild(b);
          const hs = moBangMa() ? BM.tra(d.ma)[0] : null;
          if (hs) td.append(" · " + hs.ten);
        } else td.textContent = d[k] || "–";
      });
    }
    $("dem").textContent = j.tong ? `${j.tong} dòng` : "Chưa nạp bảng này cho năm học " + NAM + ".";
    const so = Math.max(1, Math.ceil((j.tong || 0) / 30)), pt = $("phan-trang");
    pt.textContent = "";
    if (so > 1) for (let i = 1; i <= so; i++) {
      const b = document.createElement("button"); b.type = "button"; b.className = "nut-nho"; b.textContent = i;
      if (i === trang) b.style.fontWeight = "700";
      b.onclick = () => { trang = i; ve(); }; pt.appendChild(b);
    }
  }

  document.querySelectorAll("#tab button").forEach(b => b.onclick = () => { bang = b.dataset.bang; trang = 1; ve(); });
  $("f-mo").onsubmit = async ev => {
    ev.preventDefault();
    try { await BM.mo(ev.target.mk.value); ev.target.reset(); trangThai(); ve(); }
    catch (e) { bao(e instanceof BM.SaiMatKhau ? "Mật khẩu không đúng." : e.message, true); }
  };
  document.querySelectorAll("#ba-o input[type=file]").forEach(inp => inp.onchange = async () => {
    const tep = inp.files[0], b = inp.dataset.bang; inp.value = "";
    if (!tep) return;
    try {
      bao("Đang đọc " + tep.name + " trên máy này…");
      const kq = await DL.chuanBi(b, tep, BM);
      let nam = NAM;
      if (kq.nam_hoc && kq.nam_hoc !== NAM && confirm(`Tệp ghi năm học ${kq.nam_hoc}, trang đang mở năm ${NAM}. Nạp vào năm ${kq.nam_hoc}?`)) nam = kq.nam_hoc;
      const so = await DL.gui(b, nam, kq.dong);
      let chu = `Đã nạp ${so} dòng vào năm học ${nam}.`;
      if (kq.bang_ma) chu += ` Bảng mã: ${kq.bang_ma.moi} em mới, ${kq.bang_ma.giu_ma} em giữ mã cũ (họ tên, ngày sinh, mã định danh ở lại máy này).`;
      if (kq.bo_qua.length) chu += ` Cột không gửi lên: ${kq.bo_qua.join(", ")}.`;
      if (nam !== NAM) { location.href = "?nam_hoc=" + encodeURIComponent(nam); return; }
      sessionStorage.setItem("dl-bao", chu); location.reload();
    } catch (e) { bao(e.message, true); }
  });
  const daBao = sessionStorage.getItem("dl-bao");
  if (daBao) { sessionStorage.removeItem("dl-bao"); bao(daBao); }
  BM.docLai().then(() => { trangThai(); ve(); }, () => { trangThai(); ve(); });
})();
