"""Bé Mây hiểu câu hỏi dữ liệu trường bằng AI (GĐ10), không cần dạy từng câu.

  1. AI nhận: tên bảng, tên cột, các GIÁ TRỊ có thể chọn (chức vụ, dân tộc, tên lớp...) và câu hỏi.
     AI KHÔNG nhận dòng dữ liệu nào, không thấy tên giáo viên trong bảng, không bao giờ có tên học sinh
     (máy chủ không có tên học sinh).
  2. AI viết MỘT câu SQL chỉ đọc (SELECT) + mẫu câu trả lời.
  3. Chương trình kiểm: chỉ SELECT, chỉ 3 bảng dữ liệu trường, đúng năm học; chạy trên kết nối chỉ đọc,
     có giới hạn thời gian; rồi tự điền con số vào câu trả lời (AI không thấy kết quả).
  4. Câu đã hỏi (cùng cách viết) thì dùng lại SQL đã lưu, trả lời ngay.
"""
import json
import os
import re
import sqlite3
import time

from . import ai, du_lieu_truong as dlt
from .chu import bo_dau
from .csdl import DUONG_DAN_DB, ket_noi

BANG_DUOC = {"dl_hoc_sinh", "dl_giao_vien", "dl_lop"}
CAM = re.compile(r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|vacuum|reindex|"
                 r"load_extension|sqlite_master|sqlite_schema|trigger)\b", re.I)
MO_TA_BANG = {
    "dl_hoc_sinh": "học sinh (mỗi dòng 1 em; KHÔNG có họ tên, chỉ mã HS)",
    "dl_giao_vien": "cán bộ, giáo viên, nhân viên (mỗi dòng 1 người). ngay_sinh dạng 'YYYY-MM' (chỉ tháng/năm)",
    "dl_lop": "lớp học (mỗi dòng 1 lớp; gvcn = họ tên giáo viên chủ nhiệm)",
}
COT_KHONG_GUI_GIA_TRI = {"ma", "ho_ten", "gvcn", "ngay_sinh", "stt"}   # tên người / mã: không gửi giá trị cho AI

SCHEMA = """
CREATE TABLE IF NOT EXISTS hoi_sql (
    khoa TEXT PRIMARY KEY, cau TEXT, nam_hoc TEXT, sql TEXT, mau TEXT, tieu_de TEXT,
    mo_hinh TEXT, luc REAL, lan_dung INTEGER DEFAULT 0
);
"""

# Giải nghĩa chữ riêng của trường (anh duyệt 13/12, answer-2.docx). Quản trị sửa được ở trang Cài đặt AI.
BAN_DO_MAC_DINH = """- "Giáo viên" = người có vi_tri 'Giáo viên' (không tính cán bộ quản lý, nhân viên). "Cán bộ, giáo viên, nhân viên" / "nhân sự" = cả bảng dl_giao_vien.
- "CBQL" / "cán bộ quản lý" = Hiệu trưởng và Phó hiệu trưởng (xem cột chuc_vu).
- "Tổ trưởng chuyên môn" xem ở cột chuc_vu (Nhóm chức vụ).
- Mặc định CHỈ tính người còn ở trường: bỏ trạng thái nghỉ hưu, chuyển đi, thôi học, nghỉ việc... (giữ 'Đang làm việc', 'Đang học', 'Chuyển đến'), trừ khi câu hỏi hỏi riêng về những người đó.
- NN1 = Ngoại ngữ 1, NN2 = Ngoại ngữ 2, GVCN = giáo viên chủ nhiệm.
- "Mã địa phương" của học sinh là mã liên kết với tệp khác, chưa dùng để trả lời.
- Học sinh: máy chủ KHÔNG có họ tên, ngày sinh đầy đủ của học sinh. Hỏi tên học sinh thì trả lời là không có (tên chỉ xem ở máy trường)."""

