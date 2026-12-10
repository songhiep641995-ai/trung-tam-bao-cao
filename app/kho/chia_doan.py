"""Khâu 6 – cắt chữ thành đoạn khoảng 800 ký tự (cắt ở chỗ xuống dòng hoặc hết câu), giữ số trang.

Đoạn nhỏ thì tìm chính xác hơn và gửi AI ít chữ hơn (tiết kiệm token).
"""
import re

CO_DOAN = 800


def _cat_dong_dai(dong: str) -> list[str]:
    if len(dong) <= CO_DOAN:
        return [dong]
    ra, hien = [], ""
    for cau in re.split(r"(?<=[.;!?])\s+", dong):
        while len(cau) > CO_DOAN:          # câu quá dài: cắt ở khoảng trắng
            vi_tri = cau.rfind(" ", 0, CO_DOAN) if " " in cau[:CO_DOAN] else CO_DOAN
            ra.append(cau[:vi_tri])
            cau = cau[vi_tri:].strip()
        if len(hien) + len(cau) + 1 > CO_DOAN and hien:
            ra.append(hien)
            hien = cau
        else:
            hien = f"{hien} {cau}".strip()
    if hien:
        ra.append(hien)
    return ra


def chia(trang: list[tuple[int | None, str]]) -> list[tuple[int | None, str]]:
    doan = []
    for so_trang, chu in trang:
        hien = ""
        for dong in chu.splitlines():
            for manh in _cat_dong_dai(dong):
                if len(hien) + len(manh) + 1 > CO_DOAN and hien:
                    doan.append((so_trang, hien))
                    hien = manh
                else:
                    hien = f"{hien}\n{manh}" if hien else manh
        if hien:
            doan.append((so_trang, hien))
    return doan
