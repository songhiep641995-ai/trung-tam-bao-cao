/* Che tên học sinh ngay trong trình duyệt – phần lõi: chuẩn hóa chữ tiếng Việt và tìm tên.
 *
 * Quy tắc (cố ý chặt, thà báo "cần xem lại" còn hơn đoán sai):
 * - Chỉ thay khi gặp ĐỦ họ và tên như trong danh sách (hoa/thường, có dấu/không dấu đều được).
 * - Hai em trùng họ tên: tìm ngày sinh (hoặc lớp) nằm cùng dòng/hàng để biết là em nào.
 *   Không phân biệt được thì vẫn che, ghi "HS-????" và báo "cần xem lại".
 * - Ngày sinh của em có tên trong tệp cũng bị che thành "**／**／****".
 * - Cụm 2–4 chữ viết hoa bắt đầu bằng họ phổ biến mà không có trong danh sách: báo "cần xem lại",
 *   trừ các phần thể thức văn bản như Quốc hiệu, tên cơ quan, chức vụ người ký (the-thuc.js).
 * Không gửi gì lên mạng: mọi việc chạy trên máy đang mở trang.
 */
(function (goc) {
  "use strict";
  const MA_TRUNG = "HS-????";
  const CHE_NGAY = "**/**/****";

  function boDau1(ch) {
    if (ch === "đ" || ch === "Đ") return "d";
    return ch.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  }

  /** Trả [chữ chuẩn, vị trí gốc từng ký tự]: thường, không dấu, mọi dấu câu thành 1 khoảng trắng. */
  function chuanViTri(s) {
    const ra = [], vt = [];
    let i = 0;
    for (const ch of String(s || "")) {
      for (let c of boDau1(ch)) {
        if (!/[\p{L}\p{N}]/u.test(c)) c = " ";
        if (c === " " && (!ra.length || ra[ra.length - 1] === " ")) continue;
        ra.push(c); vt.push(i);
      }
      i += ch.length;
    }
    if (ra.length && ra[ra.length - 1] === " ") { ra.pop(); vt.pop(); }
    return [ra.join(""), vt];
  }
  const chuan = s => chuanViTri(s)[0];
  const gon = s => String(s == null ? "" : s).normalize("NFC").replace(/\s+/g, " ").trim();

  const HO_PHO_BIEN = new Set(("Nguyễn Trần Lê Phạm Hoàng Huỳnh Phan Vũ Võ Đặng Bùi Đỗ Hồ Ngô Dương Lý Đinh Trịnh Đoàn Mai Lâm " +
    "Lương Cao Tạ Chu Hà Tống Quách Thái Lưu Kiều Văn Châu Đào Triệu Mạc Lục Từ Khổng Thân Tô Trương " +
    "Vương Doãn Âu Diệp Giang Hứa Kim Nông Lò Phùng Tăng Ông Hầu Cù Kha").split(" ").map(chuan));

  const NGAY = /(?<!\d)(\d{1,2})\s*[\/\-.]\s*(\d{1,2})\s*[\/\-.]\s*(\d{4})(?!\d)/g;
  const hai = n => String(n).padStart(2, "0");

  /** Nhiều kiểu ngày -> 'dd/mm/yyyy' (hoặc ''). Nhận cả Date. */
  function docNgay(s) {
    if (s == null || s === "") return "";
    if (s instanceof Date) return `${hai(s.getUTCDate())}/${hai(s.getUTCMonth() + 1)}/${s.getUTCFullYear()}`;
    const m = new RegExp(NGAY.source).exec(String(s));
    if (!m) return "";
    const d = +m[1], t = +m[2];
    if (d < 1 || d > 31 || t < 1 || t > 12) return "";
    return `${hai(d)}/${hai(t)}/${m[3]}`;
  }

  const thoat = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

  class BoTimTen {
    constructor(dsHs, boQua) {
      this.ds = dsHs || [];
      this.theoTen = new Map();
      for (const hs of this.ds) {
        const k = chuan(hs.ten);
        if (!this.theoTen.has(k)) this.theoTen.set(k, []);
        this.theoTen.get(k).push(hs);
      }
      const ten = [...this.theoTen.keys()].sort((a, b) => b.length - a.length);   // tên dài trước
      this.mau = ten.length ? new RegExp("(?<![\\p{L}\\p{N}])(" + ten.map(thoat).join("|") + ")(?![\\p{L}\\p{N}])", "gu") : null;
      this.boQua = new Set((boQua || []).map(chuan).filter(Boolean));
    }

    _chon(ungVien, nguCanh) {
      if (ungVien.length === 1) return ungVien[0];
      const ngay = new Set([...String(nguCanh || "").matchAll(NGAY)].map(m => docNgay(m[0])));
      const theoNgay = ungVien.filter(h => h.ngay_sinh && ngay.has(h.ngay_sinh));
      if (theoNgay.length === 1) return theoNgay[0];
      const nc = " " + chuan(nguCanh) + " ";
      const theoLop = ungVien.filter(h => h.lop && nc.includes(" " + chuan(h.lop) + " "));
      if (theoLop.length === 1) return theoLop[0];
      return null;
    }

    timTen(chu, nguCanh) {
      if (!chu || !this.mau) return [];
      const [norm, vt] = chuanViTri(chu);
      const ra = [];
      for (const m of norm.matchAll(this.mau)) {
        const hs = this._chon(this.theoTen.get(m[1]), nguCanh != null ? nguCanh : chu);
        const cuoi = vt[m.index + m[0].length - 1];
        ra.push({ batDau: vt[m.index], ketThuc: cuoi + (chu.codePointAt(cuoi) > 0xffff ? 2 : 1),
                  thay: hs ? hs.ma : MA_TRUNG, hs, loai: "ten" });
      }
      return ra;
    }

    timNgaySinh(chu, cacHs) {
      const can = new Map();
      for (const h of cacHs) if (h && h.ngay_sinh) can.set(h.ngay_sinh, h);
      if (!can.size || !chu) return [];
      return [...String(chu).matchAll(NGAY)].filter(m => can.has(docNgay(m[0])))
        .map(m => ({ batDau: m.index, ketThuc: m.index + m[0].length, thay: CHE_NGAY, hs: can.get(docNgay(m[0])), loai: "ngay" }));
    }

    /** Che tên + ngày sinh của các em tìm thấy (và của hsThem: các em có mặt cùng hàng / cùng tệp). */
    thayThe(chu, nguCanh, hsThem) {
      if (!chu) return { chuMoi: chu || "", khops: [] };
      const ten = this.timTen(chu, nguCanh);
      const cacHs = ten.filter(k => k.hs).map(k => k.hs).concat((hsThem || []).filter(Boolean));
      const tat = ten.concat(this.timNgaySinh(chu, cacHs)).sort((a, b) => a.batDau - b.batDau);
      const khops = [];
      let cuoi = -1;
      for (const k of tat) if (k.batDau >= cuoi) { khops.push(k); cuoi = k.ketThuc; }
      let moi = "", i = 0;
      for (const k of khops) { moi += chu.slice(i, k.batDau) + k.thay; i = k.ketThuc; }
      return { chuMoi: moi + chu.slice(i), khops };
    }

    hsTrong(chu) { return this.timTen(chu).filter(k => k.hs).map(k => k.hs); }

    /** tu: các chữ của 1 dòng. Trả [{dau, cuoi (không gồm), thay, khop}] theo chỉ số chữ. */
    timTrongDong(tu, nguCanh, hsThem) {
      let dong = "";
      const viTri = tu.map(w => { if (dong) dong += " "; const a = dong.length; dong += w; return [a, dong.length]; });
      const kq = this.thayThe(dong, nguCanh != null ? nguCanh : dong, hsThem);
      const ra = [], phu = new Set();
      for (const k of kq.khops) {
        const ds = viTri.map((v, i) => (v[0] < k.ketThuc && v[1] > k.batDau ? i : -1)).filter(i => i >= 0);
        if (!ds.length || ds.some(i => phu.has(i))) continue;
        ds.forEach(i => phu.add(i));
        ra.push({ dau: ds[0], cuoi: ds[ds.length - 1] + 1, thay: k.thay, khop: k });
      }
      return ra;
    }

    /** Cụm giống tên người (bắt đầu bằng họ phổ biến) nhưng không có trong danh sách. */
    nghiTen(chu) {
      const ra = [], TT = goc.CheTen.TheThuc, cacDong = String(chu || "").split("\n"), nguoiKy = TT.dongNguoiKy(cacDong);
      cacDong.forEach((d, i) => { if (!nguoiKy.has(i)) this._nghiDong(d, TT, ra); });
      return ra;
    }

    _nghiDong(chu, TT, ra) {
      const laHo = w => HO_PHO_BIEN.has(chuan(w)) && !TT.laTuThuong(w);
      const nhom = [];
      let truoc = [];                 // các chữ đứng ngay trước nhóm (kể cả chữ thường), để nhận "phường …", "Trường Tiểu học …"
      const dong = () => {
        // "Em Phạm Gia Hân": bỏ các chữ viết hoa đứng trước họ (Em, Học sinh…)
        for (let i = 0; i < nhom.length;) {
          const boDi = TT.doDaiCum(nhom, i) || (laHo(nhom[i]) ? TT.tenCoQuan(truoc.concat(nhom.slice(0, i)), nhom, i, laHo) : 1);
          if (boDi) { i += boDi; continue; }
          const ten = nhom.slice(i, i + 4);
          i += 4;
          if (ten.length < 2) continue;
          const cum = ten.join(" "), c = chuan(cum);
          if (!this.boQua.has(c) && !this.theoTen.has(c) && !ra.includes(cum)) ra.push(cum);
        }
        truoc = truoc.concat(nhom);
        nhom.length = 0;
      };
      let cuoi = null;
      for (const m of chu.matchAll(/[\p{L}\p{N}]+/gu)) {
        const w = m[0];
        const lien = cuoi !== null && chu.slice(cuoi, m.index).replace(/ /g, "") === "";
        if (!lien) { dong(); truoc = []; }
        if (w.length > 1 && w[0] !== w[0].toLowerCase()) nhom.push(w);
        else { dong(); truoc.push(w); }
        cuoi = m.index + w.length;
      }
      dong();
    }
  }

  goc.CheTen = Object.assign(goc.CheTen || {}, { BoTimTen, chuan, chuanViTri, gon, docNgay, MA_TRUNG, CHE_NGAY });
})(typeof window !== "undefined" ? window : globalThis);