LOI_NHAC = """Bạn là Bé Mây, trợ lý dữ liệu của một trường tiểu học. Người dùng hỏi bằng tiếng Việt (có thể viết tắt, thiếu dấu, sai chính tả).
Việc của bạn: hiểu câu hỏi và viết MỘT câu SQLite SELECT để chương trình chạy. Bạn KHÔNG thấy dữ liệu; chương trình sẽ chạy SQL và điền kết quả.

Giải nghĩa của nhà trường (luôn theo đúng):
{ban_do}

Quy tắc SQL:
- Chỉ dùng các bảng/cột dưới đây. Dữ liệu đã là của năm học {nam_hoc}: KHÔNG cần (và không được) lọc theo năm học.
- Cột ghi "chưa có dữ liệu" là cột trống: câu hỏi cần cột đó thì trả dạng 3 (khong_co), không được đếm ra 0.
- Giá trị chữ: dùng đúng giá trị trong danh sách cho sẵn (phân biệt dấu). Tên người trong câu hỏi ("cô Hiền", "thầy Hùng") thì dùng LIKE '%Hiền%' trên ho_ten hoặc gvcn.
- "bao nhiêu" -> COUNT. "tên gì / là ai / những ai / kể tên" -> trả cột ho_ten (thêm cột liên quan nếu có ích).
- "nhiều nhất / ít nhất / đông nhất / lớn tuổi nhất": trả TẤT CẢ dòng bằng giá trị cao nhất/thấp nhất (không dùng LIMIT 1, vì có thể nhiều dòng bằng nhau).
- So sánh tháng/năm sinh giáo viên: ngay_sinh dạng 'YYYY-MM' (chương trình tự hiển thị thành MM/YYYY).
- Chỉ lấy cột cần cho câu trả lời (vd hỏi tên thì chỉ ho_ten, không lặp lại cột đã lọc như mon_day).
- Câu hỏi có nhiều ý (vd "bao nhiêu em nữ, GVCN là ai") -> một SELECT với các truy vấn con, đặt tên cột rõ (AS so_nu, AS gvcn).
- Không dùng LIMIT nhỏ hơn 200.
{ngu_canh}
Bảng (cột [các giá trị có thật]):
{luoc_do}

Câu hỏi: "{cau}"

Trả về đúng MỘT JSON, chọn một trong ba dạng:
1) Trả lời được: {{"sql": "<SELECT>", "mau": "<câu trả lời tiếng Việt, ngắn, tự nhiên>", "ghi_chu": "<tùy chọn: điều người hỏi nên biết, vd cách bạn hiểu câu hỏi>"}}
   Trong "mau" dùng chỗ trống để chương trình điền: {{so}} = số dòng kết quả (hoặc giá trị COUNT nếu SQL chỉ trả 1 ô),
   {{ds}} = các dòng kết quả nối lại, {{ten_cot}} = giá trị cột đó ở dòng đầu (vd {{so_nu}}, {{gvcn}}). KHÔNG tự viết con số.
2) Câu hỏi mơ hồ, hiểu nhiều cách mà kết quả khác nhau: {{"hoi_lai": "<một câu hỏi lại ngắn, nêu các lựa chọn>"}}
3) Dữ liệu không có thông tin đó, hoặc câu hỏi không phải về học sinh/giáo viên/lớp (vd hỏi về hồ sơ, công văn, kế hoạch, tệp): {{"khong_co": "<nói ngắn: thiếu thông tin gì>", "ve_kho": true nếu là câu hỏi về hồ sơ/tài liệu}}"""


TU_HO_SO = re.compile(r"\b(ho so|ke hoach|cong van|quyet dinh|to trinh|bien ban|thong bao|nghi quyet|tai lieu|van ban|"
                      r"giao an|tep|file|thong tu|so ket|tong ket|bao cao)\b|\d+\s*/\s*[a-z]")


def dung_duoc() -> bool:
    """Có não Claude và đã nạp dữ liệu trường."""
    return ai.dung_claude() and bool(dlt.cac_nam_hoc())


