"""Khâu 5 – đọc thông tin văn bản và đặt tên. Chỉ dùng quy tắc, không gọi AI.

Văn bản hành chính theo Nghị định 30/2020/NĐ-CP có các phần cố định:
  "Số: 460/KH-ĐĐ"                         -> số hiệu, loại (KH), cơ quan (ĐĐ)
  "Hà Nội, ngày 15 tháng 10 năm 2026"     -> ngày
  "KẾ HOẠCH" + dòng trích yếu bên dưới   -> tiêu đề
  "năm học 2026-2027"                     -> năm học
Không đọc được thì lấy từ tên tệp gốc (nhiều trường đã đặt tên kiểu "460-KH-ĐĐ Ke-hoach-...").

Tên lưu:     460-KH-ĐĐ Ke-hoach-to-chuc-Ngay-hoi-doc-sach-nam-hoc-2026-2027
Tên hiển thị: 460/KH-ĐĐ Kế hoạch tổ chức Ngày hội đọc sách năm học 2026-2027
"""
import os
import re

from .chu import bo_dau, chuan, slug

LOAI_VAN_BAN = {
    "KẾ HOẠCH": "KH", "BÁO CÁO": "BC", "QUYẾT ĐỊNH": "QĐ", "THÔNG BÁO": "TB", "TỜ TRÌNH": "TTr",
    "BIÊN BẢN": "BB", "HƯỚNG DẪN": "HD", "CHƯƠNG TRÌNH": "CTr", "ĐỀ ÁN": "ĐA", "PHƯƠNG ÁN": "PA",
    "QUY CHẾ": "QC", "QUY ĐỊNH": "QyĐ", "GIẤY MỜI": "GM", "DANH SÁCH": "DS", "NGHỊ QUYẾT": "NQ",
    "THÔNG TƯ": "TT", "CÔNG VĂN": "CV", "GIẤY GIỚI THIỆU": "GGT", "BẢN CAM KẾT": "CK", "KẾT LUẬN": "KL",
    "CHỈ THỊ": "CT", "THÔNG CÁO": "TC", "DỰ ÁN": "DA", "HỢP ĐỒNG": "HĐ", "CÔNG ĐIỆN": "CĐ", "BẢN GHI NHỚ": "BGN",
    "BẢN THỎA THUẬN": "BTT", "GIẤY ỦY QUYỀN": "GUQ", "GIẤY NGHỈ PHÉP": "GNP", "PHIẾU GỬI": "PG", "PHIẾU CHUYỂN": "PC",
    "PHIẾU BÁO": "PB",   # đủ tên loại theo NĐ 30/2020, Phụ lục III
    "THƯ MỤC": "TM", "PHIẾU": "PH", "BẢN TỰ ĐÁNH GIÁ": "TĐG", "BÁO CÁO TỰ ĐÁNH GIÁ": "BC",
}
_LOAI_SAP = sorted(LOAI_VAN_BAN, key=len, reverse=True)

HOA = "A-ZĐÀ-Ỹ"   # gồm chữ hoa có dấu
# "Số:" viết kiểu nào cũng nhận (Số, SỐ, sỐ – bản quét OCR hay lẫn hoa thường).
RE_SO_HIEU = re.compile(
    rf"(?<![\w])[Ss][ốôỐÔoO]\s*(?:hiệu|HIỆU)?\s*[:.]?\s*(\d{{1,5}}[a-z]?)\s*/\s*((?:\d{{4}}\s*/\s*)?[{HOA}][{HOA}a-zđ]{{0,7}}(?:\s*-\s*[{HOA}0-9][{HOA}0-9a-zđ]{{0,14}}){{0,3}})")
