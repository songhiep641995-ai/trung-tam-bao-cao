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
  const TEN = { lop: "1.1 Lớp", giao_vien: "1.2 Giáo viên", hoc_sinh: "1.3 Học sinh" };
  // Bảng đang xem nằm trên đường dẫn (#lop, #giao-vien, #hoc-sinh) để nạp xong tải lại vẫn ở đúng bảng. Mặc định: Lớp.
  const tuDuongDan = () => { const b = location.hash.slice(1).replace("-", "_"); return TEN[b] ? b : "lop"; };
  let bang = tuDuongDan(), trang = 1;

  function bao(chu, loi) { $("loi").hidden = !loi; $("bao").hidden = !!loi; (loi ? $("loi") : $("bao")).textContent = chu; }
  const moBangMa = () => BM.daCo() && BM.dangMo();

  // Khung bảng mã (chìa khóa tên ↔ mã HS, chỉ nằm trên máy này)
  function trangThai() {
    const co = BM.daCo(), mo = co && BM.dangMo();
    $("k-chua-co").hidden = co;
    $("f-mo").hidden = !co || mo;
    $("k-da-mo").hidden = !mo;
    const tt = $("tt-khoa");
    tt.className = "tt " + (mo ? "mo-k" : co ? "khoa" : "chua");
    tt.textContent = mo ? "đang mở" : co ? "🔒 đang khóa" : "chưa có";
    if (mo) $("k-tom-tat").textContent = `(${BM.hs.length} em). Cột Họ tên hiện tên thật.`;
  }
  async function lam(fn) {
    $("loi").hidden = true; $("bao").hidden = true;
    try { await fn(); } catch (e) { bao(e instanceof BM.SaiMatKhau ? "Mật khẩu không đúng." : (e.message || String(e)), true); }
  }

  async function ve() {
    document.querySelectorAll("#mn1 a[data-bang]").forEach(a => a.classList.toggle("dang-mo", a.dataset.bang === bang));
    document.querySelectorAll("#ba-o .dong-bang").forEach(d => d.hidden = d.dataset.bang !== bang);
    $("duong").textContent = "› " + TEN[bang];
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

  // Menu ngang. Mục 1: rê chuột hiện 3 bảng, bấm bảng nào thì hiện bảng đó.
  document.querySelectorAll("#mn1 a[data-bang]").forEach(a => a.onclick = ev => {
    ev.preventDefault(); bang = a.dataset.bang; trang = 1;
    history.replaceState(null, "", "#" + bang.replace("_", "-")); a.blur(); moBang(false); ve();
  });
  $("mn1").querySelector(".mn-nut").onclick = ev => ev.preventDefault();
  // Mục 2: bấm để mở/đóng khung bảng mã; bấm ra ngoài thì đóng.
  function moBang(mo) {
    $("khoa").hidden = !mo; $("mn2").classList.toggle("dang-mo", mo); $("mn1").classList.toggle("dang-mo", !mo);
    $("mn2-nut").setAttribute("aria-expanded", mo);
  }
  $("mn2-nut").onclick = () => moBang($("khoa").hidden);
  document.addEventListener("click", ev => { if (!$("mn2").contains(ev.target) && !$("khoa").hidden) moBang(false); });
  $("f-tao").onsubmit = ev => { ev.preventDefault(); lam(async () => {
    const f = ev.target;
    if (f.mk.value !== f.mk2.value) throw new Error("Hai lần nhập mật khẩu không giống nhau");
    await BM.taoMoi(f.mk.value); f.reset(); trangThai();
    bao("Đã tạo bảng mã. Bước tiếp: nạp Excel học sinh, rồi bấm Tải tệp khóa để cất vào USB.");
  }); };
  $("f-nhap").onsubmit = ev => { ev.preventDefault(); lam(async () => {
    const f = ev.target;
    await BM.mo(f.mk.value, await f.tep.files[0].text()); f.reset(); trangThai(); ve(); bao("Đã mở bảng mã trên máy này.");
  }); };
  $("f-mo").onsubmit = ev => { ev.preventDefault(); lam(async () => {
    await BM.mo(ev.target.mk.value); ev.target.reset(); trangThai(); ve();
  }); };
  $("xoa-may").onclick = () => {
    if (!confirm("Xóa bảng mã khỏi máy này? Chỉ làm trên máy dùng nhờ. Máy chính và tệp khóa trong USB vẫn còn.")) return;
    BM.xoaKhoiMay(); trangThai(); ve(); bao("Đã xóa bảng mã khỏi máy này.");
  };
  $("khoa-lai").onclick = () => { BM.khoa(); trangThai(); ve(); bao("Đã khóa bảng mã."); };
  $("tai-khoa").onclick = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([BM.tepKhoa()], { type: "application/octet-stream" }));
    a.download = "bang-ma-hs.khoa"; document.body.appendChild(a); a.click(); a.remove();
  };
  $("f-doi-mk").onsubmit = ev => { ev.preventDefault(); lam(async () => {
    await BM.doiMatKhau(ev.target.cu.value, ev.target.moi.value);
    ev.target.reset(); bao("Đã đổi mật khẩu. Hãy tải lại tệp khóa.");
  }); };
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
      if (kq.bang_ma) chu += ` Bảng mã: ${kq.bang_ma.moi} em mới, ${kq.bang_ma.giu_ma} em giữ mã cũ (họ tên, ngày sinh, mã định danh ở lại máy này). Nhớ tải lại tệp khóa để sao lưu.`;
      if (kq.bo_qua.length) chu += ` Cột không gửi lên: ${kq.bo_qua.join(", ")}.`;
      if (nam !== NAM) { location.href = "?nam_hoc=" + encodeURIComponent(nam); return; }
      sessionStorage.setItem("dl-bao", chu); location.reload();
    } catch (e) { bao(e.message, true); }
  });
  const daBao = sessionStorage.getItem("dl-bao");
  if (daBao) { sessionStorage.removeItem("dl-bao"); bao(daBao); }
  $("mn1").classList.add("dang-mo");
  BM.docLai().then(() => { trangThai(); ve(); }, () => { trangThai(); ve(); });
})();
