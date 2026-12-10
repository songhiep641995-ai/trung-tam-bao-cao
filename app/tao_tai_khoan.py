"""Tạo hoặc đổi mật khẩu tài khoản. Chạy trên VPS (trong container web):

    python -m app.tao_tai_khoan

Mật khẩu được gõ ẩn, không hiện trên màn hình và không lưu ở đâu ngoài dạng đã băm.
Dùng lệnh này để tạo tài khoản quản trị đầu tiên, hoặc cứu tài khoản quản trị bị quên mật khẩu / bị khóa.
Các tài khoản khác (giáo viên, BGH) quản trị tạo trên website, trang Tài khoản.
"""
import getpass

from . import db, mat_khau
from .phan_quyen import VAI_TRO


def _sua_chu(chuoi: str) -> str:
    """Terminal không đặt UTF-8 thì chữ có dấu bị hỏng; ghép lại cho đúng."""
    return chuoi.encode("utf-8", "surrogateescape").decode("utf-8", "replace")


def main():
    db.khoi_tao()
    ten = _sua_chu(input("Tên đăng nhập: ")).strip()
    ho_ten = _sua_chu(input("Họ và tên: ")).strip()
    vai_tro = input("Vai trò (giao_vien / bgh / quan_tri) [quan_tri]: ").strip() or "quan_tri"
    if vai_tro not in VAI_TRO:
        raise SystemExit("Vai trò không hợp lệ")
    mk = getpass.getpass("Mật khẩu (ít nhất 10 ký tự): ")
    if len(mk) < 10:
        raise SystemExit("Mật khẩu quá ngắn")
    if mk != getpass.getpass("Gõ lại mật khẩu: "):
        raise SystemExit("Hai lần gõ không khớp")
    db.luu_tai_khoan(ten, ho_ten, mat_khau.bam(mk), vai_tro)
    print(f"Đã lưu tài khoản {ten}.")


if __name__ == "__main__":
    main()