# "Kế hoạch số 302/KH-ĐĐ", "Công văn số ..." là văn bản được NHẮC TỚI, không phải số hiệu của chính văn bản.
RE_NHAC_TOI = re.compile(r"(hoạch|bản|định|báo|tư|văn|trình|thị|lệnh|quyết|luật|dẫn|mời|kiến)\s*$", re.I)
RE_SO_HIEU_TEN_TEP = re.compile(rf"^(\d{{1,5}})\s*[-_/]\s*([{HOA}][{HOA}a-z]{{0,7}})\s*[-_]\s*([{HOA}0-9]{{1,15}})(?=[\s_.-]|$)")
# Tên tệp chỉ có số + loại: "361-KH tổ chức ..." → cơ quan lấy từ văn bản khác cùng loại trong bài (302/KH-ĐĐ).
RE_SO_HIEU_TEN_TEP_2 = re.compile(rf"^(\d{{1,5}})\s*[-_/]\s*({'|'.join(sorted(set(LOAI_VAN_BAN.values()), key=len, reverse=True))})(?=[\s_.]|$)")
RE_NGAY = re.compile(r"ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})", re.I)
RE_NAM_HOC = re.compile(r"năm\s*học\s*:?\s*(\d{4})\s*[-–—/]\s*(\d{4})", re.I)
RE_NAM_HOC_KHONG_DAU = re.compile(r"(?<!\d)(20\d\d)\s*[-–_]\s*(20\d\d)(?!\d)")
BO_QUA_SAU_TIEU_DE = re.compile(r"^(Căn cứ|Thực hiện\s+(?:các\s+)?(?:kế hoạch|công văn|quyết định|thông tư|nghị|chỉ thị|văn bản|hướng dẫn|số)|Kính gửi|Phần|Điều|[IVX]+\.|\d+[.)]|[-–—_•*+]|Số\b|Hà Nội|TRƯỜNG|UBND)", re.I)
RE_CAP_TREN = re.compile(r"^(UBND|SGD|BGD|PGD|TU|HU|QU|BCH|BTG|BCĐ|CĐ|LĐLĐ|ĐTN|HĐND|TW)")
# Dòng sau trích yếu đã sang phần khác: "PHẦN 1." (quét ra "PHẢN"), "HIỆU TRƯỞNG TRƯỜNG..." của quyết định.
# So khớp trên chữ đã bỏ dấu để chịu được dấu đọc sai.
RE_DONG_DUNG_KD = re.compile(r"^(PHAN\s+(\d+|[IVX]+)\b|HIEU TRUONG\b|CHU TICH\b|GIAM DOC\b|TRUONG PHONG\b)", re.I)
# Câu thân bài dính vào cuối trích yếu ("... năm học 2026-2027 _ Căn cứ Kế hoạch số 302...") → cắt bỏ.
RE_DUOI_THAN_BAI = re.compile(r"(?:\s*[_–—]+\s*(?:Căn cứ|Thực hiện|Kính gửi|[Cc]ăn cứ|[Tt]hực hiện)|\s+Căn cứ)\b.*$")


def _cau(s: str) -> str:
    """'TỔ CHỨC NGÀY HỘI' -> 'Tổ chức ngày hội' (chữ đầu hoa, còn lại thường) khi cả dòng viết hoa."""
    if s and s.upper() == s:
        s = s.lower()
    return s[:1].upper() + s[1:] if s else s


def _hop_le_nam_hoc(a: str, b: str) -> str | None:
    return f"{a}-{b}" if int(b) == int(a) + 1 else None


# "Số: ñ32/KH-ĐĐ": số viết tay OCR đọc không ra, nhưng ký hiệu in sau dấu "/" vẫn chắc.
RE_SO_HIEU_MO = re.compile(
    rf"(?<![\w])[Ss][ốôỐÔoO]\s*[:.]?\s*(\S{{0,6}}?)\s*/\s*([{HOA}][{HOA}a-zđ]{{0,7}}(?:\s*-\s*[{HOA}0-9][{HOA}0-9a-zđ]{{0,14}}){{1,3}})")
# Câu nhắc tới văn bản khác ("Căn cứ Kế hoạch số 385/KH-UBND ngày 17 tháng 07 năm 2023") không phải của chính văn bản.
RE_CAU_CAN_CU = re.compile(r"(căn cứ|thực hiện|theo|số\s*\S+\s*/)", re.I)


RE_DONG_NGAY_KY = re.compile(r"[A-ZĐ][^\n,]{1,30},\s*ngày\s", re.I)


