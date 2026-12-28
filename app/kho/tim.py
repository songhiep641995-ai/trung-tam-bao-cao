"""Hỏi kho bằng lời, CHƯA dùng AI (GĐ4).

Người dùng gõ tự nhiên: "Báo cáo sơ kết thư viện 2025-2026", "460/KH-ĐĐ", "kế hoạch ngày sách".
Chương trình:
  1. Tách câu hỏi: số hiệu, năm học, loại văn bản, các từ khóa (bỏ dấu, bỏ từ thừa như "cho tôi", "tìm").
  2. Lấy ứng viên bằng chỉ mục FTS5 (tên hồ sơ + nội dung), chỉ trong các hồ sơ người hỏi được xem.
  3. Chấm điểm từng ứng viên, xếp 5 hồ sơ đầu.
  4. Kết luận: "co" (chắc chắn có), "gan_giong" (có hồ sơ gần giống, chưa chắc đúng), "khong" (không có).
Không có ứng viên nào thì trả lời "không có" ngay, không cần AI. GĐ5: Gemma xác nhận sau, xem hoi.py.
"""
import math
import re
import time

from . import csdl
from .chu import bo_dau
from .dat_ten import LOAI_VAN_BAN

# Từ thừa trong câu hỏi, không dùng để tìm
TU_THUA = set("""cho toi tim kiem xem lay hoi co khong ko k nao gi la cua ve trong cac nhung mot nay do
the duoc can muon xin giup minh voi o va hay hoac file tep""".split())
CUM_THUA = re.compile(r"(?<![a-z])(ho so|nam hoc|van ban|tai lieu|cho toi|co khong)(?![a-z])")

# Loại văn bản người dùng hay gõ (bỏ dấu) -> mã loại
LOAI_THEO_TU = {bo_dau(ten): ma for ten, ma in LOAI_VAN_BAN.items()}
for _tu in ("hop dong", "du an"):       # hay là chủ đề của văn bản khác ("báo cáo hợp đồng", "kế hoạch dự án"), không lọc theo loại
    del LOAI_THEO_TU[_tu]
LOAI_THEO_TU.update({"bc": "BC", "kh": "KH", "qd": "QĐ", "tb": "TB", "bb": "BB", "cv": "CV"})
TEN_LOAI = {}
for _ten, _ma in LOAI_VAN_BAN.items():
    TEN_LOAI.setdefault(_ma, _ten[:1] + _ten[1:].lower())

RE_SO_HIEU = re.compile(r"(\d{1,5})\s*/\s*([A-Za-zĐđ]{1,8}(?:\s*-\s*[A-Za-zĐđ0-9]{1,15}){0,3})")
RE_SO_DAU = re.compile(r"^\s*(?:so\s*)?(\d{1,5})\s*$")
RE_NAM_HOC = re.compile(r"(20\d\d)\s*[-–/_ ]\s*(20\d\d)")
RE_NAM_HOC_NGAN = re.compile(r"(20\d\d)\s*[-–/]\s*(\d\d)(?!\d)")   # 2025-26


def phan_tich(cau: str) -> dict:
    """Tách câu hỏi thành số hiệu, năm học, loại và từ khóa (đã bỏ dấu)."""
    kq = {"so_hieu": None, "so": None, "nam_hoc": None, "loai": None, "tu": []}
    con = cau or ""
    m = RE_SO_HIEU.search(con)
    if m:
        kq["so_hieu"] = bo_dau(re.sub(r"\s+", "", m.group(0)))
        kq["so"] = m.group(1)
        con = con[:m.start()] + " " + con[m.end():]
    m = RE_NAM_HOC.search(con)
    if m and int(m.group(2)) == int(m.group(1)) + 1:
        kq["nam_hoc"] = f"{m.group(1)}-{m.group(2)}"
        con = con[:m.start()] + " " + con[m.end():]
    else:
        m = RE_NAM_HOC_NGAN.search(con)
        if m and int(m.group(2)) == (int(m.group(1)) + 1) % 100:
            kq["nam_hoc"] = f"{m.group(1)}-{int(m.group(1)) + 1}"
            con = con[:m.start()] + " " + con[m.end():]
    khong_dau = bo_dau(con)
    if not kq["so"]:
        m = RE_SO_DAU.match(khong_dau)
        if m:
            kq["so"] = m.group(1)
    for ten in sorted(LOAI_THEO_TU, key=len, reverse=True):
        if re.search(rf"(?<![a-z]){re.escape(ten)}(?![a-z])", khong_dau):
            kq["loai"] = LOAI_THEO_TU[ten]
            # "báo cáo"/"kế hoạch" vẫn giữ làm từ khóa, vì nó cũng nằm trong tên hồ sơ
            break
    tu = [t for t in re.findall(r"[a-z0-9]+", CUM_THUA.sub(" ", khong_dau)) if t not in TU_THUA and not (t.isdigit() and len(t) > 3 and kq["nam_hoc"])]
    kq["tu"] = list(dict.fromkeys(tu))[:12]
    return kq


