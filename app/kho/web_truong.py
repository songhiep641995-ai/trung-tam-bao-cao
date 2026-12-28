"""GĐ11.1 – Đọc tin bài trên website trường (các mục người chọn), giữ LINK ảnh, không tải ảnh về.

Website trường (phần mềm Quảng Ích): danh sách tin ở  <gốc>/tin-tuc-su-kien/c/23304[/<trang>],
mỗi tin ở  <gốc>/tin-tuc-su-kien/<tên-bài>/ct(full)/23304/<mã bài>.
Trong trang tin: tiêu đề h1.qi-ctt-tieude, ngày đăng span.qi-ctt-ngay ("Thứ sáu, 13/11/2026, 08:38 (GMT+7)"),
đoạn mở strong.qi-ctt-sapo, nội dung div.qicontentdetail, ảnh là các <img> trong div.content_page
(ảnh gốc ở máy chủ ảnh fileth.hcm.shieldix.app; thêm ?w=400 là ảnh nhỏ).

Từ 24/12/2026: website trường giữ ảnh, Tủ Mây chỉ giữ "thẻ tin bài" (tiêu đề, ngày, chữ, link bài, link ảnh). Ảnh gốc chỉ
tải khi được chọn vào một báo cáo (tu_danh_gia.chon_anh). Ảnh tải từ trước vẫn nằm trong anh-web, dùng khi link hỏng.
Họ tên trong tin bài được che trước khi lưu (che_ten). Link được kiểm lại dần mỗi sáng (kiem_link).

Chỉ đọc: chương trình không đăng nhập, không gửi gì lên website trường. Mỗi lượt chỉ đọc bài chưa có,
nghỉ một chút giữa các lần tải cho web trường khỏi nặng. Tự đọc lại mỗi sáng (giờ VN) và khi bấm "Đọc lại ngay".

Bảng (trong kho.db):
  tin_web   mỗi bài một dòng: tiêu đề, ngày đăng, đoạn mở, nội dung chữ, số ảnh, số video
  anh_web   mỗi ảnh một dòng: link gốc (duong_dan, duong_dan_nho: ảnh đã tải từ trước 24/12/2026, nếu có)
  web_muc   các mục trên website trường, người chọn mục nào thì đọc mục đó
  web_lan   mỗi lượt đọc một dòng: lúc nào, đọc bao nhiêu bài, thêm bao nhiêu link ảnh, lỗi
"""
import html
import os
import re
import sqlite3
import threading
import time
import traceback
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import httpx

from . import csdl, the_thuc
from .chu import bo_dau, cat_gon

GOC = os.environ.get("WEB_TRUONG_URL", "https://thdongdatanbinh.hcm.edu.vn").rstrip("/")
# Mục đọc lúc mới cài: "đường:mã", cách nhau dấu phẩy. Sau đó theo các mục người chọn trong bảng web_muc.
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
CREATE TABLE IF NOT EXISTS web_muc (
    ma TEXT PRIMARY KEY, duong TEXT NOT NULL, ten TEXT NOT NULL,
    chon INTEGER NOT NULL DEFAULT 0, thu_tu INTEGER NOT NULL DEFAULT 0,
    da_het INTEGER NOT NULL DEFAULT 0       -- 1: đã đọc trọn mục, lần sau chỉ xem bài mới
);
CREATE VIRTUAL TABLE IF NOT EXISTS tin_tim USING fts5(chu, tokenize="unicode61 remove_diacritics 2");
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
        for bang in ("tin_web", "anh_web"):     # kho cũ: thêm cột theo dõi link
            co = {r[1] for r in c.execute(f"PRAGMA table_info({bang})")}
            for cot, kieu in (("kiem_luc", "REAL"), ("hong", "TEXT"), ("trung", "INTEGER")):   # trung: id bài gốc khi cùng bài đăng ở nhiều mục
                if cot not in co:
                    c.execute(f"ALTER TABLE {bang} ADD COLUMN {cot} {kieu}")
        for i, (duong, ma) in enumerate(CHUYEN_MUC):
            c.execute("INSERT OR IGNORE INTO web_muc (ma, duong, ten, chon, thu_tu) VALUES (?,?,?,1,?)", (ma, duong, "Tin tức sự kiện" if ma == "23304" else duong, i))
        thieu = [r[0] for r in c.execute("SELECT id FROM tin_web WHERE trung IS NULL AND id NOT IN (SELECT rowid FROM tin_tim)")]
    if thieu:                                   # tin đọc từ trước: che tên rồi lập chỉ mục tìm, một lần
        can_bo = _can_bo()
        with csdl.ket_noi() as c:
            for so in thieu:
                t = c.execute("SELECT tieu_de, mo_dau, noi_dung FROM tin_web WHERE id=?", (so,)).fetchone()
                c.execute("UPDATE tin_web SET tieu_de=?, mo_dau=?, noi_dung=? WHERE id=?", (*(che_ten(x, can_bo) for x in t), so))
                _ghi_tim(c, so)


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


