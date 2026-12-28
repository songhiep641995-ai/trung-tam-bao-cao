"""GĐ11.3 – Sổ sự kiện: AI đọc hiểu hồ sơ trong kho, ghi nhớ từng con số kèm câu gốc và nguồn.

Nguyên tắc: CHƯƠNG TRÌNH đọc số, AI chỉ hiểu và chọn.
  1. Chương trình cắt chữ của hồ sơ thành câu, chỉ giữ câu có con số (bỏ câu chỉ có ngày tháng, số hiệu, năm học).
  2. AI (Claude Haiku) đọc các câu đó, chỉ ra con số nào là số liệu (số sách, lượt mượn, tỉ lệ...), đặt tên + chủ đề.
  3. Chương trình kiểm: con số AI đưa ra phải có NGUYÊN VĂN trong đúng câu đó. Không có thì bỏ ("số AI ghi sai đã bỏ").
     Số giữ đúng như bản gốc (1.318, 92,35%), không làm tròn, không đổi dạng.
  4. Ô số trong Excel có tên hàng + tên cột: chương trình ghi thẳng (không cần AI).
Hai hồ sơ ghi hai số khác nhau cho cùng một việc cùng năm học → "Cần xem lại" (tô vàng) tới khi BGH/quản trị chọn.

Chi phí: chỉ chạy khi quản trị bấm "Bắt đầu đọc" sau khi xem báo giá (trang Sổ sự kiện, thẻ Con số).
Đã bật thì hồ sơ mới nạp xong cũng tự được đọc; bấm "Tạm dừng" để tắt.

Bảng (kho.db): su_kien (mỗi con số một dòng), doc_hieu (mỗi hồ sơ một dòng: chờ/đang/xong/lỗi, token, tiền).
"""
import json
import re
import threading
import time
import traceback

from . import ai, csdl, the_thuc
from .chu import bo_dau

# Giá Claude Haiku 5.5 (USD cho 1 triệu token) – xem trang giá Anthropic; đổi ở đây nếu giá đổi
GIA_VAO, GIA_RA = 0.10, 0.50
CAU_MOT_LAN = 40            # số câu gửi AI mỗi lần gọi
CAU_TOI_DA = 240            # mỗi hồ sơ tối đa (hồ sơ quá dài: lấy phần đầu, ghi chú lại)
O_TOI_DA = 300              # ô Excel tối đa mỗi hồ sơ

SCHEMA = """
CREATE TABLE IF NOT EXISTS su_kien (
    id INTEGER PRIMARY KEY,
    ho_so_id INTEGER NOT NULL,
    chu_de TEXT, ten TEXT NOT NULL,
    gia_tri TEXT NOT NULL,             -- đúng như trong hồ sơ
    don_vi TEXT,
    nam_hoc TEXT,
    trang INTEGER,
    cau_goc TEXT,                      -- câu chứa con số (hoặc "Trang tính!F8" với ô Excel)
    nguon TEXT NOT NULL,               -- van_ban | o_bang
    o_ref TEXT,
    khoa TEXT,                         -- chủ đề + tên + năm học (bỏ dấu) để so hai hồ sơ
    trang_thai TEXT NOT NULL DEFAULT 'ai_doc',   -- ai_doc | xac_nhan | bo
    gia_tri_sua TEXT, nguoi TEXT, luc REAL
);
CREATE INDEX IF NOT EXISTS su_kien_ho_so ON su_kien(ho_so_id);
CREATE INDEX IF NOT EXISTS su_kien_khoa ON su_kien(khoa);
CREATE TABLE IF NOT EXISTS doc_hieu (
    ho_so_id INTEGER PRIMARY KEY,
    trang_thai TEXT NOT NULL,          -- cho | dang | xong | loi
    so_su_kien INTEGER, so_bo INTEGER, so_cau INTEGER,
    token_vao INTEGER, token_ra INTEGER, usd REAL, mo_hinh TEXT,
    luc REAL, loi TEXT
);
"""

TRANG_THAI = {"dang_doc": None}
_KHOA = threading.Lock()


def khoi_tao():
    with csdl.ket_noi() as c:
        c.executescript(SCHEMA)
        # hồ sơ đã có trong kho trước GĐ11.3: xếp vào hàng chờ đọc (chưa đọc tới khi quản trị bấm bắt đầu)
        c.execute("INSERT OR IGNORE INTO doc_hieu (ho_so_id, trang_thai, luc) "
                  "SELECT id, 'cho', ? FROM ho_so WHERE trang_thai='xong'", (time.time(),))
        c.execute("UPDATE doc_hieu SET trang_thai='cho' WHERE trang_thai='dang'")


