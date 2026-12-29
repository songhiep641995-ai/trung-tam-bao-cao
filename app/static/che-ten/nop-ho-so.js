/* Trang Nộp hồ sơ: che tên học sinh trên máy này trước khi gửi, rồi gửi từng mảnh 4 MB.
 * Máy có bảng mã (đã mở khóa): che tên + ngày sinh. Máy chưa có: chỉ dò cụm giống tên người và chặn tệp đó.
 */
(function () {
  "use strict";
  const CT = window.CheTen, BM = CT.BangMa;
  const $ = id => document.getElementById(id);
  const o = $("o-tep"), ds = $("ds-chon"), vung = $("vung-tha"), form = $("form-nop"), nut = $("nut-nop");
  const MANH = 4 * 1024 * 1024;
  let hang = [];          // {goc: File, kq, trang: san_sang|cho|chan|loi, gui: File}
  let coBang = false, dangGui = false;

  async function trangThaiBangMa() {
    coBang = BM.daCo() && await BM.docLai().catch(() => false);
    const tt = $("bang-ma-tt");
    tt.textContent = "";
    if (coBang) { tt.className = "bao-xanh"; tt.textContent = `Máy này có bảng mã (${BM.hs.length} em): tên học sinh được che ngay trên máy trước khi gửi.`; }
    else if (BM.daCo()) {
      tt.className = "bao-vang";
      tt.innerHTML = '<b>Bảng mã trên máy này đang khóa.</b> Nhập mật khẩu để che tên trước khi gửi: ' +
        '<span class="khoa-o" style="margin-top:6px"><input type="password" id="mk-mo" aria-label="Mật khẩu bảng mã" style="max-width:240px;margin:0"> <button type="button" id="nut-mo">Mở khóa</button></span>';
      $("nut-mo").onclick = async () => {
        try { await BM.mo($("mk-mo").value); await trangThaiBangMa(); if (hang.length) xuLy(hang.map(h => h.goc)); }
        catch (e) { alert(e.message); }
      };
    } else {
      tt.className = "bao-vang";
      tt.innerHTML = "<b>Máy này chưa có bảng mã học sinh.</b> Tệp có tên học sinh hãy gửi cô Linh nộp" +
        (document.querySelector('a[href="/du-lieu-truong"]') ? ', hoặc mở bảng mã ở thẻ <a href="/du-lieu-truong">Học sinh, giáo viên, lớp</a>.' : ".");
    }
    tt.hidden = false;
  }

  const NHAN = { san_sang: ["da_duyet", "Sẵn sàng"], da_xem: ["da_duyet", "Đã xem, sẽ gửi"] };

  function nutNho(chu, lop, fn) {
    const b = document.createElement("button");
    b.type = "button"; b.className = "nut-nho " + (lop || ""); b.textContent = chu; b.onclick = fn;
    return b;
  }

  function ve() {
    const tb = document.querySelector("#kiem-tra tbody");
    tb.textContent = "";
    for (const h of hang) {
      const tr = tb.insertRow(), bc = h.kq.bc;
      if (h.trang !== "san_sang" && h.trang !== "da_xem") tr.className = "noi";
      const c1 = tr.insertCell();
      c1.textContent = h.goc.name;
      if (h.gui && h.gui.name !== h.goc.name) { const s = document.createElement("span"); s.className = "ten-ra"; s.textContent = "→ " + h.gui.name; c1.appendChild(s); }
      tr.insertCell().textContent = !coBang ? "–" : (bc.so_ten || bc.so_ngay) ? `${bc.so_ten} tên` + (bc.so_ngay ? `, ${bc.so_ngay} ngày sinh` : "") : (h.kq.trang_thai === "sach" ? "Không có tên HS" : "–");
      const c3 = tr.insertCell();
      if (NHAN[h.trang]) { const s = document.createElement("span"); s.className = "nhan " + NHAN[h.trang][0]; s.textContent = NHAN[h.trang][1]; c3.appendChild(s); continue; }
      const dong = t => { const d = document.createElement("div"); d.textContent = t; c3.appendChild(d); };
      if (h.kq.loi) dong(h.kq.loi);
      if (bc.trung_ten) dong(`${bc.trung_ten} chỗ trùng tên không rõ em nào, đang ghi HS-????.`);
      if (bc.nghi.length) dong((coBang ? "Có thể là tên chưa có trong danh sách: " : "Có vẻ có tên người: ") + bc.nghi.slice(0, 4).join(", ") + (bc.nghi.length > 4 ? "…" : ""));
      for (const g of bc.ghi_chu) dong(g);
      const n = document.createElement("div"); n.className = "nut";
      if (h.trang === "cho") {
        if (coBang && h.kq.trang_thai !== "anh" && h.kq.trang_thai !== "khong_che") n.appendChild(nutNho("Xem bản đã che", "", () => {
          const a = document.createElement("a"); a.href = URL.createObjectURL(h.gui); a.download = h.gui.name; document.body.appendChild(a); a.click(); a.remove();
        }));
        n.appendChild(nutNho(h.kq.trang_thai === "anh" ? "Không có tên HS, gửi" : "Đã xem, gửi", "duyet", () => { h.trang = "da_xem"; ve(); }));
      }
      if (coBang && bc.nghi.length && h.trang === "cho") {
        n.appendChild(nutNho("Không phải HS", "", async () => {     // vd tên giáo viên: lần sau không báo nữa
          for (const t of bc.nghi) if (!BM.boQua.includes(t)) BM.boQua.push(t);
          await BM.luu();
          for (const x of hang) {
            x.kq.bc.nghi = x.kq.bc.nghi.filter(t => !BM.boQua.includes(t));
            const b2 = x.kq.bc;
            if (x.trang === "cho" && !b2.nghi.length && !b2.trung_ten && !b2.ghi_chu.some(g => !g.startsWith("PDF sau khi che"))
                && !["anh", "khong_che"].includes(x.kq.trang_thai)) x.trang = "san_sang";
          }
          ve();
        }));
      }
      if (h.trang === "chan") {
        n.appendChild(nutNho("Đây là tên giáo viên, vẫn gửi", "", () => {
          if (confirm("Chắc chắn tệp không có tên học sinh? Tên HS gửi lên máy chủ sẽ không che được nữa.")) { h.trang = "da_xem"; ve(); }
        }));
      }
      n.appendChild(nutNho("Bỏ", "phu", () => { hang = hang.filter(x => x !== h); ve(); }));
      c3.appendChild(n);
    }
    $("kiem-tra").hidden = !hang.length;
    const gui = hang.filter(h => h.trang === "san_sang" || h.trang === "da_xem").length;
    const cho = hang.length - gui;
    $("kt-mo").textContent = hang.length ? `(${hang.length} tệp${cho ? `, ${cho} tệp chờ xem` : ""})` : "";
    nut.textContent = hang.length ? `Nộp ${gui} tệp sẵn sàng` : "Nộp hồ sơ";
    ds.textContent = hang.length ? "Chọn thêm tệp: bấm hoặc kéo thả vào đây" : "Chưa chọn tệp nào";
    ds.className = "mo";
  }

  async function xuLy(tep) {
    nut.disabled = true;
    const bo = coBang ? BM.boTimTen() : new CT.BoTimTen([], []);
    const moi = [];
    let i = 0;
    for (const f of tep) {
      ds.textContent = `Đang kiểm tra ${++i}/${tep.length}: ${f.name}…`;
      const kq = await CT.cheTep(bo, f);
      let trang, gui = f;
      if (kq.trang_thai === "loi") trang = "loi";
      else if (coBang) {
        gui = new File([kq.blob], kq.ten_ra, { type: kq.blob.type || f.type });
        trang = ["sach", "da_che"].includes(kq.trang_thai) ? "san_sang" : "cho";
      } else {
        trang = kq.bc.nghi.length ? "chan" : ["anh", "khong_che"].includes(kq.trang_thai) ? "cho" : "san_sang";
        kq.bc.ghi_chu = kq.bc.ghi_chu.filter(g => !/ảnh chèn|PDF sau khi che/.test(g));
      }
      moi.push({ goc: f, kq, trang, gui });
    }
    const ten = new Set(moi.map(h => h.goc.name));
    hang = hang.filter(h => !ten.has(h.goc.name)).concat(moi);
    nut.disabled = false;
    ve();
  }

  o.addEventListener("change", () => { const t = [...o.files]; o.value = ""; if (t.length) xuLy(t); });
  ["dragenter", "dragover"].forEach(e => vung.addEventListener(e, ev => { ev.preventDefault(); vung.classList.add("dang-tha"); }));
  ["dragleave", "drop"].forEach(e => vung.addEventListener(e, ev => { ev.preventDefault(); vung.classList.remove("dang-tha"); }));
  vung.addEventListener("drop", ev => { const t = [...ev.dataTransfer.files]; if (t.length) xuLy(t); });

  // Tệp gửi từng mảnh 4 MB: cổng vào VPS cắt mọi lần tải lên dài quá 60 giây.
  async function guiTep(f, phamVi) {
    const ma = (crypto.randomUUID ? crypto.randomUUID() : Date.now() + "-" + Math.random().toString(36).slice(2)).replace(/[^A-Za-z0-9-]/g, "");
    const tong = Math.max(1, Math.ceil(f.size / MANH));
    for (let i = 0; i < tong; i++) {
      const fd = new FormData();
      fd.append("manh", f.slice(i * MANH, (i + 1) * MANH), "manh");
      fd.append("ma", ma); fd.append("stt", i); fd.append("tong", tong); fd.append("ten", f.name); fd.append("pham_vi", phamVi);
      let tl = null;
      for (let lan = 0; lan < 3 && !tl; lan++) {
        try { const r = await fetch("/nop-ho-so/manh", { method: "POST", body: fd }); tl = await r.json(); if (!r.ok) throw new Error(tl.loi || r.status); }
        catch (e) { if (lan === 2) throw e; tl = null; await new Promise(x => setTimeout(x, 2000)); }
      }
      ds.textContent = "Đang tải lên " + f.name + ": " + Math.round((i + 1) * 100 / tong) + "%";
    }
  }

  form.addEventListener("submit", async ev => {
    ev.preventDefault();
    if (dangGui) return;
    const gui = hang.filter(h => h.trang === "san_sang" || h.trang === "da_xem").map(h => h.gui);
    const link = form.querySelector("textarea[name=link]").value.trim();
    if (!gui.length && !link) { ds.textContent = hang.length ? "Chưa có tệp nào sẵn sàng: xem lại các tệp đang chờ." : "Chưa chọn tệp nào"; ds.className = "loi"; return; }
    const lon = gui.filter(f => f.size > 50 * 1024 * 1024);
    if (lon.length) { ds.textContent = "Tệp quá lớn (tối đa 50 MB): " + lon.map(f => f.name + " (" + (f.size / 1048576).toFixed(1).replace(".", ",") + " MB)").join(", ") + ". Hãy nén ảnh trong tệp hoặc chia nhỏ rồi nộp lại."; ds.className = "loi"; return; }
    dangGui = true; nut.disabled = true; nut.textContent = "Đang tải lên…"; ds.className = "mo";
    const phamVi = form.querySelector("input[name=pham_vi]:checked").value;
    for (const f of gui) {
      try { await guiTep(f, phamVi); }
      catch (e) { ds.textContent = "Lỗi khi tải " + f.name + ": " + e.message + ". Hãy kiểm tra mạng rồi nộp lại."; ds.className = "loi"; dangGui = false; nut.disabled = false; ve(); return; }
    }
    form.submit();   // tệp đã gửi xong, form chỉ còn link + báo kết quả
  });

  trangThaiBangMa().then(ve);
})();