def _phan_dau(chu: str) -> str:
    """Phần đầu văn bản (quốc hiệu, tên cơ quan, "Số:", "Tân Hòa, ngày..."), dừng ở dòng tên loại văn bản
    ("KẾ HOẠCH"...) hoặc dòng "Căn cứ" đầu tiên. Số hiệu và ngày ký CHỈ nằm ở đây (NĐ 30/2020).
    PDF có lớp chữ đôi khi đặt dòng "Số:" / "Tân Hòa, ngày" sau tiêu đề → nhặt thêm các dòng đó."""
    ra, het = [], False
    for i, d in enumerate(chu[:4000].splitlines()):
        d = chuan(d)
        if not het and i < 14 and not (_loai_cua_dong(d) or re.match(r"^(Căn cứ|Thực hiện|Kính gửi)", d, re.I)):
            ra.append(d)
            continue
        het = True
        if re.match(r"^S[ốôo]\s*:", d) or (RE_DONG_NGAY_KY.match(d) and not RE_CAU_CAN_CU.search(d)):
            ra.append(d)
    return "\n".join(ra)


_MA_LOAI = set(LOAI_VAN_BAN.values())


def _chuan_ky_hieu(ky: str) -> str:
    """Bản quét hay nhân đôi chữ cuối mã loại ("QĐĐ-ĐĐ" → "QĐ-ĐĐ")."""
    dau, _, sau = ky.partition("-")
    if dau not in _MA_LOAI and len(dau) > 1 and dau[-1] == dau[-2] and dau[:-1] in _MA_LOAI:
        dau = dau[:-1]
    return dau + ("-" + sau if sau else "")


def _so_hieu_trong(dau: str):
    """(số, ký hiệu) từ dòng "Số:" ở phần đầu. Số có thể None nếu viết tay đọc không ra."""
    m = next((m for m in RE_SO_HIEU.finditer(dau) if not RE_NHAC_TOI.search(dau[max(0, m.start() - 15):m.start()])), None)
    if m:
        return m.group(1), _chuan_ky_hieu(re.sub(r"\s+", "", m.group(2)))
    m = next((m for m in RE_SO_HIEU_MO.finditer(dau) if not RE_NHAC_TOI.search(dau[max(0, m.start() - 15):m.start()])), None)
    if m:
        so = m.group(1) if m.group(1).isdigit() else None
        return so, _chuan_ky_hieu(re.sub(r"\s+", "", m.group(2)))
    return None, None


