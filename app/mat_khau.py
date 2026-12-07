"""Băm mật khẩu bằng scrypt (thư viện chuẩn của Python, không cần cài thêm)."""
import hashlib
import hmac
import os


def bam(mat_khau: str) -> str:
    muoi = os.urandom(16)
    h = hashlib.scrypt(mat_khau.encode(), salt=muoi, n=2**14, r=8, p=1)
    return f"scrypt${muoi.hex()}${h.hex()}"


def kiem_tra(mat_khau: str, chuoi_bam: str) -> bool:
    try:
        _, muoi, h = chuoi_bam.split("$")
    except ValueError:
        return False
    thu = hashlib.scrypt(mat_khau.encode(), salt=bytes.fromhex(muoi), n=2**14, r=8, p=1)
    return hmac.compare_digest(thu.hex(), h)