def tai_anh(url: str, may=None) -> bytes:
    """Tải MỘT ảnh gốc từ website trường. Chỉ gọi khi ảnh được chọn vào báo cáo hoặc người bấm tải về."""
    r = _tai(may or _may(), url)
    du_lieu = r.content
    if len(du_lieu) > ANH_TOI_DA:
        raise RuntimeError(f"ảnh quá lớn ({len(du_lieu) // 1048576} MB)")
    if not (r.headers.get("content-type", "").startswith("image/") or du_lieu[:3] == b"\xff\xd8\xff"
            or du_lieu[:8] == b"\x89PNG\r\n\x1a\n"):
        raise RuntimeError("không phải ảnh")
    return du_lieu


def che_ten(chu: str, can_bo: set[str]) -> str:
    """Che mọi họ tên người trong tin bài, trừ cán bộ giáo viên trong Dữ liệu trường và người được gọi thầy, cô, ông, bà...
    Tin bài hay nêu tên học sinh đạt giải; tên phải được che trước khi lưu vào kho và trước khi gửi AI."""
    from .soat import RE_TEN_NGUOI
    ra, cuoi = [], 0
    for m in the_thuc.cac_ten(RE_TEN_NGUOI, chu):
        ten = bo_dau(re.sub(r"\s+", " ", m.group(1)))
        truoc = bo_dau(chu[max(0, m.start() - 14):m.start()])
        # "Lớp trưởng", "liên đội trưởng" là học sinh; "hiệu trưởng", "tổ trưởng" chuyên môn là cán bộ
        em = re.search(r"\b(lop|doi) truong\W*$", truoc)
        if ten in can_bo or not em and re.search(r"\b(thay|co|gv|gvcn|ong|ba|dong chi|d/c|truong|duong|bac)\W*$", truoc):
            continue
        ra += [chu[cuoi:m.start(1)], "[đã che tên]"]
        cuoi = m.end(1)
    return "".join(ra) + (chu or "")[cuoi:]


def _can_bo() -> set[str]:
    with csdl.ket_noi() as c:
        try:
            ds = [r[0] for r in c.execute("SELECT ho_ten FROM dl_giao_vien UNION SELECT gvcn FROM dl_lop")]
        except sqlite3.OperationalError:        # chưa nạp Dữ liệu trường
            ds = []
    return {bo_dau(re.sub(r"\s+", " ", x).strip()) for x in ds if x}


def _ghi_tim(c, so: int):
    t = c.execute("SELECT tieu_de, mo_dau, noi_dung FROM tin_web WHERE id=?", (so,)).fetchone()
    c.execute("DELETE FROM tin_tim WHERE rowid=?", (so,))
    c.execute("INSERT INTO tin_tim(rowid, chu) VALUES (?,?)", (so, bo_dau(" ".join(x or "" for x in t))))