def doc(chu: str, ten_goc: str, goi_y: str = "", goc_trai: str = "") -> dict:
    """Đọc số hiệu, loại, cơ quan, ngày, năm học, tiêu đề từ chữ của văn bản.
    goc_trai: chữ OCR riêng góc trên bên trái trang 1 (nơi duy nhất ghi "Số: .../KH-ĐĐ") – có thì tin hơn cả trang.
    Tiêu đề lấy theo thứ tự: dòng loại văn bản + trích yếu (NĐ30) → gợi ý của tệp (tiêu đề trang web,
    trang chiếu đầu, tên bảng Excel) → tên tệp gốc."""
    dau = chu[:4000]
    phan_dau = _phan_dau(chu)
    goc_ten = os.path.splitext(ten_goc)[0]
    kq = {"so_hieu": None, "loai": None, "co_quan": None, "ngay": None, "nam_hoc": None, "tieu_de": None,
          "so_can_kiem": False}

    # Số hiệu: chỉ ở góc trên trái (dòng "Số:"), không bao giờ lấy số của văn bản được nhắc tới trong thân bài.
    so, ky_hieu = _so_hieu_trong(goc_trai) if goc_trai else (None, None)
    so_ca_trang, ky_ca_trang = _so_hieu_trong(phan_dau)
    if not ky_hieu:
        so, ky_hieu = so_ca_trang, ky_ca_trang
    elif ky_ca_trang and ky_ca_trang != ky_hieu and bo_dau(ky_ca_trang) == bo_dau(ky_hieu) \
            and ky_ca_trang.count("Đ") > ky_hieu.count("Đ"):
        ky_hieu = ky_ca_trang     # OCR hay đọc mất nét ngang của Đ ("KH-ĐD"), hiếm khi thêm nét: lấy bản nhiều Đ hơn
    m_tep = RE_SO_HIEU_TEN_TEP.match(goc_ten.strip()) or RE_SO_HIEU_TEN_TEP_2.match(goc_ten.strip())
    so_tep = m_tep.group(1) if m_tep else None
    if ky_hieu:
        if so and so_tep and so != so_tep:
            # Số viết tay: OCR và tên tệp (hệ thống ký số đặt) khác nhau → tin tên tệp, đánh dấu để AI xem ảnh góc
            kq["so_can_kiem"] = True
            so = so_tep
        elif not so:
            kq["so_can_kiem"] = True
            so = so_tep
        phan = [p for p in ky_hieu.split("/") if not p.isdigit()][-1].split("-")
        kq["loai"], kq["co_quan"] = phan[0], "-".join(phan[1:]) or None
        if so:
            kq["so_hieu"] = f"{so}/{ky_hieu}"
    elif m := RE_SO_HIEU_TEN_TEP.match(goc_ten.strip()):
        kq["so_hieu"] = f"{m.group(1)}/{m.group(2)}-{m.group(3)}"
        kq["loai"], kq["co_quan"] = m.group(2), m.group(3)
    elif m := RE_SO_HIEU_TEN_TEP_2.match(goc_ten.strip()):
        so, loai = m.group(1), m.group(2)
        cq = re.search(rf"/\s*{loai}\s*-\s*([{HOA}][{HOA}0-9]{{0,14}})", phan_dau)
        if not cq:
            # Văn bản cùng loại được nhắc trong bài thường của chính trường ("Căn cứ Kế hoạch số 302/KH-ĐĐ"),
            # nhưng bỏ văn bản cấp trên (385/KH-UBND, 11980/KH-SGDĐT...) để không gán nhầm cơ quan.
            cq = next((c for c in re.finditer(rf"/\s*{loai}\s*-\s*([{HOA}][{HOA}0-9]{{0,14}})", dau)
                       if not RE_CAP_TREN.match(c.group(1))), None)
        kq["so_hieu"] = f"{so}/{loai}-{cq.group(1)}" if cq else f"{so}/{loai}"
        kq["loai"], kq["co_quan"] = loai, cq.group(1) if cq else None

    # Ngày ký: dòng "Tân Hòa, ngày ... tháng ... năm ..." ở phần đầu; không lấy ngày của văn bản Căn cứ.
    kq["ngay"] = _ngay(phan_dau) or _ngay(dau, bo_can_cu=True)

    tieu_de, loai_doc = _tim_tieu_de(chu)
    if loai_doc == "CÔNG VĂN":
        kq["loai"] = "CV"          # số hiệu công văn ghi tên đơn vị (102/THĐĐ-VP), không ghi loại
    elif loai_doc and not kq["loai"]:
        kq["loai"] = LOAI_VAN_BAN[loai_doc]
    if tieu_de and loai_doc and loai_doc != "CÔNG VĂN":
        tieu_de = _uu_tien_ten_tep(tieu_de, loai_doc, goc_ten)
    if not tieu_de and goi_y:
        tieu_de = _cau(chuan(goi_y))
    if not tieu_de:
        tieu_de = _tieu_de_tu_ten_tep(goc_ten)
    kq["tieu_de"] = tieu_de

    for nguon in (tieu_de or "", dau):
        m = RE_NAM_HOC.search(nguon)
        if m and _hop_le_nam_hoc(m.group(1), m.group(2)):
            kq["nam_hoc"] = _hop_le_nam_hoc(m.group(1), m.group(2))
            break
    if not kq["nam_hoc"]:
        m = RE_NAM_HOC_KHONG_DAU.search(goc_ten)
        if m and _hop_le_nam_hoc(m.group(1), m.group(2)):
            kq["nam_hoc"] = _hop_le_nam_hoc(m.group(1), m.group(2))
    if not kq["nam_hoc"] and kq["ngay"]:
        n, th = int(kq["ngay"][:4]), int(kq["ngay"][5:7])
        kq["nam_hoc"] = f"{n}-{n + 1}" if th >= 8 else f"{n - 1}-{n}"   # năm học bắt đầu tháng 8, 9
    return kq