def _fts(tu: list[str]) -> str:
    return " OR ".join(f'"{t}"*' if len(t) > 2 else f'"{t}"' for t in tu)


def _co_tu(chu: str, t: str) -> bool:
    # số phải khớp cả số: "11" không khớp "112"
    duoi = r"(?![0-9])" if t.isdigit() else ""
    return re.search(rf"(?<![a-z0-9]){re.escape(t)}{duoi}", chu) is not None


def _duoc_xem(toi, h, xem_toan_kho: bool) -> bool:
    if xem_toan_kho or h["nguoi_nop"] == toi["id"]:
        return True
    return not h["an"] and h["pham_vi"] == "chung"


def _doan_khop(c, ho_so_id: int, tu: list[str]):
    """Đoạn nội dung khớp nhiều từ khóa nhất (để hiện chỗ khớp)."""
    if not tu:
        return None
    r = c.execute("SELECT d.noi_dung, d.trang FROM doan_tim t JOIN doan d ON d.id = t.rowid"
                  " WHERE doan_tim MATCH ? AND d.ho_so_id = ? ORDER BY bm25(doan_tim) LIMIT 1",
                  (_fts(tu), ho_so_id)).fetchone()
    return r


def mo_dau_ngan(c, h, toi_da: int = 380) -> str:
    """Vài câu đầu của phần nội dung (bỏ quốc hiệu, số, ngày, tiêu đề) để người hỏi biết hồ sơ nói gì."""
    doan = [r[0] for r in c.execute("SELECT noi_dung FROM doan WHERE ho_so_id=? ORDER BY thu_tu LIMIT 12", (h["id"],))]
    dong = [d.strip() for x in doan for d in x.split("\n") if d.strip()]
    dau = 0
    tieu = bo_dau(h["tieu_de"] or "").split()[:3]
    if tieu:
        for i, d in enumerate(dong[:40]):
            if all(t in bo_dau(d) for t in tieu):
                dau = i + 1
                break
    bo = re.compile(r"^(cong hoa|doc lap|ubnd|uy ban|truong|so[: ]|.*ngay \d+ thang|kinh gui|can cu)", re.I)
    kq = ""
    for d in dong[dau:]:
        if len(d) < 30 or bo.match(bo_dau(d)) or d.upper() == d:
            continue
        kq += (" " if kq else "") + d
        if len(kq) >= toi_da:
            break
    if not kq:
        kq = " ".join(dong)[:toi_da]
    return kq[:toi_da].rsplit(" ", 1)[0] + "…" if len(kq) > toi_da else kq


def to_sang(chu: str, tu: list[str], toi_da: int = 260, co_dau: dict | None = None):
    """Cắt quanh chỗ khớp đầu tiên và đánh dấu các từ khóa. Trả về danh sách (đoạn chữ, có_tô).
    co_dau: từ khóa không dấu -> các cách viết có dấu người dùng đã gõ ("thu" -> {"thư"}),
    để gõ "thư viện" thì không tô nhầm chữ "thử"; gõ không dấu thì tô mọi cách viết."""
    import unicodedata
    co_dau = co_dau or {}
    chu = unicodedata.normalize("NFC", re.sub(r"\s+", " ", chu or "").strip())
    goc = bo_dau(chu)
    if len(goc) != len(chu):          # hiếm: ký tự ghép lạ, bỏ qua tô sáng
        return [(chu[:toi_da], False)]
    vi_tri = []
    for t in tu:
        duoi = r"(?![0-9])" if t.isdigit() else r"[a-z0-9]*"     # số phải khớp cả số
        for m in re.finditer(rf"(?<![a-z0-9]){re.escape(t)}{duoi}", goc):
            dang = co_dau.get(t)
            if dang and chu[m.start():m.start() + len(t)].lower() not in dang:
                continue
            vi_tri.append((m.start(), m.end()))
    vi_tri.sort()
    bat_dau = max(0, vi_tri[0][0] - 60) if vi_tri else 0
    ket_thuc = min(len(chu), bat_dau + toi_da)
    phan, i = [], bat_dau
    if bat_dau > 0:
        phan.append(("…", False))
    for a, b in vi_tri:
        if a < i or a >= ket_thuc:
            continue
        phan += [(chu[i:a], False), (chu[a:b], True)]
        i = b
    phan.append((chu[i:ket_thuc] + ("…" if ket_thuc < len(chu) else ""), False))
    return [p for p in phan if p[0]]


