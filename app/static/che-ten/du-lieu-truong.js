/* Dữ liệu trường: đọc Excel dshs / dsgiaovien / dslop NGAY TRONG TRÌNH DUYỆT rồi tách cột.
 *
 *  Học sinh: họ tên, ngày sinh, mã định danh Bộ, số định danh cá nhân -> vào bảng mã (mã hóa, ở máy này).
 *            Máy chủ chỉ nhận mã HS + khối, lớp, giới tính, dân tộc, trạng thái, năm sinh, mã địa phương.
 *  Giáo viên: bỏ điện thoại, mã định danh Bộ; ngày sinh chỉ gửi tháng + năm.
 *  Lớp: gửi đủ các cột.
 *  Cần: loi.js, bang-ma.js, jszip, che-tep.js (docBangTinh).
 */
(function (goc) {
  "use strict";
  const CT = goc.CheTen;

  // tên cột trong tệp (đã bỏ dấu, chữ thường) -> tên trường. Cột không có ở đây thì BỎ, không gửi.
  const COT = {
    hoc_sinh: {
      "khoi hoc": "khoi", "khoi": "khoi", "lop hoc": "lop", "lop": "lop",
      "ma dinh danh bo gd dt": "_ma_dinh_danh", "ma dinh danh bo gddt": "_ma_dinh_danh", "ma dinh danh": "_ma_dinh_danh",
      "so dinh danh ca nhan": "_so_dinh_danh", "so dinh danh": "_so_dinh_danh",
      "ho ten": "_ten", "ho va ten": "_ten", "ngay sinh": "_ngay_sinh",
      "gioi tinh": "gioi_tinh", "dan toc": "dan_toc", "trang thai": "trang_thai",
      "ma dia phuong": "ma_dia_phuong", "phuong/xa": "phuong_xa", "phuong xa": "phuong_xa", "xa/phuong": "phuong_xa",
    },
    giao_vien: {
      "ho ten": "ho_ten", "ho va ten": "ho_ten", "ngay sinh": "_ngay_sinh", "gioi tinh": "gioi_tinh",
      "trang thai": "trang_thai", "dan toc": "dan_toc", "vi tri viec lam": "vi_tri", "nhom chuc vu": "chuc_vu",
      "hinh thuc hop dong": "hop_dong", "trinh do chuyen mon nghiep vu": "trinh_do", "trinh do cmnv": "trinh_do",
      // tệp cổng Sở ghi tắt "T.Độ chuyên môn nghiệp vụ" (dấu chấm thành dấu cách) -> 13/12 web bỏ sót cột này
      "t do chuyen mon nghiep vu": "trinh_do", "t do cmnv": "trinh_do", "trinh do chuyen mon": "trinh_do",
      "mon day": "mon_day",
      // cố ý KHÔNG có: điện thoại, mã định danh -> không bao giờ rời máy này
    },
    lop: {
      "ten lop": "ten_lop", "khoi": "khoi", "giao vien chu nhiem": "gvcn", "gvcn": "gvcn",
      "hoc ngoai ngu 1": "nn1", "hoc ngoai ngu 2": "nn2", "lop ghep": "lop_ghep", "ghep vao lop": "ghep_vao",
      "ban tru": "ban_tru", "so buoi hoc tren tuan": "so_buoi", "lop giai the": "giai_the", "diem truong": "diem_truong",
    },
  };
  const COT_CAN = { hoc_sinh: "_ten", giao_vien: "ho_ten", lop: "ten_lop" };
  const TEN_BANG = { hoc_sinh: "học sinh", giao_vien: "giáo viên", lop: "lớp" };

  function chuanCot(x) {
    return CT.chuan(x instanceof Date ? "" : x).replace(/\u0111/g, "d").replace(/[^a-z0-9/ ]/g, " ")
      .replace(/\s*\/\s*/g, "/").replace(/\s+/g, " ").trim();
  }

  /** Tìm hàng tiêu đề trong 30 hàng đầu (tệp có dòng "UBND...", "DANH SÁCH..." ở trên). */
  function timTieuDe(hang, bang) {
    const bo = COT[bang];
    for (let i = 0; i < Math.min(30, hang.length); i++) {
      const vi = {}, bo_qua = [];
      (hang[i] || []).forEach((x, j) => {
        const t = chuanCot(x);
        if (!t || t === "stt") return;
        if (bo[t]) { if (vi[bo[t]] == null) vi[bo[t]] = j; } else bo_qua.push(String(x).trim());
      });
      if (vi[COT_CAN[bang]] != null) return { vi, batDau: i + 1, bo_qua };
    }
    throw new Error(`Không thấy hàng tiêu đề của danh sách ${TEN_BANG[bang]} (cần cột "${bang === "lop" ? "Tên lớp" : "Họ tên"}")`);
  }

  function namSinh(v) {
    const n = CT.docNgay(v);                       // "dd/mm/yyyy" hoặc ""
    const m = (n || String(v || "")).match(/(19|20)\d\d/);
    return m ? m[0] : "";
  }

  function thangNam(v) {
    const n = CT.docNgay(v);                       // "dd/mm/yyyy"
    const m = (n || "").match(/^\d{1,2}\/(\d{1,2})\/((19|20)\d\d)$/);
    return m ? `${m[2]}-${m[1].padStart(2, "0")}` : "";
  }

  /** Đoán năm học từ các hàng tiêu đề ("Năm học: 2026-2027"). */
  function doanNamHoc(hang) {
    for (const d of hang.slice(0, 15)) for (const x of d || []) {
      const m = String(x || "").match(/(20\d\d)\s*[-–]\s*(20\d\d)/);
      if (m && +m[2] === +m[1] + 1) return `${m[1]}-${m[2]}`;
    }
    return "";
  }

  /** Tệp HS của từng lớp không có cột Lớp, tên lớp ghi ở dòng tiêu đề "DANH SÁCH HỌC SINH LỚP 1/1". */
  function doanLop(hang) {
    for (const d of hang.slice(0, 15)) for (const x of d || []) {
      const t = " " + CT.chuan(x instanceof Date ? "" : x) + " ";      // chuan() đổi "1/1" thành "1 1"
      const m = t.match(/ lop (\d{1,2}) (\d{1,2}) /) || t.match(/ lop (\d{1,2}[a-z]) /);
      if (m) return m[2] ? `${m[1]}/${m[2]}` : m[1].toUpperCase();
    }
    return "";
  }

  /** Đọc tệp + tách cột. HS cần bảng mã đang mở (bm). Trả {dong (để gửi), xem (vài dòng xem trước), bo_qua, nam_hoc}. */
  async function chuanBi(bang, tep, bm) {
    const hang = await CT.docBangTinh(tep);
    const { vi, batDau, bo_qua } = timTieuDe(hang, bang);
    const lay = (d, k) => (vi[k] != null ? CT.gon(d[vi[k]] instanceof Date ? CT.docNgay(d[vi[k]]) : d[vi[k]]) : "");
    const truong = Object.values(COT[bang]).filter((v, i, a) => !v.startsWith("_") && a.indexOf(v) === i && vi[v] != null);
    const ra = [], rieng = [];
    const lopTieuDe = bang === "hoc_sinh" && vi.lop == null ? doanLop(hang) : "";
    if (lopTieuDe) truong.push("lop");
    if (lopTieuDe && vi.khoi == null) truong.push("khoi");
    for (const d of hang.slice(batDau)) {
      const chinh = lay(d, COT_CAN[bang]);
      if (!chinh || (bang !== "lop" && /\d/.test(chinh))) continue;
      const x = {};
      for (const k of truong) x[k] = lay(d, k);
      if (lopTieuDe) { x.lop = lopTieuDe; if (vi.khoi == null) x.khoi = "Khối " + lopTieuDe.match(/^\d+/)[0]; }
      if (bang === "hoc_sinh") {
        rieng.push({ ten: chinh, ngay_sinh: CT.docNgay(d[vi._ngay_sinh]) || "", lop: x.lop || "",
                     ma_dinh_danh: lay(d, "_ma_dinh_danh"), so_dinh_danh: lay(d, "_so_dinh_danh") });
      }
      if (bang !== "lop" && vi._ngay_sinh != null) x.nam_sinh = namSinh(d[vi._ngay_sinh]);
      if (bang === "giao_vien" && vi._ngay_sinh != null) x.ngay_sinh = thangNam(d[vi._ngay_sinh]);   // anh chọn 12/12: GV gửi tháng/năm, giữ ngày ở máy trường
      ra.push(x);
    }
    if (!ra.length) throw new Error(`Tệp không có dòng ${TEN_BANG[bang]} nào`);
    let bc = null;
    if (bang === "hoc_sinh") {
      if (!bm || !bm.dangMo()) throw new Error("Cần mở bảng mã trên máy này trước khi nạp danh sách học sinh");
      bc = await bm.napDanhSach(rieng);           // họ tên, ngày sinh, mã định danh ở lại máy này
      rieng.forEach((r, i) => { ra[i].ma = r.ma; });
    }
    return { dong: ra, bo_qua, nam_hoc: doanNamHoc(hang), bang_ma: bc, so_cot_gui: truong.length + (bang === "hoc_sinh" ? 1 : 0) };
  }

  async function gui(bang, namHoc, dong) {
    const r = await fetch("/du-lieu-truong/nap", {
      method: "POST", headers: { "Content-Type": "application/json" }, credentials: "same-origin",
      body: JSON.stringify({ bang, nam_hoc: namHoc, dong }),
    });
    const j = await r.json().catch(() => ({ ok: false, loi: `Máy chủ trả lỗi ${r.status}` }));
    if (!j.ok) throw new Error(j.loi || "Nạp không thành công");
    return j.so_dong;
  }

  goc.CheTen = Object.assign(goc.CheTen || {}, { DuLieuTruong: { chuanBi, gui, doanNamHoc, doanLop, COT } });
})(typeof window !== "undefined" ? window : globalThis);
