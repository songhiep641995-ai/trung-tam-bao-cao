"""GĐ11.2 – Ghép tin ảnh trên website trường với kế hoạch trong kho (chương trình chấm điểm, không tốn tiền AI).

Điểm khớp (0–100%) của một cặp tin ↔ kế hoạch:
  - Tên: các chữ "đặc trưng" của tiêu đề kế hoạch (bỏ chữ chung như "kế hoạch", "tổ chức", "trường"...)
    có mặt trong tiêu đề + đoạn mở của tin. Chữ hiếm (ít kế hoạch/tin có) nặng ký hơn chữ phổ biến.
  - Thời gian: tin đăng sau ngày ký kế hoạch, trong vòng ~2,5 tháng là hợp nhất; đăng trước ngày ký thì trừ nhiều.
  - Tin ghi đúng số hiệu kế hoạch ("Thực hiện Kế hoạch số 432/KH-ĐĐ") thì coi như chắc chắn.
≥ 90% và hơn hẳn kế hoạch thứ hai: tự gắn. 45–90%: chờ quản trị/BGH xác nhận. Dưới 45%: "chưa tìm thấy kế hoạch".

Bảng ghep_anh (trong kho.db), mỗi tin ảnh một dòng:
  trang_thai  tu_dong | xac_nhan (người chọn) | cho (chờ xác nhận) | chua_thay | giu_cho (giữ ảnh, chờ kế hoạch nộp
              vào kho rồi tự ghép) | khong_can (tin không cần kế hoạch, vd tin chúc mừng)
  tu_choi     các kế hoạch người đã gỡ/bác cho tin này, không gợi ý lại
"""
import json
import math
import re
import time
from datetime import date

from . import csdl
from .chu import bo_dau

LOAI_KE_HOACH = ("KH", "CTr", "PA", "ĐA")
TU_GAN = 0.90
GOI_Y = 0.35         # từ đây: gợi ý cho quản trị chọn (không tự gắn)
CHU_CHUNG = set("""ke hoach to chuc truong tieu hoc dong da nam va cac cho cua tai ve viec thuc hien hoat tham gia
trien khai nhung mot so voi trong nha cong tac phuong tan hoa thanh pho ho chi minh tphcm cap hs gv
duoc da den tu theo nham len lan thu nay sau tren ngay thang chao mung giao duc hoc sinh""".split())
TT_GAN = ("tu_dong", "xac_nhan")

SCHEMA = """
CREATE TABLE IF NOT EXISTS ghep_anh (
    tin_id INTEGER PRIMARY KEY,
    ho_so_id INTEGER,
    diem REAL, ly_do TEXT,
    trang_thai TEXT NOT NULL,
    ung_vien TEXT,                    -- JSON [{id, diem, ly_do}] cho trạng thái "cho"
    tu_choi TEXT NOT NULL DEFAULT '[]',
    nguoi TEXT, luc REAL
);
CREATE INDEX IF NOT EXISTS ghep_anh_ho_so ON ghep_anh(ho_so_id);
"""


def khoi_tao():
    with csdl.ket_noi() as c:
        c.executescript(SCHEMA)