def dang_bat() -> bool:
    return bool(ai.cai_dat().get("doc_hieu_bat"))


def xep_hang(ho_so_id: int, xoa_cu: bool = False):
    """Hồ sơ vừa nạp xong (hoặc "Cho AI đọc lại"): vào hàng chờ đọc. Số người đã xác nhận được giữ lại."""
    with csdl.ket_noi() as c:
        if xoa_cu:
            c.execute("DELETE FROM su_kien WHERE ho_so_id=? AND trang_thai != 'xac_nhan'", (ho_so_id,))
        c.execute("INSERT INTO doc_hieu (ho_so_id, trang_thai, luc) VALUES (?, 'cho', ?) "
                  "ON CONFLICT(ho_so_id) DO UPDATE SET trang_thai='cho', loi=NULL, luc=excluded.luc", (ho_so_id, time.time()))


# ---------- 1. Chương trình cắt câu có số ----------

_BO = [re.compile(p, re.I) for p in (
    r"ngày\s+\d{1,2}\s+tháng\s+\d{1,2}(\s+năm\s+\d{4})?", r"\b\d{1,2}\s*/\s*\d{1,2}\s*/\s*\d{2,4}\b",
    r"\b\d{1,2}\s*/\s*\d{4}\b", r"năm\s*học\s*\d{4}\s*[-–]\s*\d{4}", r"\b\d{4}\s*[-–]\s*\d{4}\b",
    r"\b\d{1,5}\s*/\s*[A-ZĐ][A-ZĐa-zđ]*(-[A-ZĐ0-9a-zđ]+)*", r"(tháng|năm)\s+\d{1,4}", r"\b0\d{8,10}\b",
    r"\b(Điều|Khoản|Mục|Phần|Chương|lớp)\s+\d+[a-z]?\b", r"\b[1-5]\s*/\s*\d{1,2}\b", r"\b\d{1,2}\s*(giờ|h)\s*\d{0,2}\b",
    r"^\s*\d{1,2}[.)]\s")]
_CO_SO = re.compile(r"\d")


def con_so_khac_ngay(cau: str) -> bool:
    s = cau
    for p in _BO:
        s = p.sub(" ", s)
    return bool(_CO_SO.search(s))


def cat_cau(chu: str) -> list[str]:
    """Cắt theo dấu câu + khoảng trắng hoặc xuống dòng; không cắt giữa 1.318 hay 92,35."""
    phan = re.split(r"(?<=[.!?;])\s+(?=[A-ZĐÀ-Ỹ\"“(-])|\n+|(?<=:)\s*\n", chu or "")
    return [re.sub(r"\s+", " ", p).strip() for p in phan if p and p.strip()]


def cau_co_so(ho_so_id: int) -> list[tuple[int | None, str]]:
    with csdl.ket_noi() as c:
        doan = c.execute("SELECT trang, noi_dung FROM doan WHERE ho_so_id=? ORDER BY thu_tu", (ho_so_id,)).fetchall()
    ra, da_co = [], set()
    for trang, nd in doan:
        for cau in cat_cau(nd):
            if 12 <= len(cau) <= 600 and con_so_khac_ngay(cau) and cau not in da_co:
                da_co.add(cau)
                ra.append((trang, cau))
    return ra


def so_trong_cau(so: str, cau: str) -> int:
    """Vị trí con số (nguyên văn) trong câu, -1 nếu không có. Không nhận '318' nằm trong '1.318'."""
    so = (so or "").strip()
    if not so or not _CO_SO.search(so):
        return -1
    m = re.search(rf"(?<![\d.,]){re.escape(so)}(?![\d]|[.,]\d)", cau)
    return m.start() if m else -1


def _khoa(chu_de, ten, nam_hoc) -> str:
    return "|".join(re.sub(r"\s+", " ", bo_dau(x or "").lower()).strip() for x in (chu_de, ten, nam_hoc))


# ---------- 2. AI chọn, chương trình kiểm ----------