def _doc_mot_bai(may, duong, so, link, tt, can_bo):
    url = urljoin(GOC + "/", link.lstrip("/"))
    r = _tai(may, url)
    t = doc_tin(r.text, url)
    for k in ("tieu_de", "mo_dau", "noi_dung"):
        t[k] = che_ten(t[k], can_bo)
    with csdl.ket_noi() as c:
        cu = c.execute("SELECT id FROM tin_web WHERE id=?", (so,)).fetchone()
        c.execute("""INSERT INTO tin_web (id, chuyen_muc, url, tieu_de, ngay_dang, mo_dau, noi_dung, so_anh, so_video,
                     co_tep, doc_luc, loi) VALUES (?,?,?,?,?,?,?,?,?,?,?,NULL)
                     ON CONFLICT(id) DO UPDATE SET url=excluded.url, tieu_de=excluded.tieu_de, ngay_dang=excluded.ngay_dang,
                     mo_dau=excluded.mo_dau, noi_dung=excluded.noi_dung, so_anh=excluded.so_anh,
                     so_video=excluded.so_video, co_tep=excluded.co_tep, doc_luc=excluded.doc_luc, loi=NULL, hong=NULL""",
                  (so, duong, url, t["tieu_de"] or f"Bài {so}", t["ngay_dang"], t["mo_dau"], t["noi_dung"],
                   len(t["anh"]), t["so_video"], int(t["co_tep"]), time.time()))
        goc = c.execute("SELECT id FROM tin_web WHERE id<>? AND trung IS NULL AND tieu_de=? AND COALESCE(noi_dung,'')=? AND so_anh=? "
                        "AND ABS(julianday(substr(ngay_dang,1,10)) - julianday(substr(?,1,10))) <= 7 ORDER BY id LIMIT 1",
                        (so, t["tieu_de"] or f"Bài {so}", t["noi_dung"], len(t["anh"]), t["ngay_dang"])).fetchone() if not cu else None
        if goc:                                 # cùng một bài đăng ở nhiều mục: chỉ giữ một bản, nhớ mã để lần sau khỏi đọc lại
            c.execute("UPDATE tin_web SET trung=?, so_anh=0 WHERE id=?", (goc["id"], so))
            return
        if cu and c.execute("SELECT trung FROM tin_web WHERE id=?", (so,)).fetchone()[0]:
            return
        for i, a in enumerate(t["anh"], 1):
            c.execute("INSERT OR IGNORE INTO anh_web (tin_id, thu_tu, url) VALUES (?,?,?)", (so, i, a))
        _ghi_tim(c, so)
    if not cu:
        tt["bai_moi"] += 1
        tt["anh_moi"] += len(t["anh"])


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
                    "SELECT id FROM tin_web WHERE loi IS NULL")}
            can_bo = _can_bo()
            for m in cac_muc(chi_chon=True):
                duong, ma = m["duong"], m["ma"]
                for trang in range(1, TRANG_TOI_DA + 1):
                    tt["buoc"] = f"Đang xem mục {m['ten']}, trang {trang}"
                    url = f"{GOC}/{duong}/c/{ma}" + (f"/{trang}" if trang > 1 else "")
                    lk = lien_ket_tin(_tai(may, url).text, duong, ma)
                    moi = [x for x in lk if x[0] not in {y[1] for y in ds}]
                    if not moi:
                        break
                    ds += [(duong, so, link) for so, link in moi]
                    if chi_moi and m["da_het"] and all(so in da_xong for so, _ in moi):
                        break          # mục đã đọc trọn: gặp cả trang bài cũ thì dừng
                    time.sleep(NGHI)
            # 2. Từng bài: bài mới, bài lỗi lần trước. chi_moi=False thì đọc lại mọi bài
            can_doc = [x for x in ds if x[1] not in da_xong] if chi_moi else ds
            tt["tong"] = len(ds)
            tt["da_doc"] = len(ds) - len(can_doc)
            hong = set()
            for duong, so, link in can_doc:
                tt["buoc"] = f"Đang đọc bài {tt['da_doc'] + 1}/{tt['tong']}"
                try:
                    _doc_mot_bai(may, duong, so, link, tt, can_bo)
                except Exception as e:
                    tt["loi"].append(f"bài {so}: {e}"[:200])
                    hong.add(duong)
                    with csdl.ket_noi() as c:
                        c.execute("UPDATE tin_web SET loi=? WHERE id=?", (str(e)[:200], so))
                tt["da_doc"] += 1
                time.sleep(NGHI)
            with csdl.ket_noi() as c:
                for m in cac_muc(chi_chon=True):
                    c.execute("UPDATE web_muc SET da_het=? WHERE ma=?", (int(m["duong"] not in hong), m["ma"]))
        from . import ghep_anh
        g = ghep_anh.ghep_lai()
        tt["thong_bao"] = (f"Xong: {tt['tong']} bài trên web trường, {tt['bai_moi']} bài mới, "
                           f"thêm {tt['anh_moi']} link ảnh" + (f", {len(tt['loi'])} lỗi" if tt["loi"] else "")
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
    return "Đã bắt đầu đọc website trường. Bài và link ảnh mới sẽ hiện dần trên trang này."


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
            while TRANG_THAI["dang_chay"]:
                time.sleep(20)
            kiem_link()
        except Exception:
            traceback.print_exc()


def khoi_dong():
    khoi_tao()
    threading.Thread(target=_hen_gio, daemon=True, name="web-truong-hen-gio").start()


# ---------- các mục trên website trường ----------

def cac_muc(chi_chon: bool = False) -> list[dict]:
    with csdl.ket_noi() as c:
        return [dict(r) for r in c.execute(
            "SELECT m.*, (SELECT COUNT(*) FROM tin_web t WHERE t.url LIKE '%/' || m.ma || '/%') so_bai FROM web_muc m "
            + ("WHERE chon=1 " if chi_chon else "") + "ORDER BY thu_tu, ten")]


def doc_menu(html_trang: str) -> list[tuple[str, str, str]]:
    """Các mục trong thanh menu: [(mã, đường, tên)], đúng thứ tự, không trùng."""
    ra, da = [], set()
    for m in re.finditer(r'<a\b[^>]*href="(?:https?://[^"/]+)?/([^"/]+)/c/(\d+)"[^>]*>(.*?)</a>', html_trang, re.S):
        ten = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(3)))).strip()
        if ten and not ten.isdigit() and m.group(2) not in da:
            da.add(m.group(2))
            ra.append((m.group(2), m.group(1), ten[:120]))
    return ra


