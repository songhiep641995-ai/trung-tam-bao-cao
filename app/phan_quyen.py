"""Phân quyền: một bảng duy nhất ghi VAI TRÒ nào được làm VIỆC gì.

Mọi trang của website đều hỏi bảng này (qua hàm yeu_cau trong main.py),
nên muốn đổi quyền chỉ cần sửa ở đây, không phải tìm khắp nơi.
Website kiểm quyền ở phía máy chủ: ẩn nút trên menu chỉ để gọn mắt, không phải để bảo vệ.
"""

VAI_TRO = {
    "giao_vien": "Giáo viên",
    "bgh": "Ban giám hiệu",
    "quan_tri": "Quản trị",
}

TAT_CA = set(VAI_TRO)
QUAN_LY = {"bgh", "quan_tri"}

QUYEN = {
    # Lập báo cáo bằng Hermes (giao việc, tiến độ, chờ duyệt, báo cáo đã duyệt)
    "bao_cao": QUAN_LY,
    # Kho hồ sơ (xây ở các giai đoạn sau)
    "nop_ho_so": TAT_CA,
    "hoi_kho": TAT_CA,
    "xem_toan_kho": QUAN_LY,       # giáo viên chỉ xem hồ sơ mình nộp và hồ sơ chung
    "quan_ly_kho": QUAN_LY,        # sửa tên, ẩn, xóa, xem ai chưa nộp
    "lay_so_lieu": QUAN_LY,
    "xem_nhat_ky": QUAN_LY,
    # Hệ thống
    "quan_ly_tai_khoan": {"quan_tri"},
}


def co_quyen(tai_khoan, viec: str) -> bool:
    """tai_khoan là một dòng của bảng tai_khoan (hoặc None khi chưa đăng nhập)."""
    if not tai_khoan or not tai_khoan["hoat_dong"]:
        return False
    return tai_khoan["vai_tro"] in QUYEN[viec]


def ten_vai_tro(ma: str) -> str:
    return VAI_TRO.get(ma, ma)