def la_cau_ho_so(cau: str) -> bool:
    """Câu hỏi rõ ràng về hồ sơ/tài liệu (có số hiệu, "kế hoạch", "báo cáo"...): để kho hồ sơ trả lời.
    Riêng "lớp 5/2", "1/1"... là tên lớp, không phải số hiệu."""
    k = bo_dau(cau).lower()
    k = re.sub(r"\b[1-5]\s*/\s*\d{1,2}\b", " ", k)
    return bool(TU_HO_SO.search(k))


def xoa_luu() -> None:
    """Đổi não hoặc đổi giải nghĩa thì bỏ các câu SQL đã lưu (để AI hiểu lại theo cách mới)."""
    with ket_noi() as c:
        c.execute("DELETE FROM hoi_sql")


def khoi_tao():
    with ket_noi() as c:
        c.executescript(SCHEMA)


def luoc_do(nam_hoc: str) -> str:
    dong = []
    with ket_noi() as c:
        for bang in sorted(BANG_DUOC):
            cot = [r[1] for r in c.execute(f"PRAGMA table_info({bang})")]
            phan, trong = [], []
            for k in cot:
                if k == "nam_hoc":
                    continue
                if k in COT_KHONG_GUI_GIA_TRI:
                    phan.append(k)
                    continue
                gt = [r[0] for r in c.execute(
                    f"SELECT DISTINCT {k} FROM {bang} WHERE nam_hoc = ? AND {k} IS NOT NULL AND {k} != '' ORDER BY {k} LIMIT 41", (nam_hoc,))]
                if not gt:
                    trong.append(k)
                    continue
                vi_du = ", ".join(f"'{g}'" for g in gt[:40]) + (" …" if len(gt) > 40 else "")
                phan.append(f"{k} [{vi_du}]")
            so = c.execute(f"SELECT COUNT(*) FROM {bang} WHERE nam_hoc = ?", (nam_hoc,)).fetchone()[0]
            dong.append(f"- {bang} ({so} dòng): {MO_TA_BANG[bang]}\n  cột: " + "; ".join(phan)
                        + (f"\n  chưa có dữ liệu: {', '.join(trong)}" if trong else ""))
    return "\n".join(dong)


def kiem_sql(sql: str, nam_hoc: str) -> str:
    """Chỉ cho phép một câu SELECT trên 3 bảng dữ liệu trường. Sai thì báo lỗi, không chạy."""
    s = (sql or "").strip().rstrip(";").strip()
    if not re.match(r"(?is)^(select|with)\b", s):
        raise ValueError("không phải câu SELECT")
    if ";" in s or "--" in s or "/*" in s:
        raise ValueError("có nhiều câu lệnh hoặc chú thích")
    if CAM.search(s):
        raise ValueError("có lệnh không được phép")
    bang = {b.lower() for b in re.findall(r"(?i)\b(?:from|join)\s+([a-z_][a-z0-9_]*)", s)}
    cte = {b.lower() for b in re.findall(r"(?i)\b([a-z_][a-z0-9_]*)\s+as\s*\(", s)}
    if not bang or not (bang - cte) <= BANG_DUOC:
        raise ValueError(f"dùng bảng không được phép: {', '.join(sorted(bang - cte - BANG_DUOC))}")
    return ap_nam_hoc(s, nam_hoc)


def ap_nam_hoc(sql: str, nam_hoc: str) -> str:
    """Chương trình tự lọc năm học: mỗi bảng sau FROM/JOIN thay bằng bảng con chỉ gồm năm học đó
    (AI hay quên điều kiện năm học, đo 13/12: 6/20 câu). Bí danh giữ nguyên để cột "dl_lop.gvcn" vẫn đúng."""
    if not re.fullmatch(r"20\d\d-20\d\d", nam_hoc or ""):
        raise ValueError("năm học không hợp lệ")

    def thay(m):
        bang, bi_danh = m.group(2).lower(), m.group(4)
        return f"{m.group(1)} (SELECT * FROM {bang} WHERE nam_hoc = '{nam_hoc}') AS {bi_danh or bang}"
    return re.sub(r"(?i)(\bfrom|\bjoin|,)\s*(dl_hoc_sinh|dl_giao_vien|dl_lop)\b(?!\.)(\s+(?:as\s+)?(?!where\b|join\b|on\b|group\b|order\b|"
                  r"left\b|inner\b|cross\b|limit\b|union\b|having\b|natural\b)([a-z_][a-z0-9_]*))?", thay, sql)