def cap_nhat_muc() -> str:
    """Đọc menu trang chủ website trường để có danh sách mục. Mục đã chọn giữ nguyên."""
    with _may() as may:
        ds = doc_menu(_tai(may, f"{GOC}/homegd1").text)
    if not ds:
        raise RuntimeError("không thấy mục nào trong menu trang chủ")
    with csdl.ket_noi() as c:
        for i, (ma, duong, ten) in enumerate(ds):
            c.execute("INSERT INTO web_muc (ma, duong, ten, thu_tu) VALUES (?,?,?,?) ON CONFLICT(ma) DO UPDATE SET "
                      "duong=excluded.duong, ten=excluded.ten, thu_tu=excluded.thu_tu", (ma, duong, ten, i))
    return f"Website trường có {len(ds)} mục."


def chon_muc(ma: list[str]) -> str:
    co = {m["ma"] for m in cac_muc()}
    chon = [x for x in ma if x in co]
    if not chon:
        raise ValueError("Chọn ít nhất một mục.")
    with csdl.ket_noi() as c:
        c.execute(f"UPDATE web_muc SET chon = ma IN ({','.join('?' * len(chon))})", chon)
    return f"Đã chọn {len(chon)} mục."


# ---------- kiểm link ----------

def xoa_anh_cu() -> str:
    """Xóa ảnh đã tải về từ trước 24/12/2026, chạy ngầm. Ảnh nào link còn mở được mới xóa bản trên máy chủ; ảnh trong báo cáo lưu riêng, không đụng tới."""
    with _KHOA:
        if TRANG_THAI["dang_chay"]:
            return "Đang đọc website trường, chờ lượt này xong rồi bấm lại."
        TRANG_THAI.update(dang_chay=True, buoc="Bắt đầu kiểm link ảnh cũ", da_doc=0, tong=0, bai_moi=0, anh_moi=0, loi=[],
                          thong_bao="Đang xóa ảnh cũ…", bat_dau=time.time(), xong_luc=None)
    threading.Thread(target=_xoa_anh_cu, daemon=True, name="web-truong-xoa").start()
    return "Đang kiểm link từng ảnh rồi xóa bản cũ trên Tủ Mây."


