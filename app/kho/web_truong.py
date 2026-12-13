"""GĐ11.1 – Đọc mục Tin tức sự kiện của website trường, TẢI ẢNH về kho (phòng web gỡ bài).

Website trường (phần mềm Quảng Ích): danh sách tin ở  <gốc>/tin-tuc-su-kien/c/23304[/<trang>],
mỗi tin ở  <gốc>/tin-tuc-su-kien/<tên-bài>/ct(full)/23304/<mã bài>.
Trong trang tin: tiêu đề h1.qi-ctt-tieude, ngày đăng span.qi-ctt-ngay ("Thứ sáu, 13/11/2026, 08:38 (GMT+7)"),
đoạn mở strong.qi-ctt-sapo, nội dung div.qicontentdetail, ảnh là các <img> trong div.content_page
(ảnh gốc ở máy chủ ảnh fileth.hcm.shieldix.app; thêm ?w=400 là ảnh nhỏ).

Chỉ đọc: chương trình không đăng nhập, không gửi gì lên website trường. Mỗi lượt chỉ tải bài và ảnh chưa có,
nghỉ một chút giữa các lần tải cho web trường khỏi nặng. Tự đọc lại mỗi sáng (giờ VN) và khi bấm "Đọc lại ngay".

Bảng (trong kho.db):
  tin_web   mỗi bài một dòng: tiêu đề, ngày đăng, đoạn mở, nội dung chữ, số ảnh, số video
  anh_web   mỗi ảnh một dòng: link gốc, nơi lưu ảnh gốc + ảnh nhỏ trong /data/kho/anh-web/<mã bài>/
  web_lan   mỗi lượt đọc một dòng: lúc nào, đọc bao nhiêu bài, thêm bao nhiêu ảnh, lỗi
"""
import hashlib
import html
import os
import re
import threading
import time
import traceback
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import httpx

from . import csdl

GOC = os.environ.get("WEB_TRUONG_URL", "https://thdongdatanbinh.hcm.edu.vn").rstrip("/")
# Chuyên mục cần đọc: "đường:mã", cách nhau dấu phẩy. Mặc định chỉ Tin tức sự kiện.
CHUYEN_MUC = [tuple(x.split(":", 1)) for x in
              os.environ.get("WEB_TRUONG_CHUYEN_MUC", "tin-tuc-su-kien:23304").split(",") if ":" in x]
GIO_DOC_LAI = int(os.environ.get("WEB_TRUONG_GIO", "6"))          # 6 giờ sáng (giờ VN)
NGHI = float(os.environ.get("WEB_TRUONG_NGHI", "0.4"))            # giây nghỉ giữa hai lần tải
TRANG_TOI_DA = 80                                                  # chặn vòng lặp vô tận nếu web đổi cách chia trang
ANH_TOI_DA = 25 * 1048576                                          # bỏ ảnh lớn bất thường (>25 MB)
UA = "Mozilla/5.0 (compatible; KhoHoSo-THDongDa/1.0; doc tin tuc truong)"
GIO_VN = timezone(timedelta(hours=7))
THU_MUC_ANH = os.path.join(csdl.THU_MUC_KHO, "anh-web")