def chay_sql(sql: str, gioi_han: int = 200) -> tuple[list[str], list[tuple]]:
    """Chạy trên kết nối CHỈ ĐỌC, tối đa ~2 giây."""
    conn = sqlite3.connect(f"file:{DUONG_DAN_DB}?mode=ro", uri=True, timeout=5)
    try:
        conn.execute("PRAGMA query_only = 1")
        het = time.time() + 2
        conn.set_progress_handler(lambda: 1 if time.time() > het else 0, 10000)
        cur = conn.execute(sql)
        cot = [d[0] for d in cur.description or []]
        return cot, cur.fetchmany(gioi_han)
    finally:
        conn.close()


def _khoa(cau: str, nam_hoc: str) -> str:
    return nam_hoc + "|" + re.sub(r"[^a-z0-9/ ]", "", bo_dau(cau).lower()).strip()


def _lay_luu(khoa: str):
    with ket_noi() as c:
        r = c.execute("SELECT * FROM hoi_sql WHERE khoa = ?", (khoa,)).fetchone()
        if r:
            c.execute("UPDATE hoi_sql SET lan_dung = lan_dung + 1 WHERE khoa = ?", (khoa,))
        return dict(r) if r else None


def _luu(khoa, cau, nam_hoc, sql, mau, tieu_de, mo_hinh):
    """tieu_de: lưu JSON phụ (ghi_chu)."""
    with ket_noi() as c:
        c.execute("INSERT OR REPLACE INTO hoi_sql (khoa, cau, nam_hoc, sql, mau, tieu_de, mo_hinh, luc) VALUES (?,?,?,?,?,?,?,?)",
                  (khoa, cau, nam_hoc, sql, mau, json.dumps(tieu_de, ensure_ascii=False), mo_hinh, time.time()))


def _dien(mau: str, cot: list[str], hang: list[tuple], so) -> str:
    mau = (mau or "").strip() or "Kết quả: {so}."
    dau = dict(zip(cot, hang[0])) if hang else {}
    ds = "; ".join(", ".join("" if v is None else str(v) for v in h) for h in hang[:60]) + (" …" if len(hang) > 60 else "")

    def thay(m):
        k = m.group(1)
        if k == "so":
            return str(so)
        if k == "ds":
            return ds or "(không có)"
        if k in dau:
            return "" if dau[k] is None else str(dau[k])
        return m.group(0)
    return re.sub(r"\{(\w+)\}", thay, mau)


