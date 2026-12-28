/* Thể thức văn bản hành chính (Nghị định 30/2020/NĐ-CP, Phụ lục I): những phần luôn có mặt trong văn bản mà KHÔNG phải tên người.
 *
 * Dùng khi dò "cụm giống tên người chưa có trong danh sách" (loi.js, nghiTen). Việc che tên các em CÓ trong bảng mã không đi qua đây.
 * Nguyên tắc: chỉ bỏ qua ĐÚNG phần thể thức, không bỏ cả dòng; chữ còn lại vẫn được dò tên. Không chắc thì vẫn báo.
 * Máy chủ (app/kho/the_thuc.py) đọc chung danh sách JSON giữa hai dấu dưới đây.
 */
(function (goc) {
  "use strict";
  const DU_LIEU = /*JSON*/{
    "tu_thuong": ["trường", "trưởng", "chủ", "chú", "chữ", "chứ", "tổ", "tờ", "tự", "tư", "tử", "độ", "đô", "đồ", "đổ", "đỏ",
      "hộ", "họ", "hỗ", "lễ", "lệ", "phần", "phân", "phấn", "phản", "đường", "dưỡng", "đương", "đảng", "định", "đính", "tổng", "vụ",
      "vở", "kiểu", "triều", "không", "thần", "tặng", "tầng", "lực", "lượng", "cũ", "củ", "khá", "khả", "trận", "ngộ", "hậu", "ấu",
      "mặc", "hạ", "đạo", "đảo", "báo", "cáo", "phẩm", "vận", "vấn", "vạn", "vẫn", "vần", "giảng", "thải", "cháu", "cử",
      "cứ", "cụ", "lúc", "làm", "đang", "đáng", "dạng", "vô", "vợ", "mãi", "mái", "đo", "đó", "đoạn", "đoán", "tố", "tơ", "tả", "tá",
      "nóng", "lỗ", "vuông", "tủ", "thận", "ngõ", "chậu", "đỉnh"],
    "cum": ["chủ nghĩa", "quản lý", "xử lý", "tờ trình", "chương trình", "quy trình", "công trình", "giáo trình", "lộ trình", "trình bày", "trình độ",
      "trình diễn", "đăng ký", "đăng kí", "đăng tải", "nguyên nhân", "nguyên tắc", "nguyện vọng", "gia đình", "dinh dưỡng", "hà nội", "hồ chí minh", "đào tạo", "hồ sơ", "văn phòng", "văn bản", "văn hóa", "văn hoá", "văn nghệ",
      "văn kiện", "cao đẳng", "cao học", "cao điểm", "thái độ", "từ ngày", "từ tháng", "từ năm", "từ điển", "từ vựng", "từ ngữ",
      "lý do", "lý lịch", "lý luận", "lưu trữ", "lưu vt", "lưu hành", "lưu ý", "lưu động", "lưu niệm", "tăng cường", "tăng trưởng",
      "ông bà", "đoàn thanh niên", "đoàn tncs", "đoàn thể", "đoàn đội", "đoàn viên", "đoàn kiểm tra", "đoàn trường tiểu học",
      "triệu đồng", "dương lịch", "vũ trụ", "thái lan", "châu á", "châu âu"],
    "co_quan": ["trường tiểu học", "trường th", "trường thcs", "trường thpt", "trường trung học cơ sở", "trường trung học phổ thông",
      "trường mầm non", "trường mẫu giáo", "phường", "xã", "quận", "huyện", "tỉnh", "đường"],
    "chuc_vu": ["hiệu trưởng", "phó hiệu trưởng", "giám đốc", "phó giám đốc", "trưởng phòng", "phó trưởng phòng", "chánh văn phòng",
      "chủ tịch ubnd", "phó chủ tịch ubnd", "chủ tịch công đoàn", "tổng phụ trách đội"]
  }/*HET*/;

  const thuong = w => w.normalize("NFC").toLowerCase();
  const TU_THUONG = new Set(DU_LIEU.tu_thuong), CHUC_VU = new Set(DU_LIEU.chuc_vu);
  const CUM = DU_LIEU.cum.map(c => c.split(" ")).sort((a, b) => b.length - a.length);
  const CO_QUAN = DU_LIEU.co_quan.map(c => c.split(" "));

  /** Số chữ của cụm thể thức bắt đầu đúng ở chữ thứ i (0: không phải). So cả dấu: "Cao Đẳng" khác "Cao Đăng Khoa". */
  function doDaiCum(tu, i) {
    const c = CUM.find(c => c.every((w, k) => i + k < tu.length && thuong(tu[i + k]) === w));
    if (c) return c.length;
    // Quốc hiệu và tên trường gõ hoặc quét mất dấu
    const kd = tu.slice(i, i + 3).map(goc.CheTen.chuan).join(" ");
    return /^chu nghia viet/.test(kd) ? 2 : /^truong tieu hoc$/.test(kd) ? 3 : 0;
  }

  /** Tên người dùng làm tên trường, tên đường ("Trường Tiểu học Nguyễn Trãi"): số chữ thuộc tên riêng đó, tối đa 3.
   *  Gặp họ khác sau 2 chữ thì dừng, để "Trường Tiểu học Nguyễn Trãi Trần Văn B" vẫn báo Trần Văn B. */
  function tenCoQuan(truoc, tu, i, laHo) {
    if (!CO_QUAN.some(c => c.length <= truoc.length && c.every((w, k) => thuong(truoc[truoc.length - c.length + k]) === w))) return 0;
    let n = 1;
    while (n < 3 && i + n < tu.length && !(n >= 2 && laHo(tu[i + n]))) n++;
    return n;
  }

  /** Dòng họ tên người ký: đứng một mình ngay dưới dòng chức vụ viết HOA. Trả số thứ tự các dòng đó.
   *  Dưới hai chức danh cạnh nhau (vd LỚP TRƯỞNG | HIỆU TRƯỞNG) hoặc cả danh sách tên thì không bỏ qua. */
  function dongNguoiKy(dong) {
    const co = [];
    dong.forEach((d, i) => { d = d.trim(); if (d && !/^\((đã )?ký.*\)$/i.test(d.normalize("NFC"))) co.push([d, i]); });
    const laTen = d => !!d && /^\p{Lu}\p{Ll}+( \p{Lu}\p{Ll}*){1,4}$/u.test(d.normalize("NFC"));
    const hoa = d => d === d.toUpperCase() && /\p{L}/u.test(d);
    const quyen = d => /^(TM|KT|TL|TUQ|Q)\.\s*/.test(d);
    const chucVu = d => hoa(d) && CHUC_VU.has(thuong(d.replace(/^(TM|KT|TL|TUQ|Q)\.\s*/, "")).trim());
    const ra = new Set();
    for (let k = 0; k + 1 < co.length; k++) {
      if (!chucVu(co[k][0]) || !laTen(co[k + 1][0])) continue;
      const truoc = k ? co[k - 1][0] : "", sau = k + 2 < co.length ? co[k + 2][0] : "";
      if ((truoc && hoa(truoc) && !quyen(truoc)) || laTen(sau)) continue;
      ra.add(co[k + 1][1]);
    }
    return ra;
  }

  goc.CheTen = Object.assign(goc.CheTen || {}, { TheThuc: { laTuThuong: w => TU_THUONG.has(thuong(w)), doDaiCum, tenCoQuan, dongNguoiKy } });
})(typeof window !== "undefined" ? window : globalThis);
