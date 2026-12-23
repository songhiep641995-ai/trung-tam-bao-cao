/* Trang Soát trước khi nộp: chọn tệp, che tên học sinh trên máy này, gửi từng mảnh 4 MB rồi bắt đầu soát.
 * Tệp chỉ rời máy khi bấm "Bắt đầu soát". Tệp máy không tự che được (ảnh, bản quét, tên lạ) phải được người dùng xem trước.
 */
(function () {
  "use strict";
  const CT = window.CheTen, BM = CT.BangMa, $ = id => document.getElementById(id);
  const khung = $("soat"), nut = $("nut-soat"), tienDo = $("tien-do"), GOC = "/soat-truoc-khi-nop";
  const MANH = 4 * 1024 * 1024, CANH_ANH = 2000;
  const NHAN = [".docx", ".xlsx", ".pptx", ".pdf", ".doc", ".xls", ".ppt", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".txt", ".csv", ".md"];
  const ANH = [".jpg", ".jpeg", ".png", ".tif", ".tiff"];
  const duoi = t => (/\.[^.]+$/.exec(t) || [""])[0].toLowerCase();
  const canBo = JSON.parse($("can-bo").textContent || "[]");
  let bo = khung.dataset.bo, coBang = false, dangChay = false, dangDoc = 0;
  let hang = [];          // {vai, ten, duong, thay, tep (đã che), soTen, lyDo: [], anh, kho: {id, ten}}
  let boQuaTep = [];      // tên tệp không nhận
  let bang = Promise.resolve();

  const loi = t => { $("loi").textContent = t; $("loi").hidden = !t; if (t) $("loi").scrollIntoView({ block: "center", behavior: "smooth" }); };
  const the = (ten, chu, lop) => { const e = document.createElement(ten); if (chu != null) e.textContent = chu; if (lop) e.className = lop; return e; };

  /* Chữ viết hoa đầu văn bản, bỏ dấu thì giống họ người (TRƯỜNG ~ Trương, TỜ TRÌNH ~ Từ). Báo nhầm ở mọi tệp thì người dùng sẽ bấm "Đã xem" cho qua. */
  const KHONG_PHAI_HO = new Set("trường tờ tự tư tử độ đô đồ đổ đỏ hộ họ hỗ lễ phần phân phản".split(" "));
  function nghiThat(tim, cum) {
    const tu = cum.normalize("NFC").split(" ");
    return !KHONG_PHAI_HO.has(tu[0].toLowerCase()) || tim.nghiTen(tu.slice(1).join(" ")).some(c => nghiThat(tim, c));
  }

  async function trangThaiBang() {
    coBang = BM.daCo() && await BM.docLai().catch(() => false);
    const o = $("bang-ma");
    o.textContent = "";
    if (coBang) o.append(the("span", `Tên học sinh (${BM.hs.length} em trong bảng mã) được che ngay trên máy này, trước khi tệp lên web.`, "mo"));
    else if (BM.daCo()) {
      o.append(the("b", "Bảng mã tên học sinh đang khóa.", "cam"), the("p", "Mở khóa để máy tự che tên trước khi gửi.", "mo"));
      const mk = the("input"), b = the("button", "Mở khóa", "nut-nho2");
      mk.type = "password"; mk.setAttribute("aria-label", "Mật khẩu bảng mã"); b.type = "button"; b.style.marginTop = "6px";
      b.onclick = async () => { try { await BM.mo(mk.value); if (hang.some(h => h.tep)) { hang = []; loi("Đã mở khóa. Chọn lại tệp để máy che tên học sinh."); } bang = trangThaiBang(); await bang; ve(); } catch (e) { loi(e.message); } };
      o.append(mk, b);
    } else {
      o.append(the("span", "Máy này chưa có bảng mã học sinh nên không tự che tên được. Tệp nào giống có tên người, web sẽ hỏi trước khi gửi. ", "mo"));
      const a = the("a", "Mở bảng mã"); a.href = "/du-lieu-truong"; o.append(a);
    }
  }

  /** Thu nhỏ ảnh JPG lớn: gửi nhanh hơn, đỡ chỗ. Cùng một ảnh luôn cho ra cùng kết quả nên vẫn dò được ảnh trùng. */
  async function thuNho(f) {
    if (![".jpg", ".jpeg"].includes(duoi(f.name)) || f.size < 600 * 1024) return f;
    try {
      const a = await createImageBitmap(f), k = Math.min(1, CANH_ANH / Math.max(a.width, a.height));
      const cv = document.createElement("canvas");
      cv.width = Math.round(a.width * k); cv.height = Math.round(a.height * k);
      cv.getContext("2d").drawImage(a, 0, 0, cv.width, cv.height);
      a.close();
      const b = await new Promise(ok => cv.toBlob(ok, "image/jpeg", 0.85));
      return b && b.size < f.size ? new File([b], f.name, { type: "image/jpeg" }) : f;
    } catch (e) { return f; }
  }

  async function them(vai, ds, thay) {
    await bang;
    dangDoc++; nut.disabled = true;
    const tim = coBang ? new CT.BoTimTen(BM.hs, BM.boQua.concat(canBo)) : new CT.BoTimTen([], canBo);
    let i = 0;
    for (const f of ds) {
      const duong = f.webkitRelativePath || "", d = duoi(f.name);
      tienDo.textContent = `Đang kiểm tra tệp ${++i}/${ds.length}…`;
      if (/^(\.|~\$|Thumbs\.db|desktop\.ini)/i.test(f.name)) continue;      // tệp ẩn, tệp Word đang mở
      if (!NHAN.includes(d) || !f.size) { boQuaTep.push(f.name); continue; }
      if (f.size > 50 * 1024 * 1024 && !ANH.includes(d)) { boQuaTep.push(f.name + " (quá 50 MB)"); continue; }
      const h = { vai, ten: f.name, duong, thay: thay || 0, tep: f, soTen: 0, lyDo: [], anh: ANH.includes(d) };
      if (h.anh) h.tep = await thuNho(f);
      else {
        const kq = await CT.cheTep(tim, f), bc = kq.bc;
        if (kq.trang_thai === "loi") { boQuaTep.push(`${f.name} (${kq.loi})`); continue; }
        if (coBang) { h.tep = new File([kq.blob], kq.ten_ra, { type: kq.blob.type || f.type }); h.ten = kq.ten_ra; h.soTen = bc.so_ten; }
        if (kq.trang_thai === "khong_che") h.lyDo.push(bc.ghi_chu[0] || "máy không dò được tên");
        const nghi = bc.nghi.filter(c => nghiThat(tim, c));
        if (nghi.length) h.lyDo.push("giống tên người: " + nghi.slice(0, 4).join(", ") + (nghi.length > 4 ? "…" : ""));
        if (bc.ghi_chu.some(g => /trang scan/.test(g))) h.lyDo.push("bản quét, máy không dò được tên");
      }
      const cu = hang.findIndex(x => x.tep && (thay ? x.thay === thay : x.vai === vai && !x.thay && x.ten === h.ten && x.duong === duong));
      if (cu >= 0) hang[cu] = h; else hang.push(h);
    }
    tienDo.textContent = "";
    dangDoc--; nut.disabled = dangDoc > 0 || dangChay;
    if (!bo && !$("ten-bo").value.trim()) {     // gợi ý tên bộ từ thư mục hoặc tệp đầu tiên
      const d = hang.find(h => h.duong), t = hang[0];
      if (d || t) $("ten-bo").value = (d ? d.duong.split("/")[0] : t.ten.replace(/\.[^.]+$/, "")).slice(0, 80);
    }
    ve();
  }

  function dong(h, phu) {
    const o = the("div", null, "soat-tep"), b = the("b", h.kho ? h.kho.ten : h.ten);
    b.append(the("span", phu, "dong-nho"));
    const x = the("button", "Bỏ", "nut-nho2 vien");
    x.type = "button"; x.onclick = () => { hang = hang.filter(k => k !== h); ve(); };
    o.append(b, x);
    return o;
  }

  function ve() {
    for (const vai of ["nop", "mc"]) {
      const o = $("moi-" + vai), cac = hang.filter(h => h.vai === vai && !(h.duong && !h.thay));
      o.textContent = "";
      for (const h of cac) o.append(dong(h, h.kho ? "Từ Kho hồ sơ" : (h.thay ? "Bản mới, thay tệp đã gạch ở trên" : "Sẽ tải lên") + (h.soTen ? `, đã che ${h.soTen} chỗ tên học sinh` : "")));
      const thuMuc = {};
      for (const h of hang) if (h.vai === vai && h.duong && !h.thay) (thuMuc[h.duong.split("/")[0]] = thuMuc[h.duong.split("/")[0]] || []).push(h);
      for (const [ten, ds] of Object.entries(thuMuc)) {
        const anh = ds.filter(h => h.anh).length, che = ds.reduce((n, h) => n + h.soTen, 0);
        const d = the("div", null, "soat-tep"), b = the("b", ten), x = the("button", "Bỏ", "nut-nho2 vien");
        b.append(the("span", `${ds.length} tệp: ${ds.length - anh} văn bản, ${anh} ảnh` + (che ? `, đã che ${che} chỗ tên học sinh` : ""), "dong-nho"));
        x.type = "button"; x.onclick = () => { hang = hang.filter(h => !ds.includes(h)); ve(); };
        d.append(b, x); o.append(d);
      }
    }
    document.querySelectorAll("[data-thay]").forEach(b => b.closest(".soat-tep").classList.toggle("bi-thay", hang.some(h => h.thay === +b.dataset.thay)));
    const xem = $("can-xem-ds"), can = hang.filter(h => h.lyDo.length), anh = hang.filter(h => h.anh).length;
    xem.textContent = "";
    const ul = the("ul");
    const moiDong = (h, u) => u.append(the("li", `${h.ten}: ${h.lyDo.join("; ")}`));
    can.slice(0, 8).forEach(h => moiDong(h, ul));
    if (anh) ul.append(the("li", `${anh} ảnh: máy không dò được tên trong ảnh`));
    xem.append(ul);
    if (can.length > 8) { const dt = the("details"), u2 = the("ul"); dt.append(the("summary", `Xem ${can.length - 8} tệp nữa`)); can.slice(8).forEach(h => moiDong(h, u2)); dt.append(u2); xem.append(dt); }
    if (!can.length && !anh) $("da-xem").checked = false;
    $("can-xem").hidden = !can.length && !anh;
    if (boQuaTep.length) tienDo.textContent = `Bỏ qua ${boQuaTep.length} tệp web không đọc được: ${boQuaTep.slice(0, 4).join(", ")}${boQuaTep.length > 4 ? "…" : ""}`;
    const soVb = hang.filter(h => !h.anh).length;
    $("uoc").textContent = soVb && $("dung-ai").checked ? `${soVb} văn bản mới, ước tính khoảng ${(soVb * +khung.dataset.dong).toLocaleString("vi-VN")} đ. Số tiền thật hiện ở trang kết quả.` : "";
  }

  async function gui(url, fd) {
    for (let lan = 0; ; lan++) {
      let r;
      try { r = await fetch(url, { method: "POST", body: fd, headers: { "X-JS": "1" } }); }
      catch (e) { if (lan === 2) throw new Error("mất mạng, thử lại sau"); await new Promise(x => setTimeout(x, 2000)); continue; }
      const j = await r.json().catch(() => ({}));
      if (r.ok) return j;
      if (r.status < 500 || lan === 2) throw new Error(j.loi || `máy chủ báo lỗi ${r.status}`);
      await new Promise(x => setTimeout(x, 2000));
    }
  }
  const mau = o => { const fd = new FormData(); for (const [k, v] of Object.entries(o)) fd.append(k, v); return fd; };

  async function guiTep(h) {
    const f = h.tep, ma = crypto.randomUUID ? crypto.randomUUID() : (Date.now() + "-" + Math.random().toString(36).slice(2)), tong = Math.max(1, Math.ceil(f.size / MANH));
    for (let i = 0; i < tong; i++)
      await gui(`${GOC}/${bo}/manh`, mau({ manh: f.slice(i * MANH, (i + 1) * MANH), ma, stt: i, tong, ten: h.ten, vai: h.vai, duong: h.duong, so_ten: h.soTen, thay: h.thay }));
  }

  nut.addEventListener("click", async () => {
    if (dangChay || dangDoc) return;
    loi("");
    if (!hang.some(h => h.vai === "nop") && !+khung.dataset.coNop) return loi("Chọn ít nhất một văn bản sẽ nộp.");
    if (!bo && !$("ten-bo").value.trim()) return loi("Đặt tên cho bộ hồ sơ.");
    if (!$("can-xem").hidden && !$("da-xem").checked) return loi("Có tệp cần xem trước khi gửi. Xem khung màu vàng rồi đánh dấu “Đã xem”, hoặc bỏ tệp có tên học sinh.");
    dangChay = true; nut.disabled = true;
    try {
      if (!bo) {
        bo = String((await gui(`${GOC}/moi`, mau({ ten: $("ten-bo").value.trim(), nam_hoc: $("nam-hoc").value }))).id);
        history.replaceState(null, "", `${GOC}/${bo}`);
      }
      const tong = hang.length;
      while (hang.length) {                       // gửi xong tệp nào bỏ khỏi hàng tệp đó: mất mạng thì bấm lại chỉ gửi phần còn thiếu
        const h = hang[0];
        tienDo.textContent = `Đang tải lên ${tong - hang.length + 1}/${tong}: ${h.kho ? h.kho.ten : h.ten}`;
        try {
          if (h.kho) await gui(`${GOC}/${bo}/viec`, mau({ viec: "tu_kho", ho_so_id: h.kho.id, vai: h.vai }));
          else await guiTep(h);
        } catch (e) { throw new Error(`${h.kho ? h.kho.ten : h.ten}: ${e.message}`); }
        if (h.vai === "nop") khung.dataset.coNop = 1;
        hang.shift();
      }
      await gui(`${GOC}/${bo}/viec`, mau({ viec: "soat", dung_ai: $("dung-ai").checked ? "1" : "" }));
      location.href = `${GOC}/${bo}`;
    } catch (e) { loi("Chưa gửi được. " + e.message + ". Bấm lại để gửi tiếp phần còn thiếu, hoặc bỏ tệp đó."); dangChay = false; nut.disabled = false; ve(); }
  });

  for (const [id, vai] of [["o-nop", "nop"], ["o-mc", "mc"], ["o-thu-muc", "mc"]]) {
    const o = $(id);
    o.addEventListener("change", () => { const ds = [...o.files]; o.value = ""; boQuaTep = []; if (ds.length) them(vai, ds); });
  }
  for (const vai of ["nop", "mc"]) {
    const s = $("kho-" + vai);
    if (s) s.addEventListener("change", () => {
      if (s.value && !hang.some(h => h.kho && h.kho.id === s.value && h.vai === vai)) hang.push({ vai, kho: { id: s.value, ten: s.selectedOptions[0].textContent }, lyDo: [], soTen: 0, duong: "", thay: 0 });
      s.value = ""; ve();
    });
  }
  let dangThay = null;
  document.querySelectorAll("[data-thay]").forEach(b => b.addEventListener("click", () => { dangThay = b; $("o-thay").click(); }));
  $("o-thay").addEventListener("change", async () => {
    const ds = [...$("o-thay").files]; $("o-thay").value = "";
    if (!ds.length || !dangThay) return;
    boQuaTep = [];
    await them(dangThay.closest("#ds-nop") ? "nop" : "mc", ds, +dangThay.dataset.thay);
  });
  $("dung-ai").addEventListener("change", ve);
  bang = trangThaiBang();
})();
