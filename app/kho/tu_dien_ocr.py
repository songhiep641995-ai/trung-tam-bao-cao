"""Từ điển sửa chữ OCR của trường (23/12/2026).

Tesseract hay đọc đúng chữ cái nhưng sai DẤU: "Đống Đa" → "Đồng Đa"/"ĐÔNG ĐA", "Tân Hòa" → "Tán Hoà",
"triển khai" → "triên khai", "kết quả" → "kết quá". Từ điển này giữ những cụm từ hay gặp trong hồ sơ của trường;
cụm nào trong bản OCR có CÙNG chữ cái (bỏ dấu giống hệt) nhưng khác dấu thì sửa về đúng cụm trong từ điển.

Chỉ nhận cụm từ hai chữ trở lên: một chữ đơn bỏ dấu ứng với nhiều chữ thật (về/vẻ/vế) nên không sửa.
Quản trị thêm cụm riêng ở trang Cài đặt AI (mỗi dòng một cụm), lưu trong cai-dat-ai.json khóa "tu_dien_ocr".
"""
import re
import unicodedata

from .chu import bo_dau

# Cụm từ hay gặp trong kế hoạch, báo cáo, quyết định của trường tiểu học (viết đúng chính tả, đúng hoa thường).
TU_MAC_DINH = """
Đống Đa
Tân Hòa
Tân Bình
Hồ Chí Minh
Thành phố Hồ Chí Minh
Ủy ban nhân dân
Cộng hòa xã hội chủ nghĩa Việt Nam
Độc lập
Tự do
Hạnh phúc
Tiểu học
Trường Tiểu học
Hiệu trưởng
Phó Hiệu trưởng
Ban Giám hiệu
Ban Chỉ đạo
Ban đại diện cha mẹ học sinh
Tổng phụ trách
Đội Thiếu niên Tiền phong
Sở Giáo dục và Đào tạo
Bộ Giáo dục và Đào tạo
Giáo dục và Đào tạo
Trường học xanh
Kế hoạch
Báo cáo
Quyết định
Thông báo
Tờ trình
Biên bản
Hướng dẫn
Nơi nhận
Căn cứ
thực hiện
triển khai
tổ chức
hoạt động
năm học
học sinh
giáo viên
nhân viên
cán bộ quản lý
phụ huynh
giáo dục
chủ nhiệm
thư viện
bán trú
kết quả
xây dựng
chất lượng
nhiệm vụ
thành viên
phân công
phối hợp
kiểm tra
đánh giá
an toàn
vệ sinh
thực phẩm
bảo vệ môi trường
trải nghiệm
""".strip().splitlines()

_BIEN_THE: dict[str, str] = {}      # chữ cái gốc (bỏ dấu, thường) → mọi biến thể có dấu, cả hoa và thường


def _lop_chu(ch: str) -> str:
    if not _BIEN_THE:
        tat_ca = "aàáảãạăằắẳẵặâầấẩẫậeèéẻẽẹêềếểễệiìíỉĩịoòóỏõọôồốổỗộơờớởỡợuùúủũụưừứửữựyỳýỷỹỵđ"
        for c in tat_ca + "bcdfghjklmnpqrstvwxz":
            g = bo_dau(c)
            _BIEN_THE[g] = _BIEN_THE.get(g, "") + c + c.upper()
    g = bo_dau(ch)
    if g in _BIEN_THE and len(g) == 1:
        return "[" + _BIEN_THE[g] + "]"
    return re.escape(ch)


def _mau(cum: str) -> str:
    return r"\s+".join("".join(_lop_chu(c) for c in tu) for tu in cum.split())


def chuan_danh_sach(dong: str) -> list[str]:
    """Đọc ô từ điển quản trị gõ: mỗi dòng một cụm, bỏ dòng trống, bỏ cụm một chữ."""
    ra = []
    for d in (dong or "").splitlines():
        d = unicodedata.normalize("NFC", " ".join(d.split()))
        if len(d.split()) >= 2 and len(d) <= 80 and d not in ra:
            ra.append(d)
    return ra[:500]


_DA_DUNG: dict[tuple, tuple] = {}


def _bien_dich(cac_cum: tuple):
    if cac_cum not in _DA_DUNG:
        # cụm dài trước để "Thành phố Hồ Chí Minh" thắng "Hồ Chí Minh"
        sap = sorted(cac_cum, key=len, reverse=True)
        theo_khoa = {bo_dau(c): c for c in reversed(sap)}
        mau = re.compile(r"(?<!\w)(?:" + "|".join(_mau(c) for c in sap) + r")(?!\w)")
        _DA_DUNG.clear()
        _DA_DUNG[cac_cum] = (mau, theo_khoa)
    return _DA_DUNG[cac_cum]


def _giu_kieu_chu(goc: str, dung: str) -> str:
    """Chỉ đổi DẤU, giữ nguyên hoa/thường và khoảng trắng của bản gốc ("ĐÔNG ĐA" → "ĐỐNG ĐA", "Triên khai" → "Triển khai")."""
    phan = re.split(r"(\s+)", goc)
    tu_dung = dung.split()
    tu_goc = phan[::2]
    if len(tu_goc) != len(tu_dung) or any(len(a) != len(b) for a, b in zip(tu_goc, tu_dung)):
        return goc
    ra = []
    for i, p in enumerate(phan):
        if i % 2:
            ra.append(p)
        else:
            ra.append("".join(d.upper() if g.isupper() else d.lower() for g, d in zip(p, tu_dung[i // 2])))
    return "".join(ra)


def sua(chu: str, them: list[str] | None = None) -> str:
    """Sửa dấu các cụm từ trong từ điển. Chữ nào không khớp cụm nào thì giữ nguyên."""
    if not chu:
        return chu
    cac_cum = tuple(TU_MAC_DINH + [c for c in (them or []) if c not in TU_MAC_DINH])
    mau, theo_khoa = _bien_dich(cac_cum)

    def thay(m):
        goc = m.group(0)
        dung = theo_khoa.get(bo_dau(" ".join(goc.split())))
        return _giu_kieu_chu(goc, dung) if dung else goc
    return mau.sub(thay, unicodedata.normalize("NFC", chu))


def sua_theo_cai_dat(chu: str) -> str:
    from . import ai
    return sua(chu, chuan_danh_sach(ai.cai_dat().get("tu_dien_ocr", "")))