LOI_NHAC = the_thuc.CHO_AI + """

Bạn giúp trường tiểu học ghi nhớ SỐ LIỆU trong hồ sơ: «{ten}» (năm học {nam_hoc}).
Dưới đây là các câu có con số, mỗi câu một dòng có số thứ tự.
Với mỗi con số là SỐ LIỆU (số lượng, số lượt, tỉ lệ %, số tiền, điểm trung bình...), trả về một mục.
KHÔNG lấy: ngày tháng, năm, năm học, số hiệu văn bản, số điện thoại, số thứ tự mục, tên lớp (3A, 5/2), giờ.
"so": chép Y NGUYÊN con số như trong câu (giữ dấu chấm, phẩy, %, không tính toán, không đổi dạng).
"chu_de": lĩnh vực ngắn (Thư viện, Học sinh, Giáo viên, Thi đua, Tài chính, Cơ sở vật chất, Y tế, Bán trú, Hoạt động...).
"ten": tên ngắn gọn, dễ hiểu của con số (vd "Số sách giáo khoa", "Lượt mượn sách", "Tỉ lệ HS hoàn thành chương trình").
"don_vi": đơn vị đi kèm (cuốn, lượt, học sinh, %, đồng...) hoặc "".
Số La Mã (I, II, III, IV...) chỉ hạng giải, phần, đợt, học kỳ: ghi đúng La Mã trong "ten" (vd "Số giải II", "Số giải III").
Câu lấy từ bản quét nên có thể còn chữ đọc nhầm số La Mã: "H" là II, "IH"/"Ill"/"lll" là III (vd "giải H" = giải II).
Chỉ trả JSON, không giải thích: {{"su_kien": [{{"c": <số thứ tự câu>, "so": "...", "chu_de": "...", "ten": "...", "don_vi": "..."}}]}}

{cau}"""