def hoi(cau: str, toi, xem_toan_kho: bool, so_luong: int = 5, ghi_nhat_ky: bool = True) -> dict:
    t0 = time.perf_counter()
    pt = phan_tich(cau)
    tu = pt["tu"]
    import unicodedata
    co_dau: dict[str, set] = {}
    for w in re.findall(r"\w+", unicodedata.normalize("NFC", cau.lower())):
        if bo_dau(w) != w:
            co_dau.setdefault(bo_dau(w), set()).add(w)
    ung_vien: dict[int, dict] = {}
    with csdl.ket_noi() as c:
        ids = set()
        if tu:
            ids |= {r[0] for r in c.execute("SELECT rowid FROM ho_so_tim WHERE ho_so_tim MATCH ? LIMIT 300", (_fts(tu),))}
            ids |= {r[0] for r in c.execute(
                "SELECT DISTINCT d.ho_so_id FROM doan_tim t JOIN doan d ON d.id = t.rowid WHERE doan_tim MATCH ? LIMIT 2000",
                (_fts(tu),))}
        if pt["so"]:
            ids |= {r[0] for r in c.execute("SELECT id FROM ho_so WHERE so_hieu LIKE ?", (pt["so"] + "/%",))}
        if not tu and not pt["so"] and (pt["nam_hoc"] or pt["loai"]):
            dk, ts = [], []
            if pt["nam_hoc"]:
                dk.append("nam_hoc=?"); ts.append(pt["nam_hoc"])
            if pt["loai"]:
                dk.append("loai=?"); ts.append(pt["loai"])
            ids |= {r[0] for r in c.execute(f"SELECT id FROM ho_so WHERE {' AND '.join(dk)} LIMIT 300", ts)}

        # Từ hiếm (ít hồ sơ có) quan trọng hơn từ phổ biến như "báo", "cáo", "kế", "hoạch"
        tong_hs = c.execute("SELECT COUNT(*) FROM ho_so").fetchone()[0] or 1
        trong_so, hiem = {}, set()
        for t in tu:
            df = c.execute("SELECT COUNT(*) FROM ho_so_tim WHERE ho_so_tim MATCH ?", (_fts([t]),)).fetchone()[0]
            trong_so[t] = math.log(1 + tong_hs / (1 + df))
            if df <= max(3, tong_hs // 4):
                hiem.add(t)
        for i in ids:
            h = c.execute("SELECT * FROM ho_so WHERE id=?", (i,)).fetchone()
            if not h or not _duoc_xem(toi, h, xem_toan_kho):
                continue
            ten = csdl.chu_ten(h)
            ten_co_dau = unicodedata.normalize("NFC", " ".join(x for x in (h["so_hieu"], h["tieu_de"], h["ten_goc"]) if x).lower())
            tu_trong_ten = re.findall(r"\w+", ten_co_dau)

            def trong_ten(t):
                if not _co_tu(ten, t):
                    return False
                dang = co_dau.get(t)
                if not dang:
                    return True
                # gõ "thư" thì nhận "thư" và "thu" (tên viết không dấu), không nhận "thử"
                return any(bo_dau(w).startswith(t) and (w[:len(t)] in dang or w[:len(t)] == t) for w in tu_trong_ten)
            khop_ten = [t for t in tu if trong_ten(t)]
            khop_nd = []
            con_lai = [t for t in tu if t not in khop_ten]
            for t in con_lai:
                if c.execute("SELECT 1 FROM doan_tim x JOIN doan d ON d.id = x.rowid WHERE doan_tim MATCH ? AND d.ho_so_id=? LIMIT 1",
                             (_fts([t]), i)).fetchone():
                    khop_nd.append(t)
            tong_w = sum(trong_so.values()) or 1
            phu_ten = sum(trong_so[t] for t in khop_ten) / tong_w if tu else 0
            phu_tat_ca = sum(trong_so[t] for t in khop_ten + khop_nd) / tong_w if tu else 0
            diem = 60 * phu_ten + 25 * phu_tat_ca
            ly_do = []
            so_hieu_khop = False
            if pt["so_hieu"] and h["so_hieu"] and bo_dau(h["so_hieu"].replace(" ", "")) == pt["so_hieu"]:
                diem += 100; so_hieu_khop = True
            elif pt["so"] and h["so_hieu"] and h["so_hieu"].split("/")[0] == pt["so"]:
                diem += 40; so_hieu_khop = not pt["so_hieu"]
            elif pt["so_hieu"] or (pt["so"] and not tu):
                ly_do.append("số hiệu khác")
            nam_dung = True
            if pt["nam_hoc"]:
                if h["nam_hoc"] == pt["nam_hoc"]:
                    diem += 15
                else:
                    diem -= 30; nam_dung = False
                    ly_do.append(f"năm học {h['nam_hoc']}" if h["nam_hoc"] else "chưa rõ năm học")
            loai_dung = True
            if pt["loai"]:
                if h["loai"] == pt["loai"]:
                    diem += 10
                else:
                    diem -= 20; loai_dung = False
                    ly_do.append(TEN_LOAI.get(h["loai"], "loại khác").lower() if h["loai"] else "chưa rõ loại")
            thieu = [t for t in tu if t not in khop_ten]
            if tu and not khop_ten:
                ly_do.append("chỉ khớp trong nội dung")
            elif thieu:
                ly_do.append("tên không có “" + ", ".join(sorted(co_dau.get(t, {t}))[0] for t in thieu[:3]) + "”")
            # số (tháng, lớp, đợt...) mà người hỏi gõ thì tên hồ sơ phải có, nếu không thì chưa chắc
            so_thieu = any(t.isdigit() for t in thieu)
            thieu_hiem = [t for t in thieu if t in hiem and t not in khop_nd]
            du_diem = diem >= 30            # đủ giống để đưa vào danh sách (trước khi trừ điểm thiếu từ hiếm)
            diem -= 40 * len(thieu_hiem)    # thiếu từ hiếm thì xuống dưới, nhưng vẫn là "gần giống"
            chac = so_hieu_khop or (tu and phu_ten >= 0.75 and not so_thieu and not [t for t in thieu if t in hiem]
                                    and nam_dung and loai_dung) or \
                (not tu and (pt["nam_hoc"] or pt["loai"]) and nam_dung and loai_dung)
            if not du_diem and not so_hieu_khop:
                continue
            ung_vien[i] = {"h": h, "diem": diem, "chac": bool(chac), "ly_do": ly_do}

        xep = sorted(ung_vien.values(), key=lambda u: (-u["diem"], -u["h"]["nap_luc"]))[:so_luong]
        for u in xep:
            d = _doan_khop(c, u["h"]["id"], tu)
            u["khop"] = to_sang(d[0], tu, co_dau=co_dau) if d else None
            u["khop_trang"] = d[1] if d else None
            u["ten_to"] = to_sang(u["h"]["ten_hien_thi"] or u["h"]["ten_goc"], tu, 400, co_dau)
        if xep:
            xep[0]["mo_dau"] = mo_dau_ngan(c, xep[0]["h"])
            khop = "".join(t for t, _ in xep[0]["khop"] or [])
            if khop and bo_dau(xep[0]["mo_dau"][:60].rstrip("…")) in bo_dau(khop):
                xep[0]["khop"] = None          # chỗ khớp chính là đoạn mở đầu, khỏi hiện hai lần
        so_chac = sum(1 for u in xep if u["chac"])
        ket_luan = "khong" if not xep else ("co" if xep[0]["chac"] else "gan_giong")
        ms = round((time.perf_counter() - t0) * 1000)
        nk_id = None
        if ghi_nhat_ky:
            nk_id = c.execute(
                "INSERT INTO nhat_ky_hoi (luc, tk_id, ten, cau, ket_luan, so_ung_vien, ho_so_dau, ms) VALUES (?,?,?,?,?,?,?,?)",
                (time.time(), toi["id"], toi["ho_ten"], cau[:300], ket_luan, len(ung_vien), xep[0]["h"]["id"] if xep else None, ms)
            ).lastrowid
    return {"cau": cau, "nk_id": nk_id, "phan_tich": pt, "ket_luan": ket_luan, "ung_vien": xep, "so_chac": so_chac,
            "tong_ung_vien": len(ung_vien), "ms": ms}


def nhat_ky_hoi(n: int = 100):
    with csdl.ket_noi() as c:
        return c.execute("SELECT * FROM nhat_ky_hoi ORDER BY luc DESC LIMIT ?", (n,)).fetchall()
