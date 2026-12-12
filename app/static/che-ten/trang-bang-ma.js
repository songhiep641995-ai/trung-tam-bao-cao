/* Trang "Mã hóa danh sách HS": tạo / mở / nạp / tra bảng mã ngay trên máy này. Không gửi gì lên máy chủ. */
(function () {
  "use strict";
  const CT = window.CheTen, BM = CT.BangMa;
  const $ = id => document.getElementById(id);
  const MOI_TRANG = 30;
  let ds = [], trangSo = 1;

  function bao(chu, loi) {
    $("loi").hidden = !loi; $("bao").hidden = !!loi;
    (loi ? $("loi") : $("bao")).textContent = chu;
  }
  const xoaBao = () => { $("loi").hidden = true; $("bao").hidden = true; };

  function veBang() {
    const tb = $("bang").querySelector("tbody");
    tb.textContent = "";
    for (const h of ds.slice((trangSo - 1) * MOI_TRANG, trangSo * MOI_TRANG)) {
      const tr = tb.insertRow();
      [h.ma, h.ten, h.ngay_sinh || "–", h.lop || "–"].forEach((x, i) => { const td = tr.insertCell(); td.textContent = x; if (!i) td.className = "ma"; });
    }
    $("bang").hidden = !ds.length;
    const so = Math.max(1, Math.ceil(ds.length / MOI_TRANG));
    const pt = $("phan-trang");
    pt.textContent = "";
    if (so > 1) for (let i = 1; i <= so; i++) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "nut-nho"; b.textContent = i;
      if (i === trangSo) { b.style.fontWeight = "700"; b.setAttribute("aria-current", "page"); }
      b.onclick = () => { trangSo = i; veBang(); };
      pt.appendChild(b);
    }
  }

  const theoLop = () => [...BM.hs].sort((a, b) => (a.lop || "").localeCompare(b.lop || "", "vi", { numeric: true })
    || a.ten.split(" ").pop().localeCompare(b.ten.split(" ").pop(), "vi") || a.ten.localeCompare(b.ten, "vi"));

  function hien() {
    const coBang = BM.daCo(), mo = coBang && BM.dangMo();
    $("chua-co").hidden = coBang;
    $("f-mo").hidden = !coBang || mo;
    $("da-mo").hidden = !mo;
    $("nut-da-mo").hidden = !mo;
    if (!mo) return;
    const lop = new Set(BM.hs.map(h => h.lop).filter(Boolean));
    const trung = BM.trungTen().length;
    $("tom-tat").textContent = `Bảng mã đang mở trên máy này: ${BM.hs.length} em, ${lop.size} lớp.` +
      (trung ? ` Có ${trung} nhóm trùng họ tên: phân biệt bằng ngày sinh.` : "");
    ds = theoLop(); trangSo = 1;
    $("dem").textContent = BM.hs.length ? "" : "Chưa có học sinh nào. Nạp danh sách ở dưới.";
    veBang();
  }

  async function lam(fn) {
    xoaBao();
    document.body.style.cursor = "progress";
    try { await fn(); } catch (e) { bao(e.message || String(e), true); }
    finally { document.body.style.cursor = ""; }
  }

  $("f-tao").onsubmit = ev => { ev.preventDefault(); lam(async () => {
    const f = ev.target;
    if (f.mk.value !== f.mk2.value) throw new Error("Hai lần nhập mật khẩu không giống nhau");
    await BM.taoMoi(f.mk.value); f.reset(); hien(); bao("Đã tạo bảng mã. Bước tiếp: nạp danh sách học sinh, rồi tải tệp khóa cất vào USB.");
  }); };
  $("f-nhap").onsubmit = ev => { ev.preventDefault(); lam(async () => {
    const f = ev.target;
    await BM.mo(f.mk.value, await f.tep.files[0].text()); f.reset(); hien(); bao("Đã mở bảng mã trên máy này.");
  }); };
  $("f-mo").onsubmit = ev => { ev.preventDefault(); lam(async () => {
    await BM.mo(ev.target.mk.value); ev.target.reset(); hien();
  }); };
  $("xoa-may").onclick = () => {
    if (!window.confirm("Xóa bảng mã khỏi máy này? Chỉ làm trên máy dùng nhờ. Máy cô Linh và tệp khóa trong USB vẫn còn.")) return;
    BM.xoaKhoiMay(); hien(); bao("Đã xóa bảng mã khỏi máy này.");
  };
  $("khoa-lai").onclick = () => { BM.khoa(); hien(); bao("Đã khóa bảng mã."); };
  $("tai-khoa").onclick = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([BM.tepKhoa()], { type: "application/octet-stream" }));
    a.download = "bang-ma-hs.khoa"; document.body.appendChild(a); a.click(); a.remove();
  };
  $("f-nap").onsubmit = ev => { ev.preventDefault(); lam(async () => {
    const d = CT.docDanhSach(await CT.docBangTinh(ev.target.tep.files[0]));
    const kq = await BM.napDanhSach(d.dong);
    ev.target.reset(); hien();
    bao(`Đã nạp: ${kq.moi} em mới được cấp mã, ${kq.giu_ma} em giữ mã cũ. Bảng có ${kq.tong} em.` +
      (d.bo_qua_dong ? ` Bỏ qua ${d.bo_qua_dong} dòng không phải tên (dòng tổng, ghi chú…).` : "") +
      " Nhớ tải lại tệp khóa để sao lưu.");
  }); };
  $("f-tra").onsubmit = ev => {
    ev.preventDefault();
    ds = BM.tra(ev.target.q.value); trangSo = 1;
    $("dem").textContent = `Tìm thấy ${ds.length} em.`;
    veBang();
  };
  $("tat-ca").onclick = () => { $("f-tra").reset(); hien(); };
  $("f-doi-mk").onsubmit = ev => { ev.preventDefault(); lam(async () => {
    try { await BM.doiMatKhau(ev.target.cu.value, ev.target.moi.value); }
    catch (e) { if (e instanceof BM.SaiMatKhau) throw new Error("Mật khẩu hiện tại không đúng"); throw e; }
    ev.target.reset(); bao("Đã đổi mật khẩu. Hãy tải lại tệp khóa.");
  }); };

  BM.docLai().then(hien, () => hien());
})();
