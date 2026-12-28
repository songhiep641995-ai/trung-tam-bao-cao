/* Che tên học sinh trong tệp, ngay trong trình duyệt, trước khi gửi lên máy chủ.
 *
 * Word / Excel / PowerPoint: sửa thẳng chữ bên trong tệp (giữ định dạng), che cả tiêu đề, ghi chú, biểu đồ…
 * PDF có chữ: vẽ lại từng trang thành ảnh, tô đen chỗ tên + ghi mã (chữ gốc không còn trong tệp gửi đi).
 * Ảnh, PDF scan, tệp đời cũ (.doc .xls .ppt): máy không tự che, đánh dấu "cần xem lại".
 * Cần: loi.js, jszip.min.js (Word/Excel/PowerPoint); pdf.js + pdf-lib nạp khi gặp PDF.
 */
(function (goc) {
  "use strict";
  const CT = goc.CheTen;
  const DAU = "da-che-ten-tai-truong";
  const W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main";
  const A = "http://schemas.openxmlformats.org/drawingml/2006/main";
  const S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
  const ANH = [".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp", ".gif", ".heic"];
  const CU = { ".doc": "Word", ".xls": "Excel", ".ppt": "PowerPoint" };
  const CHU = [".txt", ".csv", ".md"];
  const THU_VIEN = (document.currentScript && document.currentScript.src.replace(/che-tep\.js.*$/, "")) || "/static/che-ten/";

  const duoi = ten => { const m = /\.[^.]+$/.exec(ten || ""); return m ? m[0].toLowerCase() : ""; };

  function baoCao() { return { so_ten: 0, so_ngay: 0, trung_ten: 0, nghi: [], ghi_chu: [] }; }
  function ghi(bc, khops) {
    for (const k of khops) {
      if (k.loai === "ngay") bc.so_ngay++;
      else { bc.so_ten++; if (!k.hs) bc.trung_ten++; }
    }
  }
  function themNghi(bc, ds) { for (const x of ds) if (!bc.nghi.includes(x)) bc.nghi.push(x); }

  /** Thay chữ trải trên nhiều nút chữ (mỗi "run" một kiểu chữ) mà giữ định dạng. */
  function thayTrongNut(nut, khops) {
    const chu = nut.map(n => n.textContent || "");
    const bien = [];
    let vt = 0;
    for (const c of chu) { bien.push([vt, vt + c.length]); vt += c.length; }
    for (const k of [...khops].sort((a, b) => b.batDau - a.batDau)) {
      let dau = true;
      bien.forEach(([a, b], i) => {
        if (b <= k.batDau || a >= k.ketThuc) return;
        const x = Math.max(k.batDau, a) - a, y = Math.min(k.ketThuc, b) - a;
        chu[i] = chu[i].slice(0, x) + (dau ? k.thay : "") + chu[i].slice(y);
        dau = false;
      });
    }
    nut.forEach((n, i) => {
      if (n.textContent !== chu[i]) {
        n.textContent = chu[i];
        if (n.nodeType === 1) n.setAttributeNS("http://www.w3.org/XML/1998/namespace", "xml:space", "preserve");
      }
    });
  }

  const docXml = s => new DOMParser().parseFromString(s, "application/xml");
  const vietXml = d => new XMLSerializer().serializeToString(d);
  const tren = (n, ns, ten) => { for (let p = n.parentNode; p && p.nodeType === 1; p = p.parentNode) if (p.namespaceURI === ns && p.localName === ten) return p; return null; };

  // ---------- Word + PowerPoint: theo đoạn văn ----------
  function cheDoanVan(bo, xml, ns, bc, hsTep, chuRa) {
    const nguCanhHang = new Map();
    const hangCua = p => {
      const tr = tren(p, ns, "tr");
      if (!tr) return null;
      if (!nguCanhHang.has(tr)) {
        const o = [...tr.childNodes].filter(x => x.localName === "tc");
        const nc = o.map(x => x.textContent).join(" | ");
        nguCanhHang.set(tr, [nc, bo.hsTrong(nc)]);
      }
      return nguCanhHang.get(tr);
    };
    for (const p of [...xml.getElementsByTagNameNS(ns, "p")]) {
      // Xuống dòng, phím Tab trong đoạn tính là khoảng cách: không có thì "Nguyễn Văn An" + "Lớp 3A" dính liền, không nhận ra tên.
      const nut = [...p.getElementsByTagNameNS(ns, "*")].filter(t => tren(t, ns, "p") === p)
        .map(t => t.localName === "t" ? t : ["br", "cr"].includes(t.localName) ? { textContent: "\n" }
          : t.localName === "tab" && t.parentNode.localName === "r" ? { textContent: "\t" } : null).filter(Boolean);
      const chu = nut.map(n => n.textContent).join("");
      if (!chu.trim()) continue;
      const h = hangCua(p);
      const kq = bo.thayThe(chu, h ? h[0] : null, (h ? h[1] : []).concat(hsTep));
      if (kq.khops.length) { thayTrongNut(nut, kq.khops); ghi(bc, kq.khops); }
      chuRa.push(kq.chuMoi);
    }
  }

  // ---------- Excel ----------
  function docSoChungExcel(xml) {
    if (!xml) return [];
    return [...xml.getElementsByTagNameNS(S, "si")].map(si =>
      [...si.getElementsByTagNameNS(S, "t")].filter(t => !tren(t, S, "rPh")).map(t => t.textContent).join(""));
  }
  function kieuNgay(stylesXml) {
    if (!stylesXml) return new Set();
    const tuyChinh = new Map([...stylesXml.getElementsByTagNameNS(S, "numFmt")].map(n => [+n.getAttribute("numFmtId"), n.getAttribute("formatCode") || ""]));
    const xfs = stylesXml.getElementsByTagNameNS(S, "cellXfs")[0];
    const ra = new Set();
    if (!xfs) return ra;
    [...xfs.getElementsByTagNameNS(S, "xf")].forEach((xf, i) => {
      const id = +xf.getAttribute("numFmtId");
      const ma = (tuyChinh.get(id) || "").replace(/"[^"]*"|\[[^\]]*\]/g, "");
      if ((id >= 14 && id <= 22) || (id >= 45 && id <= 47) || (tuyChinh.has(id) && /[dy]/i.test(ma))) ra.add(i);
    });
    return ra;
  }
  const soThanhNgay = v => new Date(Date.UTC(1899, 11, 30) + Math.round(+v * 86400000));

  function giaTriO(c, soChung, ngay) {
    const t = c.getAttribute("t"), v = c.getElementsByTagNameNS(S, "v")[0];
    if (t === "s") return { loai: "chu", gt: soChung[+(v && v.textContent)] || "" };
    if (t === "inlineStr") return { loai: "chu", gt: [...c.getElementsByTagNameNS(S, "t")].map(x => x.textContent).join("") };
    if (t === "str") return { loai: "chu", gt: v ? v.textContent : "" };
    if (!v || t === "b" || t === "e") return { loai: "khac", gt: v ? v.textContent : "" };
    if (ngay.has(+(c.getAttribute("s") || 0))) return { loai: "ngay", gt: soThanhNgay(v.textContent) };
    return { loai: "so", gt: v.textContent };
  }
  function datChuO(xml, c, chu) {
    for (const x of [...c.childNodes]) if (x.localName === "v" || x.localName === "is") c.removeChild(x);
    c.setAttribute("t", "inlineStr");
    const is = xml.createElementNS(S, "is"), t = xml.createElementNS(S, "t");
    t.setAttributeNS("http://www.w3.org/XML/1998/namespace", "xml:space", "preserve");
    t.textContent = chu;
    is.appendChild(t);
    c.appendChild(is);
  }

  async function cheExcel(bo, zip, bc, chuRa) {
    const ss = zip.file("xl/sharedStrings.xml") ? docXml(await zip.file("xl/sharedStrings.xml").async("string")) : null;
    const soChung = docSoChungExcel(ss);
    const ngay = kieuNgay(zip.file("xl/styles.xml") ? docXml(await zip.file("xl/styles.xml").async("string")) : null);
    const daXong = new Set();
    for (const ten of Object.keys(zip.files).filter(f => /^xl\/worksheets\/sheet\d+\.xml$/.test(f))) {
      const xml = docXml(await zip.file(ten).async("string"));
      let doi = false;
      for (const hang of [...xml.getElementsByTagNameNS(S, "row")]) {
        const o = [...hang.getElementsByTagNameNS(S, "c")].map(c => [c, giaTriO(c, soChung, ngay)]);
        const nc = o.map(([, g]) => (g.loai === "ngay" ? CT.docNgay(g.gt) : String(g.gt))).join(" | ");
        if (!nc.replace(/[ |]/g, "")) continue;
        const hsHang = bo.hsTrong(nc);
        const ngayChe = new Set(hsHang.filter(h => h.ngay_sinh).map(h => h.ngay_sinh));
        for (const [c, g] of o) {
          if (g.loai === "ngay") {
            if (ngayChe.has(CT.docNgay(g.gt))) { datChuO(xml, c, CT.CHE_NGAY); bc.so_ngay++; doi = true; }
            continue;
          }
          if (g.loai !== "chu") continue;
          const kq = bo.thayThe(g.gt, nc, hsHang);
          chuRa.push(kq.chuMoi);
          if (!kq.khops.length) continue;
          ghi(bc, kq.khops);
          doi = true;
          if (c.getAttribute("t") === "str") c.getElementsByTagNameNS(S, "v")[0].textContent = kq.chuMoi;
          else datChuO(xml, c, kq.chuMoi);
        }
      }
      if (doi) zip.file(ten, vietXml(xml));
      daXong.add(ten);
    }
    return daXong;
  }

  // ---------- Bảng tính -> hàng (dùng để nạp danh sách HS) ----------
  async function docBangTinh(tep) {
    const d = duoi(tep.name);
    if (d === ".csv" || d === ".txt") {
      let chu = new TextDecoder("utf-8").decode(await tep.arrayBuffer()).replace(/^﻿/, "");
      const ngan = (chu.match(/;/g) || []).length > (chu.match(/,/g) || []).length ? ";" : ",";
      return chu.split(/\r?\n/).map(l => l.split(ngan).map(x => x.replace(/^"|"$/g, "")));
    }
    if (d !== ".xlsx" && d !== ".xlsm") throw new Error("Chỉ nhận Excel .xlsx hoặc .csv (tệp .xls cũ: mở bằng Excel, Lưu thành .xlsx)");
    const zip = await JSZip.loadAsync(await tep.arrayBuffer());
    const soChung = docSoChungExcel(zip.file("xl/sharedStrings.xml") ? docXml(await zip.file("xl/sharedStrings.xml").async("string")) : null);
    const ngay = kieuNgay(zip.file("xl/styles.xml") ? docXml(await zip.file("xl/styles.xml").async("string")) : null);
    const ra = [];
    const cot = r => { let n = 0; for (const ch of r.replace(/\d+/g, "")) n = n * 26 + ch.charCodeAt(0) - 64; return n - 1; };
    for (const ten of Object.keys(zip.files).filter(f => /^xl\/worksheets\/sheet\d+\.xml$/.test(f)).sort()) {
      const xml = docXml(await zip.file(ten).async("string"));
      for (const hang of xml.getElementsByTagNameNS(S, "row")) {
        const h = [];
        for (const c of hang.getElementsByTagNameNS(S, "c")) h[cot(c.getAttribute("r") || "A")] = giaTriO(c, soChung, ngay).gt;
        ra.push(Array.from(h, x => (x === undefined ? "" : x)));
      }
    }
    return ra;
  }

  // ---------- Văn phòng: Word, Excel, PowerPoint ----------
  async function cheVanPhong(bo, tep, d) {
    const bc = baoCao();
    const zip = await JSZip.loadAsync(await tep.arrayBuffer());
    const phan = Object.keys(zip.files).filter(f => f.endsWith(".xml"));
    // Em có tên ở đâu đó trong tệp -> ngày sinh của em bị che ở mọi chỗ trong tệp.
    let tatCa = "";
    for (const f of phan) tatCa += docXml(await zip.file(f).async("string")).documentElement.textContent + "\n";
    const hsTep = d === ".xlsx" || d === ".xlsm" ? [] : bo.hsTrong(tatCa);
    const chuRa = [];
    let daXong = new Set();
    if (d === ".xlsx" || d === ".xlsm") daXong = await cheExcel(bo, zip, bc, chuRa);
    else {
      const ns = d === ".docx" ? W : A;
      const chinh = d === ".docx" ? /^word\/(document|header\d*|footer\d*|footnotes|endnotes|comments)\.xml$/
                                  : /^ppt\/(slides\/slide|notesSlides\/notesSlide)\d+\.xml$/;
      for (const f of phan.filter(f => chinh.test(f))) {
        const xml = docXml(await zip.file(f).async("string"));
        cheDoanVan(bo, xml, ns, bc, hsTep, chuRa);
        zip.file(f, vietXml(xml));
        daXong.add(f);
      }
    }
    // Lưới an toàn: mọi phần còn lại (thuộc tính tệp, biểu đồ, hộp chữ, chuỗi dùng chung Excel…) che theo từng nút chữ.
    for (const f of phan.filter(f => !daXong.has(f))) {
      const xml = docXml(await zip.file(f).async("string"));
      const di = xml.createTreeWalker(xml, NodeFilter.SHOW_TEXT);
      let doi = false;
      for (let n = di.nextNode(); n; n = di.nextNode()) {
        const kq = bo.thayThe(n.nodeValue, null, hsTep);
        if (kq.khops.length) { n.nodeValue = kq.chuMoi; doi = true; if (!/sharedStrings/.test(f)) ghi(bc, kq.khops); }
      }
      if (f === "docProps/core.xml") {
        let kw = xml.getElementsByTagNameNS("http://schemas.openxmlformats.org/package/2006/metadata/core-properties", "keywords")[0];
        if (!kw) { kw = xml.createElementNS("http://schemas.openxmlformats.org/package/2006/metadata/core-properties", "cp:keywords"); xml.documentElement.appendChild(kw); }
        kw.textContent = DAU; doi = true;
      }
      if (doi) zip.file(f, vietXml(xml));
    }
    const anh = Object.keys(zip.files).filter(f => /\/media\/[^/]+\.(png|jpe?g|gif|bmp|tiff?|emf|wmf)$/i.test(f)).length;
    if (anh) bc.ghi_chu.push(`Tệp có ${anh} ảnh chèn: chữ nằm trong ảnh không che được, hãy xem lại`);
    themNghi(bc, bo.nghiTen(chuRa.join("\n")));
    const loai = { ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsm": "application/vnd.ms-excel.sheet.macroEnabled.12",
      ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation" }[d];
    return { bc, blob: await zip.generateAsync({ type: "blob", mimeType: loai, compression: "DEFLATE" }) };
  }

  // ---------- Chữ thuần (.txt .csv) ----------
  async function cheChu(bo, tep) {
    const bc = baoCao();
    const chu = new TextDecoder("utf-8").decode(await tep.arrayBuffer());
    const hsTep = bo.hsTrong(chu);
    const ra = chu.split("\n").map(l => { const kq = bo.thayThe(l, l, hsTep); ghi(bc, kq.khops); return kq.chuMoi; }).join("\n");
    themNghi(bc, bo.nghiTen(ra));
    return { bc, blob: new Blob([ra], { type: tep.type || "text/plain" }) };
  }

  // ---------- PDF ----------
  let _pdfjs = null;
  async function pdfjs() {
    if (!_pdfjs) {
      _pdfjs = await import(THU_VIEN + "thu-vien/pdfjs/pdf.min.mjs");
      _pdfjs.GlobalWorkerOptions.workerSrc = THU_VIEN + "thu-vien/pdfjs/pdf.worker.min.mjs";
    }
    return _pdfjs;
  }
  async function napPdfLib() {
    if (goc.PDFLib) return goc.PDFLib;
    await new Promise((ok, loi) => { const s = document.createElement("script"); s.src = THU_VIEN + "thu-vien/pdf-lib.min.js"; s.onload = ok; s.onerror = loi; document.head.appendChild(s); });
    return goc.PDFLib;
  }

  const _do = document.createElement("canvas").getContext("2d");
  /** Các dòng chữ của một trang: [{tu: [chữ], hop: [[x0,y0,x1,y1] theo điểm PDF, gốc trên-trái]}]. */
  function dongCuaTrang(noiDung, caoTrang) {
    const tu = [];
    for (const it of noiDung.items) {
      if (!it.str || !it.str.trim()) continue;
      const [a, b, , d, e, f] = it.transform;
      const co = Math.hypot(c0(b), c0(d)) || it.height || 10;
      const y1 = caoTrang - f + co * 0.25, y0 = caoTrang - f - co * 0.9;
      // Vị trí từng chữ trong mảnh chữ: đo bằng đúng kiểu chữ của PDF (gần đúng), rồi nới rộng nửa ký tự mỗi bên cho chắc.
      const kc = (noiDung.styles[it.fontName] || {}).fontFamily || "sans-serif";
      _do.font = `100px ${kc}`;
      const tong = _do.measureText(it.str).width || 1;
      const ty = it.width / tong;
      const nua = (it.width / Math.max(1, it.str.length)) * 0.5;
      for (const m of it.str.matchAll(/\S+/g)) {
        const a = _do.measureText(it.str.slice(0, m.index)).width * ty;
        const b = _do.measureText(it.str.slice(0, m.index + m[0].length)).width * ty;
        tu.push({ w: m[0], x0: e + a - nua, x1: e + b + nua, y0, y1, yg: caoTrang - f, co });
      }
    }
    function c0(x) { return x || 0; }
    tu.sort((p, q) => p.yg - q.yg || p.x0 - q.x0);
    const dong = [];
    for (const t of tu) {
      const cuoi = dong[dong.length - 1];
      if (cuoi && Math.abs(cuoi.yg - t.yg) <= t.co * 0.45) cuoi.ds.push(t);
      else dong.push({ yg: t.yg, ds: [t] });
    }
    return dong.map(d => { d.ds.sort((p, q) => p.x0 - q.x0); return { tu: d.ds.map(t => t.w), hop: d.ds.map(t => [t.x0, t.y0, t.x1, t.y1]) }; });
  }

  async function chePdf(bo, tep) {
    const bc = baoCao();
    const lib = await pdfjs();
    const du = new Uint8Array(await tep.arrayBuffer());
    const tl = await lib.getDocument({ data: du.slice(), cMapUrl: THU_VIEN + "thu-vien/pdfjs/cmaps/", cMapPacked: true,
      standardFontDataUrl: THU_VIEN + "thu-vien/pdfjs/standard_fonts/" }).promise;
    const trang = [];
    let tatCa = "";
    for (let i = 1; i <= tl.numPages; i++) {
      const p = await tl.getPage(i);
      const vp = p.getViewport({ scale: 1 });
      const dong = dongCuaTrang(await p.getTextContent(), vp.height);
      trang.push({ p, vp, dong });
      tatCa += dong.map(d => d.tu.join(" ")).join("\n") + "\n";
    }
    const tt = (await tl.getMetadata().catch(() => ({}))).info || {};
    const thongTin = [tt.Title, tt.Author, tt.Subject, tt.Keywords].filter(Boolean).join(" ");
    const hsTep = bo.hsTrong(tatCa + "\n" + thongTin);
    const scan = trang.filter(t => t.dong.reduce((n, d) => n + d.tu.join("").length, 0) < 5).length;
    if (scan) bc.ghi_chu.push(`${scan} trang không có chữ (trang scan): máy không tự che, hãy xem lại`);
    const chuRa = [];
    const viec = trang.map(t => t.dong.map(d => {
      const tim = bo.timTrongDong(d.tu, d.tu.join(" "), hsTep);
      const t2 = [...d.tu];
      for (const k of tim) { ghi(bc, [k.khop]); t2[k.dau] = k.thay; for (let j = k.dau + 1; j < k.cuoi; j++) t2[j] = ""; }
      chuRa.push(t2.filter(Boolean).join(" "));
      return tim.map(k => {
        const h = d.hop.slice(k.dau, k.cuoi);
        return { thay: k.thay, r: [Math.min(...h.map(x => x[0])), Math.min(...h.map(x => x[1])), Math.max(...h.map(x => x[2])), Math.max(...h.map(x => x[3]))] };
      });
    }).flat());
    themNghi(bc, bo.nghiTen(chuRa.join("\n")));
    const coTenTrongThongTin = bo.timTen(thongTin).length > 0;
    if (!bc.so_ten && !bc.so_ngay && !coTenTrongThongTin) return { bc, blob: new Blob([du], { type: "application/pdf" }), giu_nguyen: true };
    // Vẽ lại từng trang thành ảnh đã tô đen: chữ gốc không còn đi theo tệp.
    const PDFLib = await napPdfLib();
    const ra = await PDFLib.PDFDocument.create();
    const TL = 2.2;     // ~160 dpi
    for (let i = 0; i < trang.length; i++) {
      const { p, vp } = trang[i];
      const v2 = p.getViewport({ scale: TL });
      const cv = document.createElement("canvas");
      cv.width = Math.ceil(v2.width); cv.height = Math.ceil(v2.height);
      const g = cv.getContext("2d");
      g.fillStyle = "#fff"; g.fillRect(0, 0, cv.width, cv.height);
      await p.render({ canvasContext: g, viewport: v2 }).promise;
      for (const { thay, r } of viec[i]) {
        const [x0, y0, x1, y1] = r.map(x => x * TL);
        g.fillStyle = "#000"; g.fillRect(x0 - 2, y0 - 2, x1 - x0 + 4, y1 - y0 + 4);
        const co = Math.max(8, (y1 - y0) * 0.72);
        g.font = `bold ${co}px Arial, sans-serif`;
        g.fillStyle = "#fff"; g.textBaseline = "middle"; g.textAlign = "center";
        g.fillText(thay, (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0 + 2);
      }
      const jpg = await new Promise(ok => cv.toBlob(b => ok(b), "image/jpeg", 0.85));
      const anh = await ra.embedJpg(new Uint8Array(await jpg.arrayBuffer()));
      ra.addPage([vp.width, vp.height]).drawImage(anh, { x: 0, y: 0, width: vp.width, height: vp.height });
    }
    ra.setKeywords([DAU]); ra.setProducer(""); ra.setCreator(""); ra.setTitle(""); ra.setAuthor("");
    bc.ghi_chu.push("PDF sau khi che được gửi dưới dạng ảnh từng trang");
    return { bc, blob: new Blob([await ra.save()], { type: "application/pdf" }) };
  }

  /**
   * Che một tệp. bo: BoTimTen (danh sách rỗng nếu máy chưa có bảng mã: khi đó chỉ dò tên nghi).
   * Trả {ten_goc, ten_ra, blob, bc, trang_thai, loi}
   *   trang_thai: "sach" (không thấy tên) | "da_che" | "can_xem" (trùng tên/tên nghi/ảnh chèn) | "anh" | "khong_che" | "loi"
   */
  async function cheTep(bo, tep) {
    const d = duoi(tep.name);
    const kq = { ten_goc: tep.name, ten_ra: tep.name, blob: tep, bc: baoCao(), trang_thai: "sach", loi: "" };
    if (ANH.includes(d)) { kq.trang_thai = "anh"; kq.bc.ghi_chu.push("Ảnh/scan: máy không tự che. Có tên HS thì đừng gửi."); return kq; }
    if (CU[d]) { kq.trang_thai = "khong_che"; kq.bc.ghi_chu.push(`Tệp ${CU[d]} đời cũ: mở bằng ${CU[d]}, Lưu thành ${d}x rồi chọn lại`); return kq; }
    let xong;
    try {
      if ([".docx", ".xlsx", ".xlsm", ".pptx"].includes(d)) xong = await cheVanPhong(bo, tep, d);
      else if (d === ".pdf") xong = await chePdf(bo, tep);
      else if (CHU.includes(d)) xong = await cheChu(bo, tep);
      else { kq.trang_thai = "khong_che"; kq.bc.ghi_chu.push("Máy chưa đọc được loại tệp này để dò tên HS"); return kq; }
    } catch (e) {
      kq.trang_thai = "loi"; kq.loi = "Không đọc được tệp (" + (e.message || e) + ")"; return kq;
    }
    kq.bc = xong.bc;
    kq.blob = xong.blob;
    const goc = tep.name.replace(/\.[^.]+$/, "");
    const tenMoi = bo.thayThe(goc).chuMoi.replace(/\*\*\/\*\*\/\*\*\*\*/g, "xx-xx-xxxx").replace(/\?/g, "x").replace(/[<>:"\/\\|*]/g, "-");
    kq.ten_ra = tenMoi + d;
    const bc = kq.bc;
    if (bc.trung_ten || bc.nghi.length || bc.ghi_chu.some(g => !g.startsWith("PDF sau khi che"))) kq.trang_thai = "can_xem";
    else if (bc.so_ten || bc.so_ngay || tenMoi !== goc) kq.trang_thai = "da_che";
    return kq;
  }

  goc.CheTen = Object.assign(goc.CheTen || {}, { cheTep, docBangTinh, DAU_DA_CHE: DAU });
})(window);