def tra_loi(cau: str, nam_hoc: str, truoc: str = "", truoc_sql: str = "", dung_ai: bool = True) -> dict:
    """{trang_thai: xong|can_ai|hoi_lai|khong_co|ve_kho|ai_ban|loi_sql, ...}. Con số do chương trình đọc từ CSDL."""
    t0 = time.perf_counter()
    truoc, truoc_sql = (truoc or "")[:300], (truoc_sql or "")[:1500]
    khoa = _khoa((f"{truoc} | {truoc_sql} → " if truoc else "") + cau, nam_hoc)
    luu = _lay_luu(khoa)
    tt, ghi_chu = {}, ""
    if luu:
        sql, mau, mo_hinh = luu["sql"], luu["mau"], luu["mo_hinh"]
        ghi_chu = json.loads(luu["tieu_de"] or "{}").get("ghi_chu", "") if (luu["tieu_de"] or "").startswith("{") else ""
    else:
        if not dung_ai:
            return {"trang_thai": "can_ai", "nam_hoc": nam_hoc}
        ngu_canh = ""
        if truoc:
            ngu_canh = (f'\nNgữ cảnh hội thoại: câu hỏi ngay trước là "{truoc}"'
                        + (f" và SQL đã dùng: {truoc_sql}" if truoc_sql else "")
                        + '.\nNếu câu mới nối tiếp ("tên gì?", "còn lớp 5/3?", "họ là ai", hoặc là câu trả lời cho câu hỏi lại) thì hiểu theo câu trước; nếu là chủ đề mới thì bỏ qua ngữ cảnh.\n')
        loi_nhac = LOI_NHAC.format(ban_do=ai.cai_dat().get("ban_do") or BAN_DO_MAC_DINH, nam_hoc=nam_hoc,
                                   luoc_do=luoc_do(nam_hoc), cau=cau.replace('"', "'"), ngu_canh=ngu_canh)
        try:
            van_ban, tt = ai.goi(loi_nhac, phu=os.environ.get("KHO_MO_HINH_PHU_DU_LIEU"))
            j = ai.lay_json(van_ban)
        except ai.LoiAI as e:
            return {"trang_thai": "ai_ban", "nam_hoc": nam_hoc, "loi": str(e)}
        mo_hinh = tt.get("mo_hinh")
        if j.get("hoi_lai"):
            _ghi(cau, truoc, "hoi_lai", j["hoi_lai"], "", tt)
            return {"trang_thai": "hoi_lai", "nam_hoc": nam_hoc, "cau_tra_loi": str(j["hoi_lai"])[:400], "mo_hinh": mo_hinh}
        if not j.get("sql"):
            ly_do = str(j.get("khong_co") or j.get("ly_do") or "Dữ liệu trường chưa có thông tin này.")[:300]
            _ghi(cau, truoc, "khong_co", ly_do, "", tt)
            return {"trang_thai": "ve_kho" if j.get("ve_kho") else "khong_co", "nam_hoc": nam_hoc,
                    "cau_tra_loi": ly_do, "mo_hinh": mo_hinh}
        sql, mau, ghi_chu = str(j["sql"]), str(j.get("mau", "")), str(j.get("ghi_chu") or "")[:300]
    try:
        sql = kiem_sql(sql, nam_hoc)
        cot, hang = chay_sql(sql)
        # tháng/năm sinh lưu 'YYYY-MM', hiện cho người đọc thành 'MM/YYYY'
        hang = [tuple(f"{v[5:]}/{v[:4]}" if isinstance(v, str) and re.fullmatch(r"(19|20)\d\d-\d\d", v) else v for v in h)
                for h in hang]
    except (ValueError, sqlite3.Error) as e:
        _ghi(cau, truoc, "loi_sql", str(e), sql, tt)
        return {"trang_thai": "loi_sql", "nam_hoc": nam_hoc, "ly_do": str(e)[:200], "sql": sql}
    mot_o = len(cot) == 1 and len(hang) == 1 and isinstance(hang[0][0], (int, float))
    so = hang[0][0] if mot_o else len(hang)
    bang = None
    if (len(hang) > 1 and not (len(cot) == 1 and "{ds}" in mau)) or (hang and len(cot) > 2):
        bang = {"tieu_de": cot, "hang": [[("" if v is None else str(v)) for v in h] for h in hang]}
    cau_tl = _dien(mau, cot, hang, so)
    if not luu:
        _luu(khoa, cau, nam_hoc, sql, mau, {"ghi_chu": ghi_chu}, mo_hinh)
    _ghi(cau, truoc, "xong", cau_tl, sql, tt)
    lan = dlt.tong_quan(nam_hoc)
    nguon = ", ".join(f"danh sách {dlt.TEN_BANG[b].lower()}" for b in dlt.BANG if f"dl_{b}" in sql and lan.get(b))
    return {"trang_thai": "xong", "nam_hoc": nam_hoc, "cau_tra_loi": cau_tl, "ghi_chu": ghi_chu, "bang_kq": bang,
            "sql": sql, "nguon": f"{nguon[:1].upper() + nguon[1:]} năm học {nam_hoc}" if nguon else f"Dữ liệu trường năm học {nam_hoc}",
            "cach": "da_luu" if luu else "ai", "mo_hinh": mo_hinh, "ms": round((time.perf_counter() - t0) * 1000)}