def _xoa_tep_anh(duong: str | None) -> int:
    """Xóa một tệp trong thư mục ảnh web trường, trả số byte. Đường dẫn trỏ ra ngoài thư mục đó thì từ chối."""
    if not duong:
        return 0
    that = os.path.realpath(os.path.join(csdl.THU_MUC_KHO, duong))
    if not that.startswith(os.path.realpath(THU_MUC_ANH) + os.sep):
        raise RuntimeError(f"đường dẫn lạ: {duong}")
    if not os.path.isfile(that):
        return 0
    so = os.path.getsize(that)
    os.unlink(that)
    return so


def _xoa_anh_cu():
    tt, xoa, byte, giu, khong_ro = TRANG_THAI, 0, 0, 0, 0
    try:
        with csdl.ket_noi() as c:
            ds = c.execute("SELECT id, url, duong_dan, duong_dan_nho FROM anh_web WHERE duong_dan IS NOT NULL OR duong_dan_nho IS NOT NULL ORDER BY id").fetchall()
        tt["tong"] = len(ds)
        with _may() as may:
            for a in ds:
                tt["buoc"] = f"Đang kiểm và xóa ảnh cũ {tt['da_doc'] + 1}/{tt['tong']}"
                tt["da_doc"] += 1
                try:
                    hong = _link_con(may, a["url"])          # kiểm chính ảnh gốc, không phải bản thu nhỏ
                except Exception:
                    khong_ro += 1
                    if khong_ro >= 15 and khong_ro > xoa:
                        break                                # web trường đang nghẽn: dừng, bấm lại sau
                    continue
                if not hong:
                    byte += _xoa_tep_anh(a["duong_dan"]) + _xoa_tep_anh(a["duong_dan_nho"])
                    xoa += 1
                with csdl.ket_noi() as c:
                    c.execute("UPDATE anh_web SET kiem_luc=?, hong=? WHERE id=?", (time.time(), hong, a["id"]))
                    if not hong:
                        c.execute("UPDATE anh_web SET duong_dan=NULL, duong_dan_nho=NULL, co_byte=NULL WHERE id=?", (a["id"],))
                giu += bool(hong)
                time.sleep(NGHI / 4)
        con = len(ds) - xoa - giu
        tt["thong_bao"] = (f"Đã xóa {xoa} ảnh cũ, trả lại {f'{byte / 1e9:.2f}'.replace('.', ',')} GB."
                           + (f" Giữ {giu} ảnh vì link đã hỏng." if giu else "") + (f" Còn {con} ảnh chưa kiểm được link, bấm xóa lại sau." if con else ""))
    except Exception as e:
        traceback.print_exc()
        tt["thong_bao"] = f"Xóa ảnh cũ bị dừng sau {xoa} ảnh: {e}"[:300]
        tt["loi"].append(tt["thong_bao"])
    finally:
        tt.update(dang_chay=False, buoc="", xong_luc=time.time())
        print(f"[web-truong] {tt['thong_bao']}", flush=True)


def _link_con(may, url: str) -> str | None:
    """None nếu link còn dùng được; ngược lại là lý do. Lỗi mạng tạm thời thì không kết luận (ném lỗi)."""
    with may.stream("GET", url) as r:
        if r.status_code in (404, 410, 403):
            return f"web trường trả lời {r.status_code}"
        if r.status_code >= 400:
            raise RuntimeError(f"HTTP {r.status_code}")
        return None if r.headers.get("content-type", "").startswith("image/") else "không còn là ảnh"