def _tu(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", bo_dau(s or "").lower())


def _dac_trung(s: str) -> list[str]:
    return [t for t in _tu(s) if t not in CHU_CHUNG and (len(t) > 1 or t.isdigit())]


def _ngay(s):
    try:
        return date.fromisoformat((s or "")[:10])
    except ValueError:
        return None


def _vn(d):
    return f"{d.day:02d}/{d.month:02d}/{d.year}" if d else ""


def _so_hieu_kd(so_hieu: str) -> str:
    return re.sub(r"\s+", "", bo_dau(so_hieu or "").lower())


def _cum_trung(tieu_de: str, chu_tin: set) -> str:
    """Các cụm liền nhau trong tiêu đề kế hoạch có mặt trong tin, để ghi lý do cho người đọc."""
    tu = re.findall(r"\S+", tieu_de or "")
    cum, dang = [], []
    for w in tu:
        k = _tu(w)
        if k and all(x in chu_tin for x in k) and not all(x in CHU_CHUNG for x in k):
            dang.append(w.strip("“”\"',.:;()"))
        elif k and all(x in CHU_CHUNG for x in k) and dang and all(x in chu_tin for x in k):
            dang.append(w.strip("“”\"',.:;()"))
        else:
            if dang:
                cum.append(" ".join(dang))
            dang = []
    if dang:
        cum.append(" ".join(dang))
    cum = [c for c in cum if len(c) > 2]
    return "; ".join(f"“{c.lower()}”" for c in sorted(cum, key=len, reverse=True)[:2])


def cham(tin: dict, kh: dict, trong_so: dict) -> tuple[float, str]:
    """Điểm 0..1 và lý do (tiếng Việt) cho một cặp tin ↔ kế hoạch."""
    chu_tin = tin.get("_chu") or set(_tu(f"{tin['tieu_de']} {tin['mo_dau'] or ''}"))
    p = set(_dac_trung(kh["tieu_de"] or kh["ten_hien_thi"] or ""))
    d_tin, d_kh = _ngay(tin["ngay_dang"]), _ngay(kh["ngay"])
    if kh["so_hieu"] and len(_so_hieu_kd(kh["so_hieu"])) > 4 and \
            _so_hieu_kd(kh["so_hieu"]) in (tin.get("_lien") or _so_hieu_kd(f"{tin['tieu_de']} {tin['mo_dau'] or ''} {tin['noi_dung'] or ''}")):
        return 0.99, f"tin ghi đúng số hiệu {kh['so_hieu']}"
    if not p:
        return 0.0, ""
    w = lambda tap: sum(trong_so.get(t, 1.0) for t in tap)
    # Hai chiều: chữ riêng của kế hoạch có trong tin, và chữ riêng của TÊN TIN có trong kế hoạch.
    # Tên tin ngắn nên chiều thứ hai nặng hơn; tự gắn (≥ 0,90) cần cả hai chiều đều cao.
    t = set(_dac_trung(tin["tieu_de"]))
    phu_kh = w(p & chu_tin) / w(p)
    phu_tin = w(t & set(_tu(kh["tieu_de"] or kh["ten_hien_thi"] or ""))) / w(t) if t else 0.0
    diem = 0.4 * phu_kh + 0.6 * phu_tin
    diem = min(diem, 0.98)
    if len(p) <= 2:
        diem *= 0.8          # tiêu đề kế hoạch quá ngắn: dễ trùng nhầm
    ly_do = []
    cum = _cum_trung(kh["tieu_de"] or "", chu_tin)
    if cum:
        ly_do.append(f"tiêu đề trùng {cum}")
    if d_tin and d_kh:
        lech = (d_tin - d_kh).days
        if lech < -3:
            diem *= 0.3          # tin đăng trước khi ký kế hoạch: gần như chắc là hoạt động năm trước
            ly_do.append(f"nhưng tin đăng {_vn(d_tin)}, TRƯỚC ngày ký kế hoạch {_vn(d_kh)}")
        elif lech <= 75:
            ly_do.append(f"tin đăng {_vn(d_tin)}, {max(lech, 0)} ngày sau ngày ký kế hoạch {_vn(d_kh)}")
        elif lech <= 150:
            diem *= 0.85
            ly_do.append(f"tin đăng {_vn(d_tin)}, khá xa ngày ký kế hoạch {_vn(d_kh)}")
        else:
            diem *= 0.55
            ly_do.append(f"tin đăng {_vn(d_tin)}, cách ngày ký kế hoạch {_vn(d_kh)} hơn 5 tháng")
    elif d_tin and kh["nam_hoc"]:
        n = int(kh["nam_hoc"][:4])
        if not (date(n, 8, 1) <= d_tin <= date(n + 1, 7, 31)):
            diem *= 0.6
            ly_do.append(f"tin đăng {_vn(d_tin)}, ngoài năm học {kh['nam_hoc']}")
    return round(min(diem, 0.98), 3), "; ".join(ly_do)


def _ke_hoach(c):
    return [dict(r) for r in c.execute(
        f"SELECT id, so_hieu, tieu_de, ten_hien_thi, ngay, nam_hoc FROM ho_so WHERE trang_thai='xong' "
        f"AND loai IN ({','.join('?' * len(LOAI_KE_HOACH))})", LOAI_KE_HOACH)]


def _trong_so(ds_kh, ds_tin) -> dict:
    """Chữ càng hiếm trong các kế hoạch + tin thì càng nặng ký (idf)."""
    df, n = {}, len(ds_kh) + len(ds_tin)
    for x in [k["tieu_de"] or "" for k in ds_kh] + [f"{t['tieu_de']} {t['mo_dau'] or ''}" for t in ds_tin]:
        for t in set(_tu(x)):
            df[t] = df.get(t, 0) + 1
    return {t: 1 + math.log((n + 1) / (d + 1)) for t, d in df.items()}


def ghep_lai() -> dict:
    """Chấm lại các tin ảnh chưa được người quyết. Gọi sau mỗi lượt đọc web và khi kho nạp xong kế hoạch mới."""
    dem = {"tu_dong": 0, "cho": 0, "chua_thay": 0}
    with csdl.ket_noi() as c:
        # kế hoạch đã bị xóa khỏi kho: tin quay về chưa ghép
        c.execute("UPDATE ghep_anh SET trang_thai='chua_thay', ho_so_id=NULL WHERE ho_so_id IS NOT NULL "
                  "AND ho_so_id NOT IN (SELECT id FROM ho_so)")
        ds_kh = _ke_hoach(c)
        ds_tin = [dict(r) for r in c.execute("SELECT id, tieu_de, mo_dau, noi_dung, ngay_dang FROM tin_web WHERE so_anh > 0")]
        da = {r["tin_id"]: dict(r) for r in c.execute("SELECT * FROM ghep_anh")}
    ghi, ts = [], _trong_so(ds_kh, ds_tin)       # chấm hàng nghìn tin mất nhiều giây: chấm xong mới ghi, để không khóa kho
    som_nhat = min((k["ngay"][:10] for k in ds_kh if k["ngay"]), default="") if all(k["ngay"] for k in ds_kh) else ""
    for tin in ds_tin:
        cu = da.get(tin["id"])
        if cu and cu["trang_thai"] in ("tu_dong", "xac_nhan", "khong_can"):
            continue
        if (not cu or cu["nguoi"] == "Tin cũ") and (tin["ngay_dang"] or "9")[:10] < som_nhat:
            dem["chua_thay"] += 1               # tin cũ hơn mọi kế hoạch trong kho: khỏi chấm, khỏi hỏi quản trị
            ghi.append((tin["id"], None, 0, None, "chua_thay", "[]", "[]", "Tin cũ", time.time()))
            continue
        tin["_chu"] = set(_tu(f"{tin['tieu_de']} {tin['mo_dau'] or ''}"))
        tin["_lien"] = _so_hieu_kd(f"{tin['tieu_de']} {tin['mo_dau'] or ''} {tin['noi_dung'] or ''}")
        tu_choi = set(json.loads(cu["tu_choi"])) if cu else set()
        diem = sorted(((*cham(tin, kh, ts), kh["id"]) for kh in ds_kh if kh["id"] not in tu_choi), reverse=True)
        diem = [x for x in diem if x[0] > 0]
        nhat = diem[0] if diem else (0, "", None)
        nhi = diem[1][0] if len(diem) > 1 else 0
        so_hieu_khop = nhat[0] == 0.99 and nhi < 0.99         # tin ghi đúng số hiệu của đúng một kế hoạch
        if so_hieu_khop or (nhat[0] >= TU_GAN and nhat[0] - nhi >= 0.15):
            tt, kh_id, uv = "tu_dong", nhat[2], []
        elif nhat[0] >= GOI_Y:
            tt, kh_id, uv = "cho", None, [{"id": i, "diem": d, "ly_do": l} for d, l, i in diem[:3] if d >= GOI_Y * 0.8]
        else:
            tt = "giu_cho" if cu and cu["trang_thai"] == "giu_cho" else "chua_thay"
            kh_id, uv = None, []
        dem[tt if tt in dem else "chua_thay"] += 1
        ghi.append((tin["id"], kh_id, nhat[0], nhat[1] if tt == "tu_dong" else None, tt,
                    json.dumps(uv, ensure_ascii=False), json.dumps(sorted(tu_choi)), "Tự ghép", time.time()))
    with csdl.ket_noi() as c:
        c.executemany("""INSERT INTO ghep_anh (tin_id, ho_so_id, diem, ly_do, trang_thai, ung_vien, tu_choi, nguoi, luc)
                         VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(tin_id) DO UPDATE SET ho_so_id=excluded.ho_so_id,
                         diem=excluded.diem, ly_do=excluded.ly_do, trang_thai=excluded.trang_thai,
                         ung_vien=excluded.ung_vien, nguoi=excluded.nguoi, luc=excluded.luc
                         WHERE ghep_anh.trang_thai NOT IN ('xac_nhan','khong_can')""", ghi)
    return dem


def quyet(tin_id: int, chon: str, nguoi: str, ho_so_id: int | None = None) -> str:
    """Người chọn trên trang Xác nhận ghép hoặc trang hồ sơ.
    chon: 'gan' (gắn vào ho_so_id) | 'dung' (xác nhận cặp đang gắn) | 'go' (gỡ cặp đang gắn) |
          'khong' (không thuộc các kế hoạch gợi ý) | 'giu' (giữ ảnh, chờ kế hoạch) | 'khong_can'."""
    with csdl.ket_noi() as c:
        g = c.execute("SELECT * FROM ghep_anh WHERE tin_id=?", (tin_id,)).fetchone()
        if not g:
            raise ValueError("Không có tin ảnh này")
        tu_choi = set(json.loads(g["tu_choi"]))
        moi = {}
        if chon == "gan":
            kh = c.execute("SELECT id FROM ho_so WHERE id=?", (ho_so_id,)).fetchone()
            if not kh:
                raise ValueError("Không có kế hoạch này trong kho")
            uv = {u["id"]: u for u in json.loads(g["ung_vien"] or "[]")}
            moi = dict(trang_thai="xac_nhan", ho_so_id=ho_so_id, diem=uv.get(ho_so_id, {}).get("diem", g["diem"]),
                       ly_do=uv.get(ho_so_id, {}).get("ly_do") or g["ly_do"] or "người chọn")
            tu_choi.discard(ho_so_id)
        elif chon == "dung" and g["ho_so_id"]:
            moi = dict(trang_thai="xac_nhan")
        elif chon == "go" and g["ho_so_id"]:
            tu_choi.add(g["ho_so_id"])
            moi = dict(trang_thai="chua_thay", ho_so_id=None, ly_do=None)
        elif chon == "khong":
            tu_choi |= {u["id"] for u in json.loads(g["ung_vien"] or "[]")}
            moi = dict(trang_thai="giu_cho", ho_so_id=None, ung_vien="[]")
        elif chon == "giu":
            moi = dict(trang_thai="giu_cho", ho_so_id=None, ung_vien="[]")
        elif chon == "khong_can":
            moi = dict(trang_thai="khong_can", ho_so_id=None, ung_vien="[]")
        else:
            raise ValueError("Lựa chọn không hợp lệ")
        moi.update(tu_choi=json.dumps(sorted(tu_choi)), nguoi=nguoi, luc=time.time())
        c.execute(f"UPDATE ghep_anh SET {', '.join(f'{k}=?' for k in moi)} WHERE tin_id=?", (*moi.values(), tin_id))
    if chon in ("go", "khong"):
        ghep_lai()          # tìm kế hoạch khác (bỏ các kế hoạch đã bác)
    return {"gan": "Đã gắn ảnh vào kế hoạch.", "dung": "Đã xác nhận.", "go": "Đã gỡ ghép.",
            "khong": "Đã ghi nhận: không thuộc các kế hoạch này.", "giu": "Đã giữ ảnh, chờ kế hoạch vào kho.",
            "khong_can": "Đã ghi nhận: tin không cần kế hoạch."}[chon]


# ---------- cho trang web ----------

def _anh_cua_tin(c, tin_id, gioi_han=None):
    sql = "SELECT id FROM anh_web WHERE tin_id=? AND hong IS NULL ORDER BY thu_tu"
    return [dict(a) for a in c.execute(sql + (f" LIMIT {int(gioi_han)}" if gioi_han else ""), (tin_id,))]


def so_anh_theo_ho_so(ids=None) -> dict:
    """{ho_so_id: số ảnh còn xem được} của các kế hoạch đã gắn ảnh."""
    with csdl.ket_noi() as c:
        return {r[0]: r[1] for r in c.execute(
            "SELECT g.ho_so_id, COUNT(a.id) FROM ghep_anh g JOIN anh_web a ON a.tin_id=g.tin_id AND a.hong IS NULL "
            "WHERE g.trang_thai IN ('tu_dong','xac_nhan') GROUP BY g.ho_so_id")}


def tin_cua_ho_so(ho_so_id: int) -> list[dict]:
    """Các tin ảnh đã gắn với một hồ sơ, kèm ảnh, để vẽ ở trang hồ sơ."""
    with csdl.ket_noi() as c:
        ra = []
        for r in c.execute("SELECT g.*, t.tieu_de, t.url, t.ngay_dang FROM ghep_anh g JOIN tin_web t ON t.id=g.tin_id "
                           "WHERE g.ho_so_id=? AND g.trang_thai IN ('tu_dong','xac_nhan') ORDER BY t.ngay_dang", (ho_so_id,)):
            d = dict(r)
            d["anh"] = _anh_cua_tin(c, r["tin_id"])
            ra.append(d)
        return ra


def bang_ke_hoach(nam_hoc: str = "", tim: str = "", tinh_trang: str = "") -> tuple[list[dict], dict]:
    """Thẻ "Kế hoạch & ảnh minh chứng": mỗi kế hoạch một dòng + 4 ô số."""
    hom_nay = date.today()
    with csdl.ket_noi() as c:
        ds = [dict(r) for r in c.execute(
            f"SELECT id, so_hieu, tieu_de, ten_hien_thi, ngay, nam_hoc, loai, pham_vi FROM ho_so WHERE trang_thai='xong' "
            f"AND an=0 AND loai IN ({','.join('?' * len(LOAI_KE_HOACH))}) ORDER BY ngay DESC, id DESC", LOAI_KE_HOACH)]
        gan = {}
        for r in c.execute("SELECT g.tin_id, g.ho_so_id, g.trang_thai, t.ngay_dang, t.url FROM ghep_anh g "
                           "JOIN tin_web t ON t.id=g.tin_id WHERE g.trang_thai IN ('tu_dong','xac_nhan')"):
            gan.setdefault(r["ho_so_id"], []).append(dict(r))
        cho = {}
        for r in c.execute("SELECT tin_id, ung_vien FROM ghep_anh WHERE trang_thai='cho'"):
            for u in json.loads(r["ung_vien"] or "[]"):
                cho.setdefault(u["id"], []).append(r["tin_id"])
        so_cho = c.execute("SELECT COUNT(*) FROM ghep_anh WHERE trang_thai='cho'").fetchone()[0]
        so_chua = c.execute("SELECT COUNT(*) FROM ghep_anh WHERE trang_thai='chua_thay' AND nguoi IS NOT 'Tin cũ'").fetchone()[0]
        for k in ds:
            k["tin"] = sorted(gan.get(k["id"], []), key=lambda x: x["ngay_dang"] or "")
            k["anh"] = []
            for t in k["tin"]:
                k["anh"] += _anh_cua_tin(c, t["tin_id"])
            if k["tin"]:
                k["tinh_trang"] = "co"
            elif k["id"] in cho:
                k["tinh_trang"], k["so_tin_cho"] = "cho", len(cho[k["id"]])
            else:
                k["tinh_trang"] = "chua"
                d = _ngay(k["ngay"])
                k["ghi_chu"] = ("kế hoạch mới ký, chờ tin" if d and (hom_nay - d).days <= 10
                                else "chưa thấy tin nào trên web trường")
    if nam_hoc:
        ds = [k for k in ds if k["nam_hoc"] == nam_hoc]
    tq = {"co": sum(k["tinh_trang"] == "co" for k in ds), "chua": sum(k["tinh_trang"] == "chua" for k in ds),
          "tong": len(ds), "cho_xac_nhan": so_cho, "chua_thay": so_chua}
    if tim:
        kd = bo_dau(tim).lower()
        ds = [k for k in ds if kd in bo_dau(f"{k['so_hieu'] or ''} {k['tieu_de'] or ''}").lower()]
    if tinh_trang in ("co", "chua", "cho"):
        ds = [k for k in ds if k["tinh_trang"] == tinh_trang]
    return ds, tq


def cac_nam_hoc() -> list[str]:
    with csdl.ket_noi() as c:
        return [r[0] for r in c.execute(
            f"SELECT DISTINCT nam_hoc FROM ho_so WHERE nam_hoc IS NOT NULL AND nam_hoc != '' AND trang_thai='xong' "
            f"AND loai IN ({','.join('?' * len(LOAI_KE_HOACH))}) ORDER BY nam_hoc DESC", LOAI_KE_HOACH)]


def can_xac_nhan() -> dict:
    """Trang Xác nhận ghép: tin có kế hoạch gần giống + tin chưa tìm thấy kế hoạch."""
    with csdl.ket_noi() as c:
        kh = {r["id"]: dict(r) for r in c.execute("SELECT id, so_hieu, tieu_de, ten_hien_thi FROM ho_so")}
        ra = {"cho": [], "chua_thay": []}
        for r in c.execute("SELECT g.*, t.tieu_de, t.url, t.ngay_dang, t.so_anh FROM ghep_anh g JOIN tin_web t "
                           "ON t.id=g.tin_id WHERE g.trang_thai IN ('cho','chua_thay') AND g.nguoi IS NOT 'Tin cũ' ORDER BY t.ngay_dang DESC"):
            d = dict(r)
            d["anh"] = _anh_cua_tin(c, r["tin_id"], 4)
            d["ung_vien"] = [dict(u, kh=kh[u["id"]]) for u in json.loads(r["ung_vien"] or "[]") if u["id"] in kh]
            ra[r["trang_thai"]].append(d)
        ra["ke_hoach"] = [kh[r[0]] for r in c.execute(
            f"SELECT id FROM ho_so WHERE trang_thai='xong' AND loai IN ({','.join('?' * len(LOAI_KE_HOACH))}) "
            f"ORDER BY ngay DESC", LOAI_KE_HOACH)]
    return ra
