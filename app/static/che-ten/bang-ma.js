/* Bảng tên học sinh ↔ mã, chỉ nằm trên máy này (trong trình duyệt), khóa bằng mật khẩu.
 *
 * - Mã ngẫu nhiên kiểu HS-7K3Q (bỏ 0/O, 1/I/L dễ nhầm). Không ghép từ lớp, năm sinh, tên; không dùng mã định danh của Bộ.
 * - Mỗi em giữ MỘT mã suốt những năm học ở trường: nạp lại danh sách, em cùng họ tên + ngày sinh giữ mã cũ.
 * - Lưu trong localStorage của trình duyệt dưới dạng mã hóa AES-GCM 256, khóa suy ra từ mật khẩu (PBKDF2-SHA256).
 *   Tệp khóa tải xuống (bang-ma-hs.khoa) có đúng nội dung đó: mang sang máy khác cần cả tệp lẫn mật khẩu.
 * - Khi đã mở khóa: khóa giải mã giữ trong sessionStorage của thẻ trình duyệt (đóng thẻ là mất), không bao giờ gửi đi.
 */
(function (goc) {
  "use strict";
  const CT = goc.CheTen;
  const KHO = "che-ten:bang-ma";
  const PHIEN = "che-ten:khoa-phien";
  const LAP = 310000;
  const KY_TU = "23456789ABCDEFGHJKMNPQRSTUVWXYZ";

  // Chia nhỏ: String.fromCharCode(...mảng lớn) vượt giới hạn ngăn xếp khi bảng mã có ~900 em (lỗi 13/12)
  const b64 = u8 => {
    const a = new Uint8Array(u8); let s = "";
    for (let i = 0; i < a.length; i += 0x8000) s += String.fromCharCode.apply(null, a.subarray(i, i + 0x8000));
    return btoa(s);
  };
  const tuB64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
  const ngauNhien = n => crypto.getRandomValues(new Uint8Array(n));

  async function khoaTuMatKhau(matKhau, muoi, lap) {
    const goc = await crypto.subtle.importKey("raw", new TextEncoder().encode(matKhau), "PBKDF2", false, ["deriveKey"]);
    return crypto.subtle.deriveKey({ name: "PBKDF2", hash: "SHA-256", salt: muoi, iterations: lap },
      goc, { name: "AES-GCM", length: 256 }, true, ["encrypt", "decrypt"]);
  }

  class SaiMatKhau extends Error {}

  const BangMa = {
    SaiMatKhau,
    daCo: () => !!localStorage.getItem(KHO),
    dangMo: () => !!sessionStorage.getItem(PHIEN),
    hs: [], boQua: [],

    async taoMoi(matKhau) {
      if (matKhau.length < 8) throw new Error("Mật khẩu cần ít nhất 8 ký tự");
      const muoi = ngauNhien(16);
      const khoa = await khoaTuMatKhau(matKhau, muoi, LAP);
      this.hs = []; this.boQua = [];
      await this._giuKhoa(khoa, muoi);
      await this.luu();
    },

    async _giuKhoa(khoa, muoi, lap) {
      const tho = await crypto.subtle.exportKey("raw", khoa);
      sessionStorage.setItem(PHIEN, JSON.stringify({ k: b64(tho), muoi: b64(muoi), lap: lap || LAP }));
    },

    async _khoaPhien() {
      const p = JSON.parse(sessionStorage.getItem(PHIEN) || "null");
      if (!p) throw new Error("Bảng mã đang khóa");
      const k = await crypto.subtle.importKey("raw", tuB64(p.k), "AES-GCM", false, ["encrypt", "decrypt"]);
      return [k, p];
    },

    /** Mở bằng mật khẩu. vo: nội dung tệp khóa (khi mang từ máy khác sang); bỏ trống = dùng bảng đã lưu trên máy. */
    async mo(matKhau, vo) {
      vo = vo || localStorage.getItem(KHO);
      if (!vo) throw new Error("Máy này chưa có bảng mã");
      const v = typeof vo === "string" ? JSON.parse(vo) : vo;
      if (v.loai !== "bang-ma-hs") throw new Error("Tệp không phải tệp khóa bảng mã học sinh");
      const muoi = tuB64(v.muoi);
      const khoa = await khoaTuMatKhau(matKhau, muoi, v.lap);
      let ruot;
      try {
        ruot = await crypto.subtle.decrypt({ name: "AES-GCM", iv: tuB64(v.iv) }, khoa, tuB64(v.du_lieu));
      } catch (e) { throw new SaiMatKhau("Sai mật khẩu"); }
      localStorage.setItem(KHO, JSON.stringify(v));
      await this._giuKhoa(khoa, muoi, v.lap);
      this._nap(ruot);
    },

    _nap(ruot) {
      const d = JSON.parse(new TextDecoder().decode(ruot));
      this.hs = d.hs || []; this.boQua = d.bo_qua || [];
    },

    /** Đọc lại bảng khi đã mở khóa ở trang trước (cùng thẻ trình duyệt). */
    async docLai() {
      if (!this.dangMo() || !this.daCo()) return false;
      const [k] = await this._khoaPhien();
      const v = JSON.parse(localStorage.getItem(KHO));
      try {
        this._nap(await crypto.subtle.decrypt({ name: "AES-GCM", iv: tuB64(v.iv) }, k, tuB64(v.du_lieu)));
      } catch (e) { this.khoa(); return false; }      // bảng đã đổi mật khẩu ở thẻ khác
      return true;
    },

    async luu() {
      const [k, p] = await this._khoaPhien();
      const iv = ngauNhien(12);
      const ruot = new TextEncoder().encode(JSON.stringify({ hs: this.hs, bo_qua: this.boQua }));
      const ma = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, k, ruot);
      localStorage.setItem(KHO, JSON.stringify({ loai: "bang-ma-hs", phien_ban: 1, lap: p.lap, muoi: p.muoi,
        iv: b64(iv), du_lieu: b64(ma), luc: new Date().toISOString() }));
    },

    async doiMatKhau(cu, moi) {
      if (moi.length < 8) throw new Error("Mật khẩu cần ít nhất 8 ký tự");
      await this.mo(cu);
      const muoi = ngauNhien(16);
      await this._giuKhoa(await khoaTuMatKhau(moi, muoi, LAP), muoi);
      await this.luu();
    },

    khoa() { sessionStorage.removeItem(PHIEN); this.hs = []; this.boQua = []; },
    /** Xóa hẳn bảng khỏi máy này (máy dùng nhờ). Máy cô Linh vẫn còn bản của mình. */
    xoaKhoiMay() { this.khoa(); localStorage.removeItem(KHO); },
    tepKhoa: () => localStorage.getItem(KHO),

    _maMoi(daDung) {
      for (;;) {
        const r = ngauNhien(4);
        const ma = "HS-" + [...r].map(x => KY_TU[x % KY_TU.length]).join("");
        if (!daDung.has(ma) && !/^\d+$/.test(ma.slice(3))) { daDung.add(ma); return ma; }
      }
    },

    /** dong: [{ten, ngay_sinh, lop}]. Trả {moi, giu_ma, tong}. */
    /** Nạp/cập nhật danh sách. Mỗi dòng {ten, ngay_sinh, lop, ma_dinh_danh?, so_dinh_danh?}.
     *  Khớp em cũ theo mã định danh Bộ (nếu có), rồi tên + ngày sinh: em cũ giữ nguyên mã HS.
     *  Gắn d.ma = mã HS của từng dòng (trang Dữ liệu trường dùng để gửi cột thống kê kèm mã). */
    async napDanhSach(dong) {
      const daDung = new Set(this.hs.map(h => h.ma));
      const theoTenNgay = new Map(this.hs.map(h => [CT.chuan(h.ten) + "|" + (h.ngay_sinh || ""), h]));
      const theoDinhDanh = new Map(this.hs.filter(h => h.ma_dinh_danh).map(h => [h.ma_dinh_danh, h]));
      const theoTen = new Map();
      for (const h of this.hs) { const k = CT.chuan(h.ten); if (!theoTen.has(k)) theoTen.set(k, []); theoTen.get(k).push(h); }
      let moi = 0, giu = 0;
      const nam = new Date().getFullYear();
      for (const d of dong) {
        let cu = (d.ma_dinh_danh && theoDinhDanh.get(d.ma_dinh_danh)) || theoTenNgay.get(CT.chuan(d.ten) + "|" + d.ngay_sinh);
        if (!cu && !d.ngay_sinh) { const u = theoTen.get(CT.chuan(d.ten)) || []; cu = u.length === 1 ? u[0] : null; }
        if (cu) {
          cu.ten = d.ten; cu.lop = d.lop || cu.lop || ""; if (d.ngay_sinh) cu.ngay_sinh = d.ngay_sinh; cu.nam_cap_nhat = nam; giu++;
        } else {
          cu = { ma: this._maMoi(daDung), ten: d.ten, ngay_sinh: d.ngay_sinh, lop: d.lop, nam_cap_nhat: nam };
          this.hs.push(cu); moi++;
          theoTenNgay.set(CT.chuan(cu.ten) + "|" + cu.ngay_sinh, cu);
          const k = CT.chuan(cu.ten); if (!theoTen.has(k)) theoTen.set(k, []); theoTen.get(k).push(cu);
        }
        if (d.ma_dinh_danh) { cu.ma_dinh_danh = d.ma_dinh_danh; theoDinhDanh.set(d.ma_dinh_danh, cu); }
        if (d.so_dinh_danh) cu.so_dinh_danh = d.so_dinh_danh;
        d.ma = cu.ma;
      }
      await this.luu();
      return { moi, giu_ma: giu, tong: this.hs.length };
    },

    trungTen() {
      const n = new Map();
      for (const h of this.hs) { const k = CT.chuan(h.ten); if (!n.has(k)) n.set(k, []); n.get(k).push(h); }
      return [...n.values()].filter(v => v.length > 1);
    },

    tra(hoi) {
      hoi = CT.gon(hoi);
      if (!hoi) return [];
      if (/^hs-/i.test(hoi)) return this.hs.filter(h => h.ma === hoi.toUpperCase());
      const c = CT.chuan(hoi);
      return this.hs.filter(h => CT.chuan(h.ten).includes(c));
    },

    boTimTen() { return new CT.BoTimTen(this.hs, this.boQua); },
  };

  /** Đọc danh sách HS từ hàng của bảng tính (mảng các mảng). Hiểu "Họ và tên" một cột hoặc "Họ đệm" + "Tên". */
  function docDanhSach(hang) {
    let cot = null, batDau = -1;
    for (let i = 0; i < Math.min(30, hang.length); i++) {
      const c = {};
      (hang[i] || []).forEach((x, j) => {
        const t = CT.chuan(x instanceof Date ? "" : x);
        if (t.includes("ho va ten") || ["ho ten", "ten hoc sinh", "hoc sinh", "ho ten hoc sinh"].includes(t)) { if (c.ten == null) c.ten = j; }
        else if (["ho dem", "ho va dem", "ho va ten dem", "ho"].includes(t)) { if (c.ho == null) c.ho = j; }
        else if (t === "ten") { if (c.tenRieng == null) c.tenRieng = j; }
        else if (t.includes("ngay sinh") || ["ngay thang nam sinh", "ns"].includes(t)) { if (c.ngay == null) c.ngay = j; }
        else if (["lop", "lop hoc", "ten lop"].includes(t)) { if (c.lop == null) c.lop = j; }
      });
      if (c.ten != null || (c.ho != null && c.tenRieng != null)) { cot = c; batDau = i + 1; break; }
    }
    if (!cot) throw new Error('Không thấy cột "Họ và tên" (hoặc "Họ đệm" + "Tên") trong 30 hàng đầu của tệp');
    const o = (d, k) => (cot[k] != null ? d[cot[k]] : null);
    const ra = [], da = new Set();
    let bo = 0;
    for (const d of hang.slice(batDau)) {
      const ten = cot.ten != null ? CT.gon(o(d, "ten")) : CT.gon(`${o(d, "ho") || ""} ${o(d, "tenRieng") || ""}`);
      if (ten.split(" ").length < 2 || /\d/.test(ten)) { if (ten) bo++; continue; }
      const ngay = CT.docNgay(o(d, "ngay")), lop = CT.gon(o(d, "lop"));
      const k = CT.chuan(ten) + "|" + ngay + "|" + lop;
      if (da.has(k)) continue;
      da.add(k);
      ra.push({ ten, ngay_sinh: ngay, lop });
    }
    if (!ra.length) throw new Error("Tệp không có tên học sinh nào");
    return { dong: ra, bo_qua_dong: bo };
  }

  goc.CheTen = Object.assign(goc.CheTen || {}, { BangMa, docDanhSach });
})(typeof window !== "undefined" ? window : globalThis);