def kiem_link(so_anh: int = 600, so_tin: int = 150) -> dict:
    """Kiểm dần: mỗi lượt lấy các link lâu chưa kiểm nhất. Ảnh nằm trong báo cáo đã có bản lưu riêng nên không mất."""
    dem = {"anh": 0, "tin": 0, "hong": 0, "khong_ro": 0}
    with csdl.ket_noi() as c:
        anh = c.execute("SELECT id, url FROM anh_web ORDER BY kiem_luc IS NOT NULL, kiem_luc LIMIT ?", (so_anh,)).fetchall()
        tin = c.execute("SELECT id, url FROM tin_web ORDER BY kiem_luc IS NOT NULL, kiem_luc LIMIT ?", (so_tin,)).fetchall()
    with _may() as may:
        for bang, ds in (("anh", anh), ("tin", tin)):
            for x in ds:
                try:
                    if bang == "anh":
                        hong = _link_con(may, x["url"] + "?w=400")
                    else:
                        r = may.get(x["url"])
                        if r.status_code >= 500:
                            raise RuntimeError(f"HTTP {r.status_code}")
                        hong = f"web trường trả lời {r.status_code}" if r.status_code >= 400 else \
                            None if "qi-ctt-tieude" in r.text else "trang không còn nội dung bài"
                except Exception:
                    dem["khong_ro"] += 1
                    if dem["khong_ro"] >= 15:   # web trường đang nghẽn: thôi, sáng mai kiểm tiếp
                        return dem
                    continue
                dem[bang] += 1
                dem["hong"] += bool(hong)
                with csdl.ket_noi() as c:
                    c.execute(f"UPDATE {bang}_web SET kiem_luc=?, hong=? WHERE id=?", (time.time(), hong, x["id"]))
                time.sleep(NGHI / 2)
    print(f"[web-truong] kiểm link: {dem}", flush=True)
    return dem


# ---------- tìm tin bài làm minh chứng ----------

def nam_hoc_cua(ngay: str | None) -> str:
    if not ngay:
        return ""
    n, t = int(ngay[:4]), int(ngay[5:7])
    n -= t < 8
    return f"{n}-{n + 1}"


def _nguon(t, tu: list[str]) -> dict:
    """Một tin bài ở dạng nguồn minh chứng. Bài dài thì lấy đoạn quanh cụm từ khớp."""
    chu = re.sub(r"\s+", " ", f"{t['tieu_de']}. {t['mo_dau'] or ''} {t['noi_dung'] or ''}").strip()
    if len(chu) > 1200:
        chu = cat_gon(chu[max(0, bo_dau(chu).find(" ".join(tu)) - 400) if tu else 0:], 1200)
    return {"loai": "tin", "doan_id": -t["id"], "tin_id": t["id"], "ten": t["tieu_de"], "url": t["url"], "ngay": (t["ngay_dang"] or "")[:10],
            "nam_hoc": nam_hoc_cua(t["ngay_dang"]), "trang": None, "chu": chu}


def ten_tin(nam_hoc: str, toi_da: int) -> list[dict]:
    """Tên các tin bài của một năm học, mới nhất trước, để AI xem trường đã làm những việc gì (bài trùng, bài hỏng thì bỏ)."""
    n = int(nam_hoc[:4])
    with csdl.ket_noi() as c:
        try:
            ds = c.execute("SELECT id, tieu_de ten, substr(ngay_dang,1,10) ngay FROM tin_web WHERE ngay_dang>=? AND ngay_dang<? "
                           "AND loi IS NULL AND hong IS NULL AND trung IS NULL ORDER BY ngay_dang DESC, id DESC", (f"{n}-08-01", f"{n + 1}-08-01")).fetchall()
        except sqlite3.OperationalError:        # kho chưa từng đọc website trường
            return []
    return list({bo_dau(d["ten"]).strip(): dict(d) for d in reversed(ds)}.values())[::-1][:toi_da]


def nguon_tin(ids: list[int], tu_khoa: list[str]) -> list[dict]:
    """Các tin bài AI chỉ đúng tên, theo thứ tự AI nêu."""
    ra = []
    with csdl.ket_noi() as c:
        for i in ids:
            if t := c.execute("SELECT * FROM tin_web WHERE id=? AND loi IS NULL AND hong IS NULL", (i,)).fetchone():
                chu = bo_dau(f"{t['tieu_de']} {t['noi_dung'] or ''}")
                tu = next((x for x in (re.findall(r"[a-z0-9]+", bo_dau(k)) for k in tu_khoa) if x and " ".join(x) in chu), [])
                ra.append(_nguon(t, tu))
    return ra