SCHEMA = """
CREATE TABLE IF NOT EXISTS tin_web (
    id INTEGER PRIMARY KEY,            -- mã bài trên website trường
    chuyen_muc TEXT NOT NULL,
    url TEXT NOT NULL,
    tieu_de TEXT NOT NULL,
    ngay_dang TEXT,                    -- 2026-11-13 08:38 (giờ VN)
    mo_dau TEXT,                       -- đoạn mở (sapo)
    noi_dung TEXT,                     -- chữ trong bài (để ghép với kế hoạch ở GĐ11.2)
    so_anh INTEGER NOT NULL DEFAULT 0, -- số ảnh hoạt động trong bài
    so_video INTEGER NOT NULL DEFAULT 0,
    co_tep INTEGER NOT NULL DEFAULT 0, -- bài đăng kèm tệp (PDF...) = bài văn bản
    doc_luc REAL NOT NULL,
    loi TEXT
);
CREATE TABLE IF NOT EXISTS anh_web (
    id INTEGER PRIMARY KEY,
    tin_id INTEGER NOT NULL,
    thu_tu INTEGER NOT NULL,
    url TEXT NOT NULL,                 -- link ảnh gốc trên web trường
    duong_dan TEXT,                    -- ảnh gốc đã lưu (tương đối trong /data/kho)
    duong_dan_nho TEXT,                -- ảnh nhỏ 400px để xem nhanh
    co_byte INTEGER,
    sha256 TEXT,
    luu_luc REAL,
    loi TEXT,
    UNIQUE (tin_id, url)
);
CREATE INDEX IF NOT EXISTS anh_web_tin ON anh_web(tin_id);
CREATE TABLE IF NOT EXISTS web_lan (
    id INTEGER PRIMARY KEY,
    bat_dau REAL NOT NULL, xong REAL,
    ai_bam TEXT,                       -- tên người bấm "Đọc lại ngay" hoặc "Tự đọc"
    so_bai INTEGER, bai_moi INTEGER, anh_moi INTEGER, so_loi INTEGER,
    thong_bao TEXT
);
"""

TRANG_THAI = {"dang_chay": False, "buoc": "", "da_doc": 0, "tong": 0, "bai_moi": 0, "anh_moi": 0,
              "loi": [], "thong_bao": "", "bat_dau": None, "xong_luc": None, "ket_noi": None}
_KHOA = threading.Lock()


def khoi_tao():
    os.makedirs(THU_MUC_ANH, exist_ok=True)
    with csdl.ket_noi() as c:
        c.executescript(SCHEMA)


# ---------- đọc HTML ----------

_NGAY = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4}),?\s*(\d{1,2}):(\d{2})")
_BO_ANH = re.compile(r"(^data:|/Images/|anh_dai_dien_mau|icondownload|/App_Themes/|/htmlib/)", re.I)


def ngay_dang(chu: str) -> str | None:
    """'Thứ sáu, 13/11/2026, 08:38 (GMT+7)' -> '2026-11-13 08:38'."""
    m = _NGAY.search(chu or "")
    if not m:
        return None
    d, th, n, g, p = (int(x) for x in m.groups())
    return f"{n:04d}-{th:02d}-{d:02d} {g:02d}:{p:02d}"


def bo_tham_so(url: str) -> str:
    """Link ảnh gốc: bỏ ?w=800&format=jpg."""
    return url.split("?", 1)[0]