def _ngay(chu: str, bo_can_cu: bool = False) -> str | None:
    for m in RE_NGAY.finditer(chu):
        if bo_can_cu:
            dong = chu[:m.start()].rsplit("\n", 1)[-1]
            truoc = (chu[max(0, m.start() - 200):m.start()].rsplit(".", 1)[-1] + " " + dong)
            if RE_CAU_CAN_CU.search(truoc):
                continue
        d, th, n = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= d <= 31 and 1 <= th <= 12 and 1990 <= n <= 2100:
            return f"{n:04d}-{th:02d}-{d:02d}"
    return None


def _loai_cua_dong(d: str) -> str | None:
    """Tên loại văn bản ở đầu một dòng viết HOA, nhận cả bản quét đọc sai dấu hoặc dính chữ
    ("KẺ HOẠCH", "KÉ HOẠCH", "_—__ BÁOCÁO." → KẾ HOẠCH / BÁO CÁO)."""
    return _tach_loai(d)[0]


def _tach_loai(d: str) -> tuple[str | None, str]:
    """(loại văn bản, phần còn lại của dòng sau tên loại)."""
    if not d or d.upper() != d:
        return None, ""
    d2 = re.sub(r"^[\W_]+", "", d)
    if bo_dau(d2) == d2.lower():
        # Dòng không có dấu ("THONG BAO") là chữ gõ không dấu, không phải bản quét đọc sai dấu → không coi là tên loại.
        return None, ""
    gon = re.sub(r"\s+", "", bo_dau(d2).upper())
    for l in _LOAI_SAP:
        lg = bo_dau(l).upper().replace(" ", "")
        if gon.startswith(lg) and (len(gon) == len(lg) or not gon[len(lg)].isalpha()):
            dem, i = 0, 0                      # cắt đúng số chữ cái của tên loại trong dòng gốc
            while i < len(d2) and dem < len(lg):
                if not d2[i].isspace():
                    dem += 1
                i += 1
            return l, d2[i:]
    return None, ""


def _la_hoa(d: str) -> bool:
    """Dòng toàn chữ HOA (có ít nhất một chữ cái)."""
    return d.upper() == d and any(c.isalpha() for c in d)


def _ha_chu(d: str) -> str:
    """Hạ chữ thường một dòng HOA, nhưng giữ số La Mã sau "học kỳ", "phần"... (HỌC KỲ I → học kỳ I)."""
    d = d.lower()
    return re.sub(r"\b(kỳ|kì|phần|chương|đợt|giai đoạn|khóa|khoá) (i{1,3}|iv|v|vi{1,3}|ix|x)\b",
                  lambda m: f"{m.group(1)} {m.group(2).upper()}", d)


def _tim_tieu_de(chu: str) -> tuple[str | None, str | None]:
    dong = [chuan(d) for d in chu.splitlines()[:80]]
    for i, d in enumerate(dong):
        if not d or len(d) > 200:
            continue
        # Công văn: "V/v ..."
        m = re.match(r"^V/v[:.]?\s*(.+)", d)
        if m:
            return "Công văn V/v " + m.group(1).strip(), "CÔNG VĂN"
        loai, con_lai = _tach_loai(d)
        if not loai:
            continue
        phan_sau_loai = con_lai.strip(" :.-–")
        tiep = []
        for d2 in dong[i + 1:i + 4]:
            if (not d2 or BO_QUA_SAU_TIEU_DE.match(d2) or RE_DONG_DUNG_KD.match(bo_dau(d2))
                    or d2.startswith("(") or len(d2) > 200):
                break
            # Trích yếu viết HOA thì chỉ nối các dòng HOA tiếp theo; gặp dòng chữ thường là đã sang thân bài.
            if tiep and _la_hoa(tiep[0]) and not _la_hoa(d2):
                break
            # Trích yếu không có dấu chấm cuối; dòng kết thúc bằng dấu chấm là câu của thân bài.
            if not _la_hoa(d2) and d2.rstrip().endswith((".", ";", ":")):
                break
            tiep.append(d2)
        phan = ([phan_sau_loai] if phan_sau_loai else []) + tiep
        if not phan:
            return _cau(loai), loai
        # Dòng viết HOA → chữ thường; dòng thường chỉ hạ chữ cái đầu ("Về việc" → "về việc").
        phan = [_ha_chu(p) if _la_hoa(p) else p for p in phan]
        trich_yeu = RE_DUOI_THAN_BAI.sub("", " ".join(phan)).strip(" _–—-")
        trich_yeu = trich_yeu[:1].lower() + trich_yeu[1:]
        return f"{_cau(loai)} {trich_yeu}", loai
    return None, None