def doc_mot(ho_so_id: int) -> dict:
    h = csdl.lay(ho_so_id)
    if not h or h["trang_thai"] != "xong":
        raise ValueError("Hồ sơ chưa nạp xong")
    ds = cau_co_so(ho_so_id)[:CAU_TOI_DA]
    moi, so_bo, vao, ra, mo_hinh = [], 0, 0, 0, None
    for i in range(0, len(ds), CAU_MOT_LAN):
        lo = ds[i:i + CAU_MOT_LAN]
        loi_nhac = LOI_NHAC.format(ten=h["ten_hien_thi"] or h["ten_goc"], nam_hoc=h["nam_hoc"] or "chưa rõ",
                                   cau="\n".join(f"{k}. {cau}" for k, (_, cau) in enumerate(lo, 1)))
        van_ban, tt = ai.goi(loi_nhac, toi_da=4000)
        vao += tt.get("token_vao") or 0
        ra += tt.get("token_ra") or 0
        mo_hinh = tt.get("mo_hinh")
        for m in ai.lay_json(van_ban).get("su_kien", []) or []:
            try:
                k = int(m.get("c"))
                trang, cau = lo[k - 1]
            except (TypeError, ValueError, IndexError):
                so_bo += 1
                continue
            so = str(m.get("so", "")).strip()
            if so_trong_cau(so, cau) < 0 or not str(m.get("ten", "")).strip():
                so_bo += 1          # AI đưa số không có nguyên văn trong câu: bỏ
                continue
            moi.append((ho_so_id, str(m.get("chu_de") or "Chung")[:60], str(m["ten"])[:120], so[:40],
                        str(m.get("don_vi") or "")[:20], h["nam_hoc"], trang, cau[:600], "van_ban", None))
    # Ô Excel có tên hàng + tên cột: chương trình ghi thẳng
    with csdl.ket_noi() as c:
        for o in c.execute("SELECT * FROM o_bang WHERE ho_so_id=? AND tieu_de_hang IS NOT NULL AND tieu_de_hang != '' "
                           "AND tieu_de_cot IS NOT NULL AND tieu_de_cot != '' LIMIT ?", (ho_so_id, O_TOI_DA)):
            if not _CO_SO.search(o["gia_tri"] or ""):
                continue
            ref = f"{o['trang_tinh']}!{o['cot']}{o['hang']}"
            moi.append((ho_so_id, o["trang_tinh"][:60], f"{o['tieu_de_hang']} · {o['tieu_de_cot']}"[:120],
                        o["gia_tri"][:40], "", h["nam_hoc"], None, f"Trang tính “{o['trang_tinh']}”, ô {o['cot']}{o['hang']}",
                        "o_bang", ref))
    usd = (vao * GIA_VAO + ra * GIA_RA) / 1e6 if (mo_hinh or "").startswith("claude") else 0.0
    with csdl.ket_noi() as c:
        c.execute("DELETE FROM su_kien WHERE ho_so_id=? AND trang_thai != 'xac_nhan'", (ho_so_id,))
        giu = {(r["gia_tri"], r["cau_goc"]) for r in c.execute(
            "SELECT gia_tri, cau_goc FROM su_kien WHERE ho_so_id=?", (ho_so_id,))}
        for x in moi:
            if (x[3], x[7]) in giu:
                continue
            c.execute("INSERT INTO su_kien (ho_so_id, chu_de, ten, gia_tri, don_vi, nam_hoc, trang, cau_goc, nguon, o_ref, "
                      "khoa, luc) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (*x, _khoa(x[1], x[2], x[5]), time.time()))
        c.execute("INSERT OR IGNORE INTO doc_hieu (ho_so_id, trang_thai, luc) VALUES (?, 'dang', ?)", (ho_so_id, time.time()))
        c.execute("UPDATE doc_hieu SET trang_thai='xong', so_su_kien=?, so_bo=?, so_cau=?, token_vao=?, token_ra=?, "
                  "usd=?, mo_hinh=?, luc=?, loi=NULL WHERE ho_so_id=?",
                  (len(moi), so_bo, len(ds), vao, ra, usd, mo_hinh, time.time(), ho_so_id))
    print(f"[doc-hieu] xong hồ sơ {ho_so_id}: {len(ds)} câu có số, {len(moi)} sự kiện, bỏ {so_bo} số sai, "
          f"{vao}+{ra} token, {usd:.4f} USD ({mo_hinh or 'không gọi AI'})", flush=True)
    return {"so_su_kien": len(moi), "so_bo": so_bo, "usd": usd}


def _vong_lap():
    while True:
        try:
            if not dang_bat() or not ai.co_ai():
                time.sleep(5)
                continue
            with csdl.ket_noi() as c:
                r = c.execute("SELECT d.ho_so_id, h.ten_hien_thi, h.ten_goc FROM doc_hieu d JOIN ho_so h ON h.id=d.ho_so_id "
                              "WHERE d.trang_thai='cho' AND h.trang_thai='xong' ORDER BY d.luc LIMIT 1").fetchone()
                if r:
                    c.execute("UPDATE doc_hieu SET trang_thai='dang' WHERE ho_so_id=?", (r["ho_so_id"],))
            if not r:
                time.sleep(3)
                continue
            TRANG_THAI["dang_doc"] = r["ten_hien_thi"] or r["ten_goc"]
            print(f"[doc-hieu] bắt đầu đọc hồ sơ {r['ho_so_id']}", flush=True)
            try:
                doc_mot(r["ho_so_id"])
            except Exception as e:
                traceback.print_exc()
                with csdl.ket_noi() as c:
                    c.execute("UPDATE doc_hieu SET trang_thai='loi', loi=?, luc=? WHERE ho_so_id=?",
                              (f"{type(e).__name__}: {e}"[:300], time.time(), r["ho_so_id"]))
                if isinstance(e, ai.LoiAI):
                    time.sleep(20)      # AI bận: nghỉ rồi đọc hồ sơ sau
            finally:
                TRANG_THAI["dang_doc"] = None
        except Exception:
            traceback.print_exc()
            time.sleep(10)


def khoi_dong():
    khoi_tao()
    threading.Thread(target=_vong_lap, daemon=True, name="doc-hieu").start()


# ---------- báo giá, trang web ----------

def uoc_tinh(ids) -> dict:
    """Đếm câu có số, lần gọi, token, tiền cho các hồ sơ (chỉ chương trình đếm, không gọi AI)."""
    so_cau = so_ky_tu = lan_goi = 0
    for i in ids:
        cs = cau_co_so(i)[:CAU_TOI_DA]
        so_cau += len(cs)
        so_ky_tu += sum(len(x[1]) for x in cs)
        lan_goi += -(-len(cs) // CAU_MOT_LAN)
    vao = int(so_ky_tu / 2.5 + lan_goi * 1000)         # tiếng Việt ~2,5 ký tự/token + lời dặn mỗi lần gọi (kể cả phần thể thức)
    ra = int(so_cau * 45 + lan_goi * 300)               # ~45 token mỗi câu có số + phần suy nghĩ ngắn
    usd = (vao * GIA_VAO + ra * GIA_RA) / 1e6
    return {"so_cau": so_cau, "lan_goi": lan_goi, "token_vao": vao, "token_ra": ra, "usd": usd, "usd_cao": usd * 2}


def bao_gia() -> dict:
    """Ước tính tiền đọc các hồ sơ đang chờ, chỉ bằng chương trình (không gọi AI)."""
    with csdl.ket_noi() as c:
        cho = [r[0] for r in c.execute("SELECT d.ho_so_id FROM doc_hieu d JOIN ho_so h ON h.id=d.ho_so_id "
                                       "WHERE d.trang_thai IN ('cho','loi') AND h.trang_thai='xong'")]
        da = c.execute("SELECT COUNT(*), COALESCE(SUM(usd),0), COALESCE(SUM(token_vao),0), COALESCE(SUM(token_ra),0) "
                       "FROM doc_hieu WHERE trang_thai='xong'").fetchone()
    u = uoc_tinh(cho)
    return {"ho_so": len(cho), **u, "da_doc": da[0], "da_tieu": da[1], "nao": ai.mo_ta_nao(),
            "co_claude": ai.dung_claude()}


def bat(co: bool):
    ai.luu_cai_dat(doc_hieu_bat=bool(co))


def tong_quan() -> dict:
    with csdl.ket_noi() as c:
        sk = c.execute("SELECT COUNT(*), COUNT(DISTINCT ho_so_id) FROM su_kien WHERE trang_thai != 'bo'").fetchone()
        dh = {r[0]: r[1] for r in c.execute("SELECT d.trang_thai, COUNT(*) FROM doc_hieu d JOIN ho_so h ON h.id=d.ho_so_id "
                                           "WHERE h.trang_thai='xong' GROUP BY d.trang_thai")}
        bo = c.execute("SELECT COALESCE(SUM(so_bo),0), COALESCE(SUM(usd),0) FROM doc_hieu").fetchone()
        luc_xong = c.execute("SELECT MAX(luc) FROM doc_hieu WHERE trang_thai='xong'").fetchone()[0]
        mau = _mau_thuan(c)
    tong = sum(dh.values())
    return {"su_kien": sk[0], "ho_so": sk[1], "cho": dh.get("cho", 0) + dh.get("dang", 0), "loi": dh.get("loi", 0),
            "xong": dh.get("xong", 0), "tong": tong, "so_bo": bo[0], "da_tieu": bo[1], "mau_thuan": len(mau),
            "ho_so_mau_thuan": len({h for k in mau.values() for h in k["ho_so"]}),
            "bat": dang_bat(), "dang_doc": TRANG_THAI["dang_doc"], "luc_xong": luc_xong}


def _gia_tri(r) -> str:
    return r["gia_tri_sua"] or r["gia_tri"]


def _mau_thuan(c) -> dict:
    """{khoa: {gia_tri: [...], ho_so: {...}}} các nhóm cùng việc cùng năm học mà hai hồ sơ ghi hai số khác nhau,
    chưa có số nào được xác nhận."""
    nhom = {}
    for r in c.execute("SELECT khoa, ho_so_id, gia_tri, gia_tri_sua, trang_thai FROM su_kien WHERE trang_thai != 'bo'"):
        n = nhom.setdefault(r["khoa"], {"gia_tri": set(), "ho_so": set(), "xac_nhan": False})
        n["gia_tri"].add(_gia_tri(r))
        n["ho_so"].add(r["ho_so_id"])
        n["xac_nhan"] |= r["trang_thai"] == "xac_nhan"
    return {k: n for k, n in nhom.items() if len(n["gia_tri"]) > 1 and len(n["ho_so"]) > 1 and not n["xac_nhan"]}


def danh_sach(tim="", nam_hoc="", chu_de="", trang_thai="", ho_so_id=None, trang_so=1, mot_trang=25):
    with csdl.ket_noi() as c:
        mau = _mau_thuan(c)
        dk, ts = ["s.trang_thai != 'bo'"], []
        if ho_so_id:
            dk.append("s.ho_so_id=?"); ts.append(ho_so_id)
        if nam_hoc:
            dk.append("s.nam_hoc=?"); ts.append(nam_hoc)
        if chu_de:
            dk.append("s.chu_de=?"); ts.append(chu_de)
        if trang_thai == "xac_nhan":
            dk.append("s.trang_thai='xac_nhan'")
        elif trang_thai in ("van_ban", "o_bang"):
            dk.append("s.nguon=?"); ts.append(trang_thai)
        hang = [dict(r) for r in c.execute(
            f"SELECT s.*, h.so_hieu, h.ten_hien_thi, h.ten_goc FROM su_kien s JOIN ho_so h ON h.id=s.ho_so_id "
            f"WHERE {' AND '.join(dk)} ORDER BY s.khoa IN ({','.join('?' * len(mau)) or 'NULL'}) DESC, s.chu_de, s.ten, s.id",
            (*ts, *mau.keys()))]
    if tim:
        kd = bo_dau(tim).lower()
        hang = [r for r in hang if kd in bo_dau(f"{r['chu_de']} {r['ten']} {r['cau_goc']} {r['gia_tri']}").lower()]
    for r in hang:
        r["mau_thuan"] = r["khoa"] in mau
        r["gia_tri_khac"] = sorted(mau[r["khoa"]]["gia_tri"] - {_gia_tri(r)}) if r["mau_thuan"] else []
        r["vi_tri"] = so_trong_cau(r["gia_tri"], r["cau_goc"] or "") if r["nguon"] == "van_ban" else -1
    if trang_thai == "can_xem":
        hang = [r for r in hang if r["mau_thuan"]]
    tong = len(hang)
    return hang[(trang_so - 1) * mot_trang: trang_so * mot_trang], tong


def cac_chu_de() -> list[str]:
    with csdl.ket_noi() as c:
        return [r[0] for r in c.execute("SELECT DISTINCT chu_de FROM su_kien WHERE trang_thai != 'bo' ORDER BY chu_de")]


def cac_nam_hoc() -> list[str]:
    with csdl.ket_noi() as c:
        return [r[0] for r in c.execute("SELECT DISTINCT nam_hoc FROM su_kien WHERE nam_hoc IS NOT NULL ORDER BY nam_hoc DESC")]


def cua_ho_so(ho_so_id: int) -> tuple[list[dict], dict | None]:
    ds, _ = danh_sach(ho_so_id=ho_so_id, mot_trang=10000)
    with csdl.ket_noi() as c:
        d = c.execute("SELECT * FROM doc_hieu WHERE ho_so_id=?", (ho_so_id,)).fetchone()
        if d and d["trang_thai"] == "cho":
            d = dict(d)
            d["thu_tu"] = 1 + c.execute("SELECT COUNT(*) FROM doc_hieu x JOIN ho_so h ON h.id=x.ho_so_id WHERE "
                                        "x.trang_thai='cho' AND h.trang_thai='xong' AND x.luc < ?", (d["luc"] or 0,)).fetchone()[0]
    if not d:
        return ds, None
    d = dict(d)
    d["bat"] = dang_bat()
    if d["trang_thai"] in ("cho", "loi"):
        d["uoc"] = uoc_tinh([ho_so_id])
    return ds, d


def quyet(su_kien_id: int, chon: str, nguoi: str, gia_tri: str = "") -> tuple[int, str]:
    """Đúng / Sửa / Bỏ một con số. Trả (ho_so_id, lời báo)."""
    with csdl.ket_noi() as c:
        r = c.execute("SELECT * FROM su_kien WHERE id=?", (su_kien_id,)).fetchone()
        if not r:
            raise ValueError("Không có sự kiện này")
        if chon == "dung":
            c.execute("UPDATE su_kien SET trang_thai='xac_nhan', nguoi=?, luc=? WHERE id=?", (nguoi, time.time(), su_kien_id))
            bao = "Đã xác nhận con số."
        elif chon == "sua":
            gia_tri = (gia_tri or "").strip()[:40]
            if not _CO_SO.search(gia_tri):
                raise ValueError("Giá trị sửa phải có chữ số.")
            c.execute("UPDATE su_kien SET gia_tri_sua=?, trang_thai='xac_nhan', nguoi=?, luc=? WHERE id=?",
                      (None if gia_tri == r["gia_tri"] else gia_tri, nguoi, time.time(), su_kien_id))
            bao = "Đã sửa và xác nhận con số."
        elif chon == "bo":
            c.execute("UPDATE su_kien SET trang_thai='bo', nguoi=?, luc=? WHERE id=?", (nguoi, time.time(), su_kien_id))
            bao = "Đã bỏ con số này."
        else:
            raise ValueError("Lựa chọn không hợp lệ")
    return r["ho_so_id"], bao