def _ghi(cau, truoc, kq, tl, sql, tt):
    """In ra nhật ký máy chủ (docker logs) để kiểm tra Bé Mây trả lời gì. Không có tên học sinh trên máy chủ."""
    print("[be-may] " + json.dumps({"cau": cau, "truoc": truoc, "kq": kq, "tl": tl[:500], "sql": sql[:600],
                                    "mo_hinh": tt.get("mo_hinh"), "ms": tt.get("ms"),
                                    "token": [tt.get("token_vao"), tt.get("token_ra")]}, ensure_ascii=False), flush=True)


# Bộ câu hỏi thử (13/12, anh duyệt 18 câu). Không có tên người; đáp án đúng giữ ngoài mã nguồn (repo công khai).
# Mỗi phần tử là một cuộc hỏi; câu thứ hai trở đi là hỏi nối tiếp.
BO_THU = [
    ["Trường có bao nhiêu giáo viên?"],
    ["Có bao nhiêu giáo viên nữ là người dân tộc thiểu số?"],
    ["Khối 3 có bao nhiêu lớp?"],
    ["Có bao nhiêu lớp học bán trú?"],
    ["Toàn trường có bao nhiêu học sinh nữ?"],
    ["Hiệu trưởng tên gì?"],
    ["Ai là giáo viên chủ nhiệm lớp 4/3?"],
    ["Kể tên các giáo viên dạy Tiếng Anh."],
    ["Các phó hiệu trưởng sinh năm nào?"],
    ["Lớp 2/1 có bao nhiêu em nữ, giáo viên chủ nhiệm là ai?"],
    ["Có bao nhiêu giáo viên hợp đồng có trình độ đại học?"],
    ["Số học sinh dân tộc thiểu số của từng khối."],
    ["Giáo viên nhiều tuổi nhất là ai, sinh tháng năm nào?"],
    ["Có bao nhiêu giáo viên nam?", "Tên gì?"],
    ["Lớp 5/2 có bao nhiêu em?", "Còn lớp 5/3?"],
    ["Có bao nhiêu người?"],
    ["Lớp đông nhất?"],
    ["Có bao nhiêu em ở Phường Tân Hòa?"],
    ["Có bao nhiêu tổ trưởng chuyên môn là nam?"],
    ["Có bao nhiêu lớp học ngoại ngữ 1?"],
]


def chay_bo_thu() -> list[dict]:
    """Chạy bộ câu hỏi thử (luôn hỏi AI lại, không dùng câu đã lưu), in từng kết quả ra nhật ký máy chủ."""
    nam_hoc = (dlt.cac_nam_hoc() or [""])[0]
    with ket_noi() as c:
        for cuoc in BO_THU:
            c.execute("DELETE FROM hoi_sql WHERE cau IN (%s)" % ",".join("?" * len(cuoc)), cuoc)
    ra = []
    for cuoc in BO_THU:
        truoc = truoc_sql = ""
        for cau in cuoc:
            t0 = time.perf_counter()
            kq = tra_loi(cau, nam_hoc, truoc, truoc_sql)
            tl = kq.get("cau_tra_loi") or kq.get("ly_do") or kq.get("loi") or kq["trang_thai"]
            if kq.get("bang_kq"):
                tl += " | " + "; ".join(", ".join(h) for h in kq["bang_kq"]["hang"][:40])
            if kq.get("ghi_chu"):
                tl += " (" + kq["ghi_chu"] + ")"
            ra.append({"cau": (f"↳ {cau}" if truoc else cau), "tl": tl, "giay": round(time.perf_counter() - t0, 1)})
            print("[bo-thu] " + json.dumps({"cau": cau, "truoc": truoc, "tl": tl, "sql": kq.get("sql", "")}, ensure_ascii=False), flush=True)
            truoc = cau + (f" [Bé Mây hỏi lại: {kq['cau_tra_loi']}]" if kq["trang_thai"] == "hoi_lai" else "")
            truoc_sql = kq.get("sql", "")
    return ra