def tim_tin(tu_khoa: list[str], cac_nam: list[str], toi_da: int = 4) -> list[dict]:
    """Tin bài khớp cụm từ (0 đồng, không gọi AI). cac_nam[0] là năm học của báo cáo, được ưu tiên."""
    diem, cum_cua = {}, {}
    cum_ten = [" ".join(tu) for tu in (re.findall(r"[a-z0-9]+", bo_dau(x)) for x in tu_khoa[:12]) if len(tu) > 1]
    with csdl.ket_noi() as c:
        try:
            for cum in tu_khoa[:12]:
                tu = re.findall(r"[a-z0-9]+", bo_dau(cum))[:8]
                if not tu:
                    continue
                for cau, he_so in ((f'"{" ".join(tu)}"', 2.0), (" AND ".join(f'"{t}"' for t in tu), 0.5)):
                    for r in c.execute("SELECT rowid, bm25(tin_tim) b FROM tin_tim WHERE tin_tim MATCH ? ORDER BY b LIMIT 60", (cau,)):
                        diem[r["rowid"]] = diem.get(r["rowid"], 0) + he_so * (1 + min(-r["b"], 10) / 10)
                        cum_cua.setdefault(r["rowid"], tu)
        except sqlite3.OperationalError:        # kho chưa từng đọc website trường
            return []
        ra = []
        for i, d in diem.items():
            t = c.execute("SELECT * FROM tin_web WHERE id=? AND loi IS NULL AND hong IS NULL", (i,)).fetchone()
            nam = nam_hoc_cua(t["ngay_dang"]) if t else ""
            if not t or nam not in cac_nam:
                continue
            ten = f" {' '.join(re.findall(r'[a-z0-9]+', bo_dau(t['tieu_de'])))} "
            he_so = (1.3 if nam == cac_nam[0] else 1) * (1.5 if any(f" {x} " in ten for x in cum_ten) else 1)   # tên bài nói đúng việc này
            ra.append((d * he_so, _nguon(t, cum_cua[i])))
    return [x for _, x in sorted(ra, key=lambda x: (-x[0], -x[1]["tin_id"]))[:toi_da]]


def anh_cua_tin(tin_id: int) -> list[dict]:
    with csdl.ket_noi() as c:
        return [dict(r) for r in c.execute("SELECT id, url, hong FROM anh_web WHERE tin_id=? ORDER BY thu_tu", (tin_id,))]


# ---------- cho trang web ----------

def tong_quan() -> dict:
    with csdl.ket_noi() as c:
        r = c.execute("""SELECT COUNT(*) bai, SUM(so_anh > 0) tin_anh, SUM(so_anh = 0) van_ban FROM tin_web WHERE trung IS NULL""").fetchone()
        a = c.execute("SELECT COUNT(*) so, COALESCE(SUM(co_byte),0) byte, SUM(duong_dan IS NOT NULL) cu, SUM(hong IS NOT NULL) hong "
                      "FROM anh_web").fetchone()
        th = c.execute("SELECT COUNT(*) FROM tin_web WHERE hong IS NOT NULL").fetchone()[0]
        muc = [r[0] for r in c.execute("SELECT ten FROM web_muc WHERE chon=1 ORDER BY thu_tu")]
        lan = c.execute("SELECT * FROM web_lan WHERE xong IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    return {"bai": r["bai"] or 0, "tin_anh": r["tin_anh"] or 0, "van_ban": r["van_ban"] or 0,
            "anh": a["so"] or 0, "anh_cu": a["cu"] or 0, "byte": a["byte"], "anh_hong": a["hong"] or 0, "tin_hong": th, "muc": muc,
            "lan_cuoi": dict(lan) if lan else None}


def danh_sach_tin(chi_anh: bool = True, tim: str = "", trang_so: int = 1, mot_trang: int = 20, chi_hong: bool = False):
    dk, ts = ["trung IS NULL"], []
    if chi_hong:
        dk.append("(hong IS NOT NULL OR id IN (SELECT tin_id FROM anh_web WHERE hong IS NOT NULL))")
    elif chi_anh:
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
                "SELECT id, url, hong FROM anh_web WHERE tin_id=? ORDER BY hong IS NOT NULL, thu_tu LIMIT 4", (h["id"],))]
            d["anh_hong"] = c.execute("SELECT COUNT(*) FROM anh_web WHERE tin_id=? AND hong IS NOT NULL", (h["id"],)).fetchone()[0]
            ra.append(d)
    return ra, tong


def lay_anh(anh_id: int):
    with csdl.ket_noi() as c:
        return c.execute("SELECT * FROM anh_web WHERE id=?", (anh_id,)).fetchone()
