"""Kiểm nhanh quy tắc đặt tên (không cần chạy website):  python thu-nghiem/kiem_dat_ten.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.kho import dat_ten

CA = [
    ("TRƯỜNG TIỂU HỌC ĐỐNG ĐA\nSố: 77/KH-ĐĐ\nKẾ HOẠCH\nCÔNG VIỆC THIẾT BỊ NĂM HỌC 2026-2027\nNội dung thân bài.",
     "77/KH-ĐĐ Kế hoạch công việc thiết bị năm học 2026-2027"),
    ("Số: 460/KH-ĐĐ\nKẾ HOẠCH\nTổ chức Ngày hội đọc sách\nnăm học 2026-2027\n",
     "460/KH-ĐĐ Kế hoạch tổ chức Ngày hội đọc sách năm học 2026-2027"),
    ("Số: 45/BC-THĐĐ\nBÁO CÁO\nSƠ KẾT HỌC KỲ I\nCÔNG TÁC THƯ VIỆN\nI. Đặc điểm chung",
     "45/BC-THĐĐ Báo cáo sơ kết học kỳ I công tác thư viện"),
]
loi = 0
for chu, mong in CA:
    ten = dat_ten.dat_ten(dat_ten.doc(chu, "x.docx", None))[0]
    dung = ten == mong
    loi += not dung
    print(("ĐẠT   " if dung else "TRƯỢT ") + ten + ("" if dung else f"   (mong đợi: {mong})"))
print("TẤT CẢ ĐẠT" if not loi else f"{loi} TRƯỢT")
sys.exit(1 if loi else 0)
