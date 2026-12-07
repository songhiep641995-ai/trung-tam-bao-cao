"""Điền BẢNG CHÉO trong mẫu Excel từ số liệu dạng danh sách (CSV), theo một tệp đối chiếu JSON.

Dùng cho mẫu kiểu "hàng = lớp/khối/đơn vị, cột = môn/chỉ tiêu" (rất phổ biến ở báo cáo trường).
AI chỉ cần viết tệp đối chiếu (ngắn, dễ duyệt); việc tính và điền do script làm, không sai số.

  dien_bang_cheo.py <mẫu.xlsx> <số-liệu.csv> <đối-chiếu.json> <ra.xlsx> [--thu]

  --thu : chỉ kiểm tra đối chiếu, không ghi tệp.

Đối chiếu JSON (ví dụ):
{
  "trang_tinh": "Tháng 10",                 (tùy chọn, mặc định trang đầu)
  "cot_khoa_hang": "B",                     cột trong mẫu chứa khóa hàng (VD lớp "1/1")
  "khoa_hang": "lop",                       cột CSV ứng với khóa hàng
  "khoa_cot": "mon",                        cột CSV ứng với khóa cột
  "nhom": [                                 mỗi bảng con trong mẫu
    {"hang": "7-26", "cot": {"Toán": "C", "Tiếng Việt": "E"}},
    {"hang": "29-39", "cot": {"Toán": "C", "Mĩ thuật": "O"}, "bo_qua": ["Đạo đức"]}
  ],                                        "bo_qua" trong nhóm: khóa không có cột ở RIÊNG nhóm này
  "chi_tieu": [                             các cột con của mỗi khóa cột, tính từ cột gốc
    {"lech": 0, "tu": "bai_giang_hoan_thanh", "mau": "bai_giang_tong", "dinh_dang": "0.00%"},
    {"lech": 1, "tu": "bai_tap_hoan_thanh",   "mau": "bai_tap_tong",   "dinh_dang": "0.00%"}
  ],                                        (không có "mau" thì điền nguyên giá trị "tu")
  "khi_mau_0": "–",                         ghi gì khi mẫu số = 0
  "bo_qua": ["Hoạt động trải nghiệm"]       khóa cột không có cột ở BẤT KỲ nhóm nào
  Một môn có thể mang tên khác nhau theo khối: liệt kê đủ các tên trong "cot" của nhóm, đừng đoán;
  "--thu" sẽ báo khóa còn thiếu theo từng nhóm và cột đã khai báo mà không nhận được số nào.
}
"""
import csv
import json
import sys
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import column_index_from_string, get_column_letter

NHAN = "BẢN NHÁP – CHƯA DUYỆT"


def so(x):
    x = str(x).strip().replace(".", "").replace(",", ".") if isinstance(x, str) and x.count(",") == 1 else str(x).strip()
    return float(x) if "." in x else int(x)


def main():
    mau, tep_csv, tep_dc, ra = sys.argv[1:5]
    thu = "--thu" in sys.argv
    dc = json.load(open(tep_dc, encoding="utf-8"))
    wb = load_workbook(mau)
    ws = wb[dc["trang_tinh"]] if dc.get("trang_tinh") else wb.active
    cot_khoa = column_index_from_string(dc["cot_khoa_hang"])

    # khóa hàng -> (số hàng, bảng cột của nhóm)
    hang_cua = {}
    da_map = set()          # mọi khóa cột có trong ít nhất một nhóm
    for nhom in dc["nhom"]:
        da_map.update(nhom["cot"])
        a, b = (int(v) for v in str(nhom["hang"]).split("-"))
        for r in range(a, b + 1):
            k = ws.cell(r, cot_khoa).value
            if k not in (None, ""):
                hang_cua[str(k).strip()] = (r, nhom["cot"], nhom["hang"], set(nhom.get("bo_qua", [])))

    bo_qua = set(dc.get("bo_qua", []))
    da_dien, trung, khong_hang, khong_cot, hang_co = {}, [], {}, {}, set()
    with open(tep_csv, encoding="utf-8-sig", newline="") as f:
        for dong in csv.DictReader(f):
            kh, kc = dong[dc["khoa_hang"]].strip(), dong[dc["khoa_cot"]].strip()
            if kh not in hang_cua:
                khong_hang[kh] = khong_hang.get(kh, 0) + 1
                continue
            r, bang_cot, ten_nhom, bo_qua_nhom = hang_cua[kh]
            if kc not in bang_cot:
                # bo_qua chỉ có tác dụng với khóa mà KHÔNG nhóm nào có cột;
                # khóa có cột ở nhóm khác mà thiếu ở nhóm này thì luôn báo (thường là gán nhầm tên theo khối)
                if kc not in bo_qua_nhom and (kc not in bo_qua or kc in da_map):
                    k2 = f"hàng {ten_nhom}: {kc}"
                    khong_cot[k2] = khong_cot.get(k2, 0) + 1
                continue
            hang_co.add(kh)
            goc = column_index_from_string(bang_cot[kc])
            for ct in dc["chi_tieu"]:
                c = goc + int(ct.get("lech", 0))
                o = f"{get_column_letter(c)}{r}"
                if "mau" in ct:
                    ms = so(dong[ct["mau"]])
                    v = dc.get("khi_mau_0", "–") if ms == 0 else so(dong[ct["tu"]]) / ms
                else:
                    v = so(dong[ct["tu"]])
                if o in da_dien:
                    trung.append(o)
                da_dien[o] = (v, ct.get("dinh_dang"))

    trong = sorted(k for k in hang_cua if k not in hang_co)
    # cột đã khai báo trong nhóm nhưng không nhận được số nào
    cot_trong = []
    for nhom in dc["nhom"]:
        a, b = (int(v) for v in str(nhom["hang"]).split("-"))
        for ten, cot in nhom["cot"].items():
            if not any(f"{cot}{r}" in da_dien for r in range(a, b + 1)):
                cot_trong.append(f"hàng {nhom['hang']}: cột {cot} ({ten})")
    bao_cao = {
        "so_o_dien": len(da_dien),
        "khoa_cot_khong_co_trong_doi_chieu": khong_cot,
        "khoa_hang_khong_co_trong_mau": khong_hang,
        "o_bi_ghi_2_lan": sorted(set(trung)),
        "hang_mau_khong_co_so_lieu": trong,
        "cot_khai_bao_nhung_khong_co_so": cot_trong,
    }
    print(json.dumps(bao_cao, ensure_ascii=False, indent=1))
    if thu:
        return
    for o, (v, fmt) in da_dien.items():
        ws[o].value = v
        if fmt and not isinstance(v, str):
            ws[o].number_format = fmt
        ws[o].alignment = Alignment(horizontal="center", vertical="center")
    dong = ws.max_row + 2
    ws.cell(dong, 1).value = NHAN
    ws.cell(dong, 1).font = Font(bold=True, color="C00000")
    wb.save(ra)
    print(f"DA_DIEN {len(da_dien)} -> {ra}")


if __name__ == "__main__":
    main()