def _uu_tien_ten_tep(tieu_de: str, loai_doc: str, goc_ten: str) -> str:
    """Bản quét: trích yếu OCR hay sai chữ ("xây dự ng „ THƯỚGG học xanh"). Nếu tên tệp do người/hệ thống ký số gõ
    có dấu tiếng Việt và cùng nội dung (≥ 70% từ trùng khi bỏ dấu) thì lấy tên tệp làm trích yếu cho đúng chính tả."""
    from difflib import SequenceMatcher
    ten = _tieu_de_tu_ten_tep(goc_ten)
    if not ten or bo_dau(ten) == ten.lower():          # tên tệp không dấu (Ke-hoach-...) thì không dùng
        return tieu_de
    tu_loai = bo_dau(loai_doc).split()
    tu_ten = bo_dau(ten).split()
    if tu_ten[:len(tu_loai)] == tu_loai:               # "Kế hoạch tổ chức..." → bỏ chữ loại ở đầu
        ten = " ".join(ten.split()[len(tu_loai):])
        tu_ten = tu_ten[len(tu_loai):]
    tu_ocr = bo_dau(tieu_de).split()[len(tu_loai):]
    if len(tu_ten) < 4 or SequenceMatcher(None, tu_ocr, tu_ten).ratio() < 0.7:
        return tieu_de
    # OCR đọc đúng từng chữ (có dấu) thì giữ OCR: còn nguyên dấu câu, ngoặc kép mà tên tệp không có.
    if set(re.findall(r"\w+", tieu_de.lower())) <= set(re.findall(r"\w+", f"{loai_doc} {ten}".lower())):
        return tieu_de
    return f"{_cau(loai_doc)} {ten[:1].lower() + ten[1:]}"


def _tieu_de_tu_ten_tep(goc_ten: str) -> str:
    t = RE_SO_HIEU_TEN_TEP.sub("", goc_ten.strip()).strip(" -_")
    t = RE_SO_HIEU_TEN_TEP_2.sub("", t).strip(" -_")
    t = re.sub(r"\.signed$", "", t, flags=re.I)
    t = re.sub(r"(?<!\d)[-_]+|[-_]+(?!\d)", " ", t)   # giữ gạch nối giữa hai số (2026-2027)
    t = chuan(t)
    return t[:1].upper() + t[1:] if t else goc_ten


def dat_ten(thong_tin: dict) -> tuple[str, str]:
    """Trả về (tên hiển thị, tên lưu không đuôi)."""
    so_hieu, tieu_de = thong_tin.get("so_hieu"), (thong_tin.get("tieu_de") or "Hồ sơ").strip()
    hien_thi = f"{so_hieu} {tieu_de}" if so_hieu else tieu_de
    luu = slug(tieu_de)
    if so_hieu:
        luu = f"{so_hieu.replace('/', '-')} {luu}"
    return hien_thi[:300], luu


def thu_muc_luu(thong_tin: dict) -> str:
    """Thư mục con trong /data/kho/goc: <năm học>/<loại>."""
    nam_hoc = thong_tin.get("nam_hoc") or "chua-ro-nam-hoc"
    loai = slug(bo_dau(thong_tin.get("loai") or "khac"), 20)
    return f"{nam_hoc}/{loai}"