class _DocTin(HTMLParser):
    """Lấy tiêu đề, ngày, đoạn mở, chữ nội dung, ảnh, video, tệp của một trang tin."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta = {}
        self.tieu_de, self.ngay, self.mo_dau, self.chu = [], [], [], []
        self.anh, self.anh_than, self.video, self.tep = [], [], [], []   # anh: trong nội dung; anh_than: cả phần thân
        self._ngan = []            # ngăn xếp thẻ: (tên thẻ, nhãn) – nhãn: tieu_de/ngay/mo_dau/than/noi_dung
        self._bo = 0               # đang trong <script>/<style>

    def _co(self, nhan):
        return any(n == nhan for _, n in self._ngan)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        lop = f" {a.get('class') or ''} "
        if tag in ("script", "style", "noscript"):
            self._bo += 1
            return
        if tag == "meta" and (a.get("property") or "").startswith("og:"):
            self.meta[a["property"]] = a.get("content") or ""
        if tag in ("img", "source", "iframe", "video", "a", "meta", "br", "input", "link", "hr"):
            if self._co("than"):
                if tag == "img" and a.get("src"):
                    (self.anh if self._co("noi_dung") else self.anh_than).append(a["src"])
                elif tag in ("iframe", "video", "source") and a.get("src"):
                    if "ViewFilePdf" in a["src"]:
                        self.tep.append(a["src"])
                    else:
                        self.video.append(a["src"])
                elif tag == "a" and a.get("href") and (a["href"].startswith("/tai/") or ".pdf" in a["href"].lower()):
                    self.tep.append(a["href"])
            if tag in ("br",) and self._co("noi_dung"):
                self.chu.append("\n")
            if tag != "a":
                return
        nhan = None
        if " qi-ctt-tieude " in lop:
            nhan = "tieu_de"
        elif " qi-ctt-ngay " in lop:
            nhan = "ngay"
        elif " qi-ctt-sapo " in lop:
            nhan = "mo_dau"
        elif " content_page " in lop:
            nhan = "than"
        elif " qicontentdetail " in lop:
            nhan = "noi_dung"
        self._ngan.append((tag, nhan))
        if tag in ("p", "div", "li", "tr", "h2", "h3") and self._co("noi_dung"):
            self.chu.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self._bo = max(0, self._bo - 1)
            return
        for i in range(len(self._ngan) - 1, -1, -1):   # HTML hỏng: đóng tới thẻ cùng tên gần nhất
            if self._ngan[i][0] == tag:
                del self._ngan[i:]
                return

    def handle_data(self, data):
        if self._bo:
            return
        if self._co("tieu_de"):
            self.tieu_de.append(data)
        elif self._co("ngay"):
            self.ngay.append(data)
        elif self._co("mo_dau"):
            self.mo_dau.append(data)
        elif self._co("noi_dung"):
            self.chu.append(data)


def _gon(ds) -> str:
    return re.sub(r"\s+", " ", "".join(ds)).strip()


def doc_tin(html_trang: str, url: str) -> dict:
    """Đọc một trang tin. Trả dict: tieu_de, ngay_dang, mo_dau, noi_dung, anh (link gốc, không trùng), so_video, co_tep."""
    p = _DocTin()
    p.feed(html_trang)
    tieu_de = _gon(p.tieu_de) or html.unescape(p.meta.get("og:title", "")).strip()
    # Ảnh trong nội dung bài; bài không có ảnh nào trong nội dung thì lấy ảnh đại diện (bài chỉ có video...)
    anh, da_co = [], set()
    for src in [x for x in p.anh if not _BO_ANH.search(x)] or p.anh_than:
        if _BO_ANH.search(src):
            continue
        goc = bo_tham_so(urljoin(url, src))
        if goc not in da_co:
            da_co.add(goc)
            anh.append(goc)
    noi_dung = re.sub(r"[ \t\r\f\v]+", " ", "".join(p.chu))
    noi_dung = re.sub(r"\s*\n\s*", "\n", noi_dung).strip()
    return {"tieu_de": tieu_de[:500], "ngay_dang": ngay_dang(_gon(p.ngay)),
            "mo_dau": (_gon(p.mo_dau) or html.unescape(p.meta.get("og:description", "")).strip())[:2000],
            "noi_dung": noi_dung[:60000], "anh": anh, "so_video": len(set(p.video)), "co_tep": bool(p.tep)}


def lien_ket_tin(html_trang: str, duong: str, ma: str) -> list[tuple[int, str]]:
    """Các bài trong một trang danh sách: [(mã bài, đường dẫn)], đúng thứ tự, không trùng."""
    ra, da_co = [], set()
    for m in re.finditer(rf'href="(/{re.escape(duong)}/[^"/]+/(?:ct|ctfull)/{re.escape(ma)}/(\d+))"', html_trang):
        so = int(m.group(2))
        if so not in da_co:
            da_co.add(so)
            ra.append((so, m.group(1)))
    return ra


# ---------- tải ----------

def _may():
    return httpx.Client(timeout=40, follow_redirects=True, headers={"User-Agent": UA})


def _tai(may, url: str) -> httpx.Response:
    loi = None
    for lan in range(3):
        try:
            r = may.get(url)
            if r.status_code < 500:
                r.raise_for_status()
                return r
            loi = f"HTTP {r.status_code}"
        except httpx.HTTPStatusError:
            raise
        except httpx.HTTPError as e:
            loi = f"{type(e).__name__}: {e}"
        time.sleep(2 * (lan + 1))
    raise RuntimeError(loi)


def kiem_ket_noi() -> str:
    """Thử mở trang danh sách tin đầu tiên. Ghi kết quả vào nhật ký máy chủ (vps_docker_logs) và TRANG_THAI."""
    duong, ma = CHUYEN_MUC[0]
    url = f"{GOC}/{duong}/c/{ma}"
    t0 = time.time()
    try:
        with _may() as m:
            r = _tai(m, url)
            so = len(lien_ket_tin(r.text, duong, ma))
        kq = f"OK: mở được {url} ({r.status_code}, {len(r.content) // 1024} KB, {so} bài, {time.time() - t0:.1f}s)"
    except Exception as e:
        kq = f"LỖI: không mở được {url}: {e}"[:300]
    TRANG_THAI["ket_noi"] = kq
    print(f"[web-truong] kiểm kết nối {kq}", flush=True)
    return kq


def _luu_anh(may, tin_id: int, thu_tu: int, url: str) -> dict:
    r = _tai(may, url)
    du_lieu = r.content
    if len(du_lieu) > ANH_TOI_DA:
        raise RuntimeError(f"ảnh quá lớn ({len(du_lieu) // 1048576} MB)")
    if not (r.headers.get("content-type", "").startswith("image/") or du_lieu[:3] == b"\xff\xd8\xff"
            or du_lieu[:8] == b"\x89PNG\r\n\x1a\n"):
        raise RuntimeError("không phải ảnh")
    duoi = os.path.splitext(urlsplit(url).path)[1].lower()
    if duoi not in (".jpg", ".jpeg", ".png", ".gif", ".webp"):
        duoi = ".jpg"
    thu_muc = os.path.join(THU_MUC_ANH, str(tin_id))
    os.makedirs(thu_muc, exist_ok=True)
    ten = f"{thu_tu:03d}{duoi}"
    with open(os.path.join(thu_muc, ten), "wb") as f:
        f.write(du_lieu)
    nho = None
    try:   # ảnh nhỏ do máy chủ ảnh của web trường thu sẵn; không được thì xem bằng ảnh gốc
        rn = _tai(may, url + "?w=400")
        if rn.content and len(rn.content) < len(du_lieu):
            nho = f"{thu_tu:03d}-nho.jpg"
            with open(os.path.join(thu_muc, nho), "wb") as f:
                f.write(rn.content)
    except Exception:
        pass
    goc = os.path.relpath(thu_muc, csdl.THU_MUC_KHO)
    return {"duong_dan": f"{goc}/{ten}", "duong_dan_nho": f"{goc}/{nho}" if nho else None,
            "co_byte": len(du_lieu), "sha256": hashlib.sha256(du_lieu).hexdigest()}


def _doc_mot_bai(may, duong, so, link, tt):
    url = urljoin(GOC + "/", link.lstrip("/"))
    r = _tai(may, url)
    t = doc_tin(r.text, url)
    with csdl.ket_noi() as c:
        cu = c.execute("SELECT id FROM tin_web WHERE id=?", (so,)).fetchone()
        c.execute("""INSERT INTO tin_web (id, chuyen_muc, url, tieu_de, ngay_dang, mo_dau, noi_dung, so_anh, so_video,
                     co_tep, doc_luc, loi) VALUES (?,?,?,?,?,?,?,?,?,?,?,NULL)
                     ON CONFLICT(id) DO UPDATE SET url=excluded.url, tieu_de=excluded.tieu_de, ngay_dang=excluded.ngay_dang,
                     mo_dau=excluded.mo_dau, noi_dung=excluded.noi_dung, so_anh=excluded.so_anh,
                     so_video=excluded.so_video, co_tep=excluded.co_tep, doc_luc=excluded.doc_luc, loi=NULL""",
                  (so, duong, url, t["tieu_de"] or f"Bài {so}", t["ngay_dang"], t["mo_dau"], t["noi_dung"],
                   len(t["anh"]), t["so_video"], int(t["co_tep"]), time.time()))
        for i, a in enumerate(t["anh"], 1):
            c.execute("INSERT OR IGNORE INTO anh_web (tin_id, thu_tu, url) VALUES (?,?,?)", (so, i, a))
        can_tai = c.execute("SELECT id, thu_tu, url FROM anh_web WHERE tin_id=? AND duong_dan IS NULL ORDER BY thu_tu",
                            (so,)).fetchall()
    if not cu:
        tt["bai_moi"] += 1
    for a in can_tai:
        time.sleep(NGHI)
        try:
            kq = _luu_anh(may, so, a["thu_tu"], a["url"])
            with csdl.ket_noi() as c:
                c.execute("UPDATE anh_web SET duong_dan=?, duong_dan_nho=?, co_byte=?, sha256=?, luu_luc=?, loi=NULL WHERE id=?",
                          (kq["duong_dan"], kq["duong_dan_nho"], kq["co_byte"], kq["sha256"], time.time(), a["id"]))
            tt["anh_moi"] += 1
        except Exception as e:
            with csdl.ket_noi() as c:
                c.execute("UPDATE anh_web SET loi=? WHERE id=?", (str(e)[:200], a["id"]))
            tt["loi"].append(f"ảnh {a['url'][-60:]}: {e}"[:200])


def _chay(ai_bam: str, chi_moi: bool):
    tt = TRANG_THAI
    with csdl.ket_noi() as c:
        lan_id = c.execute("INSERT INTO web_lan (bat_dau, ai_bam) VALUES (?,?)", (tt["bat_dau"], ai_bam)).lastrowid
    try:
        with _may() as may:
            # 1. Danh sách bài: đọc từng trang tới khi hết bài mới (hoặc hết trang)
            ds = []
            with csdl.ket_noi() as c:
                da_xong = {r[0] for r in c.execute(
                    "SELECT t.id FROM tin_web t WHERE t.loi IS NULL AND NOT EXISTS "
                    "(SELECT 1 FROM anh_web a WHERE a.tin_id=t.id AND a.duong_dan IS NULL)")}
            for duong, ma in CHUYEN_MUC:
                for trang in range(1, TRANG_TOI_DA + 1):
                    tt["buoc"] = f"Đang xem danh sách tin, trang {trang}"
                    url = f"{GOC}/{duong}/c/{ma}" + (f"/{trang}" if trang > 1 else "")
                    lk = lien_ket_tin(_tai(may, url).text, duong, ma)
                    moi = [x for x in lk if x[0] not in {y[1] for y in ds}]
                    if not moi:
                        break
                    ds += [(duong, so, link) for so, link in moi]
                    if chi_moi and all(so in da_xong for so, _ in moi):
                        break          # lượt tự đọc buổi sáng: gặp cả trang bài cũ thì dừng
                    time.sleep(NGHI)
            # 2. Từng bài: bài mới, bài lỗi lần trước, bài còn ảnh chưa tải
            can_doc = [x for x in ds if x[1] not in da_xong] if chi_moi else ds
            tt["tong"] = len(ds)
            tt["da_doc"] = len(ds) - len(can_doc)
            for duong, so, link in can_doc:
                tt["buoc"] = f"Đang đọc bài {tt['da_doc'] + 1}/{tt['tong']}"
                try:
                    _doc_mot_bai(may, duong, so, link, tt)
                except Exception as e:
                    tt["loi"].append(f"bài {so}: {e}"[:200])
                    with csdl.ket_noi() as c:
                        c.execute("UPDATE tin_web SET loi=? WHERE id=?", (str(e)[:200], so))
                tt["da_doc"] += 1
                time.sleep(NGHI)
        from . import ghep_anh
        g = ghep_anh.ghep_lai()
        tt["thong_bao"] = (f"Xong: {tt['tong']} bài trên web trường, {tt['bai_moi']} bài mới, "
                           f"lưu thêm {tt['anh_moi']} ảnh" + (f", {len(tt['loi'])} lỗi" if tt["loi"] else "")
                           + f". Ghép: {g['tu_dong']} tin tự gắn kế hoạch, {g['cho']} chờ xác nhận.")
    except Exception as e:
        traceback.print_exc()
        tt["thong_bao"] = f"Không đọc được website trường: {e}"[:300]
        tt["loi"].append(tt["thong_bao"])
    finally:
        tt["dang_chay"] = False
        tt["buoc"] = ""
        tt["xong_luc"] = time.time()
        with csdl.ket_noi() as c:
            c.execute("UPDATE web_lan SET xong=?, so_bai=?, bai_moi=?, anh_moi=?, so_loi=?, thong_bao=? WHERE id=?",
                      (tt["xong_luc"], tt["tong"], tt["bai_moi"], tt["anh_moi"], len(tt["loi"]), tt["thong_bao"], lan_id))
        print(f"[web-truong] {tt['thong_bao']}", flush=True)


def bat_dau(ai_bam: str = "Tự đọc", chi_moi: bool = False) -> str:
    """Bắt đầu một lượt đọc chạy ngầm. chi_moi=True (lượt buổi sáng): dừng khi gặp trang toàn bài đã có."""
    with _KHOA:
        if TRANG_THAI["dang_chay"]:
            return "Đang đọc website trường, chờ lượt này xong."
        TRANG_THAI.update(dang_chay=True, buoc="Bắt đầu", da_doc=0, tong=0, bai_moi=0, anh_moi=0, loi=[],
                          thong_bao="Đang đọc…", bat_dau=time.time(), xong_luc=None)
    threading.Thread(target=_chay, args=(ai_bam, chi_moi), daemon=True, name="web-truong").start()
    return "Đã bắt đầu đọc website trường. Bài và ảnh mới sẽ hiện dần trên trang này."


def _hen_gio():
    """Luồng phụ: kiểm kết nối lúc khởi động, rồi mỗi sáng GIO_DOC_LAI giờ (giờ VN) tự đọc bài mới."""
    kiem_ket_noi()
    while True:
        bay_gio = datetime.now(GIO_VN)
        lan_toi = bay_gio.replace(hour=GIO_DOC_LAI, minute=0, second=0, microsecond=0)
        if lan_toi <= bay_gio:
            lan_toi += timedelta(days=1)
        time.sleep(max(60, (lan_toi - bay_gio).total_seconds()))
        try:
            bat_dau("Tự đọc buổi sáng", chi_moi=True)
        except Exception:
            traceback.print_exc()


def khoi_dong():
    khoi_tao()
    threading.Thread(target=_hen_gio, daemon=True, name="web-truong-hen-gio").start()


# ---------- cho trang web ----------

def tong_quan() -> dict:
    with csdl.ket_noi() as c:
        r = c.execute("""SELECT COUNT(*) bai, SUM(so_anh > 0) tin_anh, SUM(so_anh = 0) van_ban FROM tin_web""").fetchone()
        a = c.execute("SELECT COUNT(*) so, COALESCE(SUM(co_byte),0) byte, SUM(duong_dan IS NULL) chua FROM anh_web").fetchone()
        lan = c.execute("SELECT * FROM web_lan WHERE xong IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    return {"bai": r["bai"] or 0, "tin_anh": r["tin_anh"] or 0, "van_ban": r["van_ban"] or 0,
            "anh_luu": (a["so"] or 0) - (a["chua"] or 0), "anh_chua": a["chua"] or 0, "byte": a["byte"],
            "lan_cuoi": dict(lan) if lan else None}


def danh_sach_tin(chi_anh: bool = True, tim: str = "", trang_so: int = 1, mot_trang: int = 20):
    from .chu import bo_dau
    dk, ts = ["1=1"], []
    if chi_anh:
        dk.append("so_anh > 0")
    with csdl.ket_noi() as c:
        hang = c.execute(f"SELECT * FROM tin_web WHERE {' AND '.join(dk)} ORDER BY ngay_dang DESC, id DESC", ts).fetchall()
        if tim:
            k = bo_dau(tim).lower()
            hang = [h for h in hang if k in bo_dau(h["tieu_de"]).lower()]
        tong = len(hang)
        hang = hang[(trang_so - 1) * mot_trang: trang_so * mot_trang]
        ra = []
        for h in hang:
            d = dict(h)
            d["anh"] = [dict(a) for a in c.execute(
                "SELECT id, duong_dan, loi FROM anh_web WHERE tin_id=? ORDER BY thu_tu LIMIT 4", (h["id"],))]
            d["da_luu"] = c.execute("SELECT COUNT(*) FROM anh_web WHERE tin_id=? AND duong_dan IS NOT NULL",
                                    (h["id"],)).fetchone()[0]
            ra.append(d)
    return ra, tong


def lay_anh(anh_id: int):
    with csdl.ket_noi() as c:
        return c.execute("SELECT * FROM anh_web WHERE id=?", (anh_id,)).fetchone()
