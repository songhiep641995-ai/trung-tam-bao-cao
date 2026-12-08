"""Quy trình cố định lập báo cáo từ mẫu: CHƯƠNG TRÌNH làm phần cơ bắp, AI chỉ suy luận chỗ cần suy luận.

  lap_bao_cao.py <thư mục việc> [--bo-qua-cong-thuc]      (VD /opt/data/viec/3)

Thư mục việc có dau-vao/ chứa một mẫu Excel (.xlsx) và một tệp số liệu (.csv).
Chương trình sẽ:
  1. Đọc mẫu và số liệu (không gọi AI).
  2. Thử các CÔNG THỨC ĐÃ DUYỆT trong cong-thuc/ (không gọi AI). Khớp hoàn toàn thì dùng luôn.
  3. Nếu chưa có công thức: gửi AI MỘT bản tóm tắt gọn (vài nghìn token) để AI lập công thức đối chiếu
     (tên trong số liệu -> cột trong mẫu). Chương trình kiểm tra; sai thì gửi lại đúng lỗi cho AI sửa (tối đa 3 lần).
  4. Tính và điền bằng chương trình (không làm tròn), tự kiểm tra tên môn ↔ tiêu đề cột, ghi bản nháp + ket-qua.json.

AI mặc định: Gemma 4 (mã nguồn mở) qua Google AI Studio, miễn phí. Đổi bằng biến môi trường:
  LBC_MO_HINH (mặc định gemma-4-31b-it), LBC_KHOA hoặc GOOGLE_API_KEY / GEMINI_API_KEY.
  LBC_DIA_CHI_OPENAI + LBC_KHOA: dùng nhà cung cấp kiểu OpenAI (VD OpenRouter) thay cho Google.
In ra một dòng cuối: KET_LUAN {json}.
"""
import csv
import glob
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

THU_MUC_KY_NANG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIEN_BANG_CHEO = os.path.join(THU_MUC_KY_NANG, "scripts", "dien_bang_cheo.py")
CONG_THUC = os.path.join(THU_MUC_KY_NANG, "cong-thuc")
SO_LAN_SUA_TOI_DA = 3


# ---------------------------------------------------------------- tiện ích
def bo_dau(s):
    s = unicodedata.normalize("NFD", str(s).replace("đ", "d").replace("Đ", "D"))
    return re.sub(r"[^a-z0-9 ]", " ", "".join(c for c in s if unicodedata.category(c) != "Mn").lower()).split()


def la_so(v):
    if isinstance(v, (int, float)):
        return True
    try:
        float(str(v).replace(",", "."))
        return True
    except ValueError:
        return False


def ghi_tien_do(thu_muc, buoc, ten, mo_ta):
    with open(os.path.join(thu_muc, "tien-do.txt"), "w", encoding="utf-8") as f:
        f.write(f"{buoc}|{ten}|{mo_ta}\n")


def ket_luan(**kq):
    print("KET_LUAN " + json.dumps(kq, ensure_ascii=False))
    sys.exit(0 if kq.get("trang_thai") == "cho_duyet" else 1)


# ---------------------------------------------------------------- đọc đầu vào
def tim_dau_vao(thu_muc):
    dv = os.path.join(thu_muc, "dau-vao")
    xlsx = sorted(glob.glob(os.path.join(dv, "*.xlsx")))
    csvs = sorted(glob.glob(os.path.join(dv, "*.csv")))
    yeu_cau = os.path.join(thu_muc, "yeu-cau.txt")
    if not xlsx and len(csvs) == 1 and os.path.exists(yeu_cau) and open(yeu_cau, encoding="utf-8").read().strip():
        import trich_loc   # không có mẫu: báo cáo lọc/trích theo lời yêu cầu, xuất Word
        trich_loc.main(thu_muc, csvs[0], yeu_cau)
    if len(xlsx) != 1 or len(csvs) != 1:
        ket_luan(trang_thai="khong_ap_dung",
                 ly_do=f"Cần đúng 1 mẫu .xlsx và 1 số liệu .csv trong dau-vao/ (đang có {len(xlsx)} xlsx, {len(csvs)} csv).")
    return xlsx[0], csvs[0]


def doc_csv(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def tom_tat_so_lieu(dong):
    cot = list(dong[0].keys())
    cot_chu = [c for c in cot if not all(la_so(d[c]) for d in dong)]
    cot_so = [c for c in cot if c not in cot_chu]
    gia_tri = {c: sorted({d[c].strip() for d in dong}) for c in cot_chu}
    return cot, cot_chu, cot_so, gia_tri


def tim_cot_khoa_hang(ws, cot_chu, gia_tri):
    """Tìm cột trong mẫu chứa nhiều giá trị khớp nhất với một cột chữ của số liệu (VD cột LỚP ↔ 'lop')."""
    tot = None
    for c in range(1, ws.max_column + 1):
        o = {}
        for r in range(1, ws.max_row + 1):
            v = ws.cell(r, c).value
            if v not in (None, ""):
                o[r] = str(v).strip()
        for k in cot_chu:
            khop = [r for r, v in o.items() if v in set(gia_tri[k])]
            if len(khop) >= 2 and (tot is None or len(khop) > len(tot[2])):
                tot = (c, k, khop)
    if not tot:
        return None
    c, k, khop = tot
    nhom, dau = [], khop[0]
    for a, b in zip(khop, khop[1:] + [None]):
        if b is None or b != a + 1:
            nhom.append((dau, a))
            dau = b
    return {"cot": get_column_letter(c), "khoa_hang": k, "nhom": nhom}


def tom_tat_mau(ws, goi_y):
    """Mô tả mẫu gọn: chỉ ô chữ, hàng lặp thì nén, hàng đối tượng thì gộp thành khoảng."""
    hang_doi_tuong = set()
    if goi_y:
        for a, b in goi_y["nhom"]:
            hang_doi_tuong.update(range(a, b + 1))
    dong = [f"Trang tính '{ws.title}', {ws.max_row} hàng x {ws.max_column} cột (đến cột {get_column_letter(ws.max_column)})."]
    gop = [str(m) for m in ws.merged_cells.ranges if m.max_row - m.min_row + m.max_col - m.min_col > 0]
    if gop:
        dong.append("Ô gộp: " + ", ".join(gop[:60]))
    for r in range(1, ws.max_row + 1):
        if r in hang_doi_tuong:
            continue
        o = [(c.coordinate, " ".join(str(c.value).split())) for c in ws[r] if c.value not in (None, "") and not la_so(c.value)]
        if not o:
            continue
        khac = {v for _, v in o}
        if len(o) >= 6 and len(khac) <= 3:
            dong.append(f"Hàng {r}: {o[0][0]}..{o[-1][0]} lặp lại xen kẽ: " + " / ".join(dict.fromkeys(v for _, v in o)))
        else:
            dong.append(f"Hàng {r}: " + " | ".join(f"{k}={v}" for k, v in o))
    if goi_y:
        for a, b in goi_y["nhom"]:
            gt = [str(ws[f"{goi_y['cot']}{r}"].value) for r in range(a, b + 1)]
            dong.append(f"Hàng {a}-{b}: cột {goi_y['cot']} là đối tượng: {', '.join(gt)} (các ô cột khác đang trống, cần điền)")
    return "\n".join(dong)


def tom_tat_csv(dong, cot, cot_chu, cot_so, gia_tri, goi_y):
    ra = [f"Cột: {', '.join(cot)} ({len(dong)} dòng). Cột số: {', '.join(cot_so)}.",
          "3 dòng đầu:"] + ["  " + ",".join(d[c] for c in cot) for d in dong[:3]]
    for c in cot_chu:
        if goi_y and c == goi_y["khoa_hang"]:
            continue
        ra.append(f"Các giá trị của '{c}': {' | '.join(gia_tri[c])}")
    if goi_y and len(cot_chu) == 2:
        k = goi_y["khoa_hang"]
        khac = [c for c in cot_chu if c != k][0]
        bo = {}
        for d in dong:
            bo.setdefault(d[k].strip(), set()).add(d[khac].strip())
        theo_bo = {}
        for kh, s in bo.items():
            theo_bo.setdefault(tuple(sorted(s)), []).append(kh)
        ra.append(f"'{khac}' có mặt theo từng '{k}':")
        for s, ds in theo_bo.items():
            ra.append(f"  {k} {', '.join(ds)}: {' | '.join(s)}")
    return "\n".join(ra)


# ---------------------------------------------------------------- kiểm tra công thức
def kiem_tra(mau, tep_csv, tep_dc):
    p = subprocess.run([sys.executable, DIEN_BANG_CHEO, mau, tep_csv, tep_dc, "/dev/null", "--thu"],
                       capture_output=True, text=True)
    if p.returncode != 0:
        return None, (p.stderr or p.stdout)[-1500:]
    bc = json.loads(p.stdout)
    loi = {k: bc[k] for k in ("khoa_cot_khong_co_trong_doi_chieu", "khoa_hang_khong_co_trong_mau",
                              "o_bi_ghi_2_lan", "cot_khai_bao_nhung_khong_co_so") if bc[k]}
    if bc["so_o_dien"] == 0:
        loi["so_o_dien"] = 0
    return bc, (json.dumps(loi, ensure_ascii=False) if loi else "")


def do_tieu_de(ws, dc):
    """Tự kiểm tra ngữ nghĩa: tên trong số liệu có giống tiêu đề cột mà AI gán không (bỏ dấu, viết tắt)."""
    canh_bao = []
    for nhom in dc["nhom"]:
        a = int(str(nhom["hang"]).split("-")[0])
        for ten, cot in nhom["cot"].items():
            tieu_de = None
            for r in range(a - 1, 0, -1):          # tiêu đề gần nhất phía trên
                v = ws[f"{cot}{r}"].value
                if v not in (None, "") and not la_so(v) and len(str(v)) < 40 and r not in range(a, a + 1):
                    if "hoàn thành" in str(v).lower() or "tl " in str(v).lower():
                        continue
                    tieu_de = str(v)
                    break
            if tieu_de is None:
                continue
            t, d = bo_dau(ten), bo_dau(tieu_de)
            chu_dau = "".join(w[0] for w in t if w not in ("va", "cua", "the"))
            trong_ngoac = bo_dau(re.findall(r"\((.*?)\)", ten)[0]) if "(" in ten else []
            giong = (set(d) <= set(t) or set(t) <= set(d) or "".join(d) == chu_dau
                     or (trong_ngoac and set(trong_ngoac) & set(d)) or len(set(t) & set(d)) >= max(1, len(d) // 2))
            if not giong:
                canh_bao.append(f"hàng {nhom['hang']}: '{ten}' → cột {cot} có tiêu đề '{tieu_de}'")
    return canh_bao


# ---------------------------------------------------------------- gọi AI
def doc_env(p="/opt/data/.env"):
    """Hermes giữ khóa trong /opt/data/.env; đọc thêm nếu biến môi trường chưa có."""
    if os.path.exists(p):
        for d in open(p, encoding="utf-8"):
            if "=" in d and not d.lstrip().startswith("#"):
                k, v = d.strip().split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def goi_ai(loi_nhac, nhat_ky):
    doc_env()
    mo_hinh = os.environ.get("LBC_MO_HINH", "gemma-4-31b-it")
    khoa = os.environ.get("LBC_KHOA") or os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")
    dia_chi_openai = os.environ.get("LBC_DIA_CHI_OPENAI")
    if not khoa:
        raise RuntimeError("Chưa có khóa AI (GOOGLE_API_KEY hoặc LBC_KHOA)")
    if dia_chi_openai:
        url = dia_chi_openai.rstrip("/") + "/chat/completions"
        body = {"model": mo_hinh, "temperature": 0, "messages": [{"role": "user", "content": loi_nhac}]}
        headers = {"Authorization": f"Bearer {khoa}", "Content-Type": "application/json"}
    else:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{mo_hinh}:generateContent"
        body = {"contents": [{"role": "user", "parts": [{"text": loi_nhac}]}], "generationConfig": {"temperature": 0}}
        headers = {"x-goog-api-key": khoa, "Content-Type": "application/json"}
    for lan in range(1, 9):
        bat_dau = time.time()
        try:
            req = urllib.request.Request(url, json.dumps(body).encode(), headers)
            with urllib.request.urlopen(req, timeout=300) as r:
                kq = json.loads(r.read())
        except urllib.error.HTTPError as e:
            noi_dung = e.read().decode(errors="replace")
            if e.code in (429, 500, 503) and lan < 8:
                m = re.search(r"retry in ([\d.]+)s", noi_dung) or re.search(r'"retryDelay":\s*"(\d+)s"', noi_dung)
                cho = min(float(m.group(1)) + 2 if m else 20 * lan, 120)
                nhat_ky.append({"loi": e.code, "cho_giay": round(cho)})
                time.sleep(cho)
                continue
            raise RuntimeError(f"AI báo lỗi {e.code}: {noi_dung[:300]}")
        if dia_chi_openai:
            van_ban = kq["choices"][0]["message"]["content"]
            u = kq.get("usage", {})
            vao, ra = u.get("prompt_tokens"), u.get("completion_tokens")
        else:
            van_ban = "".join(p.get("text", "") for p in kq["candidates"][0]["content"]["parts"] if not p.get("thought"))
            u = kq.get("usageMetadata", {})
            vao, ra = u.get("promptTokenCount"), u.get("candidatesTokenCount")
        nhat_ky.append({"mo_hinh": mo_hinh, "token_vao": vao, "token_ra": ra, "giay": round(time.time() - bat_dau, 1)})
        return van_ban
    raise RuntimeError("AI quá tải, đã thử 8 lần")


def lay_json(van_ban):
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", van_ban, re.S) or re.search(r"(\{.*\})", van_ban, re.S)
    if not m:
        raise ValueError("AI không trả về JSON")
    return json.loads(m.group(1))


LOI_NHAC = """Bạn là chuyên viên lập báo cáo của một trường tiểu học. Nhiệm vụ: lập CÔNG THỨC ĐỐI CHIẾU để chương trình
tự điền một mẫu Excel dạng bảng chéo (hàng = đối tượng, cột = chỉ tiêu) từ số liệu dạng danh sách (CSV).
Bạn KHÔNG tính số. Chỉ trả về MỘT khối JSON đúng cấu trúc sau, không giải thích:

{{
  "trang_tinh": "<tên trang tính>",
  "cot_khoa_hang": "<cột trong mẫu chứa đối tượng>",
  "khoa_hang": "<tên cột CSV ứng với đối tượng>",
  "khoa_cot": "<tên cột CSV ứng với chỉ tiêu/môn>",
  "nhom": [ {{"hang": "<hàng đầu>-<hàng cuối>", "cot": {{"<giá trị khoa_cot trong CSV>": "<cột Excel gốc>"}}, "bo_qua": ["<giá trị không có cột ở nhóm này>"]}} ],
  "chi_tieu": [ {{"lech": 0, "tu": "<cột CSV tử số>", "mau": "<cột CSV mẫu số>", "dinh_dang": "0.00%"}} ],
  "khi_mau_0": "–",
  "bo_qua": ["<giá trị khoa_cot không có cột ở BẤT KỲ nhóm nào>"]
}}

Quy tắc:
- Mỗi nhóm = một bảng con (khoảng hàng liên tục). Mỗi bảng con dùng hàng TIÊU ĐỀ gần nhất phía trên nó; các bảng con có thể có bộ cột khác nhau.
- "cot": ghép từng giá trị khoa_cot có mặt ở nhóm đó với cột tiêu đề cùng nghĩa (tên có thể viết tắt hoặc khác cách gọi,
  VD "SL HS" = "Số lượng học sinh", "Mĩ" và "Mỹ" là một; một môn có thể mang tên khác ở khối khác). Cột ghi là cột ĐẦU của tiêu đề (ô gộp).
- Một tiêu đề có hai cột con thì "chi_tieu" có hai mục, "lech" 0 và 1, theo đúng thứ tự tiêu đề con.
- Tỉ lệ = tử/mẫu, định dạng "0.00%", không làm tròn. Giá trị có mặt trong CSV mà mẫu không có cột thì đưa vào "bo_qua" của nhóm.
- Chỉ dùng tên đúng y hệt như trong số liệu. Không bịa.

=== MẪU ===
{mau}

=== SỐ LIỆU ===
{so_lieu}

=== GỢI Ý CHƯƠNG TRÌNH TÌM ĐƯỢC ===
{goi_y}
"""

LOI_NHAC_SUA = """Công thức bạn lập đã được chương trình chạy thử và còn lỗi:
{loi}
Giải thích: "khoa_cot_khong_co_trong_doi_chieu" = giá trị trong số liệu chưa được gán cột ở nhóm đó (gán cột nếu mẫu có tiêu đề
tương ứng, nếu không thì đưa vào "bo_qua" của nhóm); "cot_khai_bao_nhung_khong_co_so" = cột bạn khai báo nhưng không dòng nào khớp tên
(sai tên); "o_bi_ghi_2_lan" = hai tên gán cùng một cột; "khoa_hang_khong_co_trong_mau" = đối tượng trong số liệu không có hàng trong mẫu.
Hãy trả về TOÀN BỘ công thức đã sửa (một khối JSON), chỉ sửa chỗ lỗi.

Công thức cũ:
{dc}
"""


# ---------------------------------------------------------------- chương trình chính
def main():
    thu_muc = os.path.abspath(sys.argv[1])
    lam_viec = os.path.join(thu_muc, "lam-viec")
    os.makedirs(lam_viec, exist_ok=True)
    nhat_ky = []

    ghi_tien_do(thu_muc, 1, "Đọc", "Chương trình đọc mẫu và số liệu")
    mau, tep_csv = tim_dau_vao(thu_muc)
    dong = doc_csv(tep_csv)
    cot, cot_chu, cot_so, gia_tri = tom_tat_so_lieu(dong)
    wb = load_workbook(mau)

    # 2. công thức đã duyệt
    ghi_tien_do(thu_muc, 2, "Hiểu", "Tìm công thức đã duyệt dùng lại được")
    dc, nguon_dc = None, None
    tep_dc = os.path.join(lam_viec, "doi-chieu.json")
    for p in ([] if "--bo-qua-cong-thuc" in sys.argv else sorted(glob.glob(os.path.join(CONG_THUC, "*.json")))):
        _, loi = kiem_tra(mau, tep_csv, p)
        if loi == "":
            dc = json.load(open(p, encoding="utf-8"))
            nguon_dc = f"công thức đã duyệt {os.path.basename(p)}"
            break

    # 3. AI lập công thức (ít lần gọi)
    if dc is None:
        ghi_tien_do(thu_muc, 3, "Kế hoạch", "AI lập công thức đối chiếu")
        goi_y_tot = None
        for ws in wb.worksheets:
            g = tim_cot_khoa_hang(ws, cot_chu, gia_tri)
            if g and (goi_y_tot is None or sum(b - a for a, b in g["nhom"]) > sum(b - a for a, b in goi_y_tot[1]["nhom"])):
                goi_y_tot = (ws, g)
        ws, goi_y = goi_y_tot if goi_y_tot else (wb.active, None)
        loi_nhac = LOI_NHAC.format(
            mau=tom_tat_mau(ws, goi_y),
            so_lieu=tom_tat_csv(dong, cot, cot_chu, cot_so, gia_tri, goi_y),
            goi_y=(f"Trang tính '{ws.title}'; cột khóa hàng {goi_y['cot']} ↔ '{goi_y['khoa_hang']}'; các bảng con (hàng): "
                   + ", ".join(f"{a}-{b}" for a, b in goi_y["nhom"])) if goi_y else "(không tìm được)")
        open(os.path.join(lam_viec, "loi-nhac-ai.txt"), "w", encoding="utf-8").write(loi_nhac)
        van_ban = goi_ai(loi_nhac, nhat_ky)
        loi = "chưa chạy"
        for lan in range(SO_LAN_SUA_TOI_DA + 1):
            try:
                dc = lay_json(van_ban)
                json.dump(dc, open(tep_dc, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                _, loi = kiem_tra(mau, tep_csv, tep_dc)
            except (ValueError, KeyError) as e:
                loi = f"JSON không hợp lệ: {e}"
            if loi == "" or lan == SO_LAN_SUA_TOI_DA:
                break
            ghi_tien_do(thu_muc, 3, "Kế hoạch", f"AI sửa công thức lần {lan + 1}")
            van_ban = goi_ai(LOI_NHAC_SUA.format(loi=loi, dc=json.dumps(dc, ensure_ascii=False)), nhat_ky)
        json.dump(nhat_ky, open(os.path.join(lam_viec, "nhat-ky-ai.json"), "w"), ensure_ascii=False, indent=1)
        if loi:
            ket_luan(trang_thai="can_hoi", cau_hoi="AI chưa lập được công thức đối chiếu khớp mẫu sau "
                     f"{len(nhat_ky)} lần gọi. Lỗi còn lại: {loi[:600]}", so_lan_goi_ai=len(nhat_ky))
        nguon_dc = f"AI ({nhat_ky[-1].get('mo_hinh', '?')}) lập, {sum(1 for n in nhat_ky if 'token_vao' in n)} lần gọi"
    else:
        json.dump(dc, open(tep_dc, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # 4. điền bằng chương trình
    ghi_tien_do(thu_muc, 4, "Thực thi", "Chương trình tính và điền")
    ra = os.path.join(thu_muc, "ban-nhap.xlsx")
    p = subprocess.run([sys.executable, DIEN_BANG_CHEO, mau, tep_csv, tep_dc, ra], capture_output=True, text=True)
    if p.returncode != 0:
        ket_luan(trang_thai="can_hoi", cau_hoi="Điền mẫu bị lỗi: " + p.stderr[-500:])
    bc = json.loads(p.stdout[:p.stdout.rindex("}") + 1])

    # 5. tự kiểm tra
    ghi_tien_do(thu_muc, 5, "Tự kiểm tra", "Đối chiếu tên với tiêu đề cột")
    ws = wb[dc["trang_tinh"]] if dc.get("trang_tinh") else wb.active
    canh_bao = do_tieu_de(ws, dc)
    tom_tat_dc = "; ".join(f"hàng {n['hang']}: " + ", ".join(f"{k}→{v}" for k, v in n["cot"].items()) for n in dc["nhom"])
    token_vao = sum(n.get("token_vao") or 0 for n in nhat_ky)
    token_ra = sum(n.get("token_ra") or 0 for n in nhat_ky)
    ket_qua = {
        "o_lech": [{"vi_tri": c, "luot_1": "tên số liệu", "luot_2": "tiêu đề cột khác nghĩa"} for c in canh_bao],
        "nguon": [{"muc": "Tất cả ô tỉ lệ", "nguon": f"{os.path.basename(tep_csv)}; tử/mẫu theo chi_tieu của công thức"},
                  {"muc": "Công thức đối chiếu", "nguon": nguon_dc}],
        "ghi_chu": (f"Điền {bc['so_o_dien']} ô bằng chương trình (không làm tròn, định dạng 0.00%). "
                    f"Hàng mẫu không có số liệu: {', '.join(bc['hang_mau_khong_co_so_lieu']) or 'không'}. "
                    f"Ô để trống = môn không có trong số liệu của lớp đó; '–' = có môn nhưng tổng bằng 0. "
                    f"Lần gọi AI: {sum(1 for n in nhat_ky if 'token_vao' in n)}, token vào {token_vao}, ra {token_ra}. "
                    f"Đối chiếu: {tom_tat_dc}"),
    }
    json.dump(ket_qua, open(os.path.join(thu_muc, "ket-qua.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(dc, open(os.path.join(thu_muc, "cong-thuc-de-xuat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    ghi_tien_do(thu_muc, 6, "Chờ duyệt", f"Bản nháp {bc['so_o_dien']} ô; {len(canh_bao)} chỗ cần xem")
    ket_luan(trang_thai="cho_duyet", so_o=bc["so_o_dien"], canh_bao=canh_bao, cong_thuc=nguon_dc,
             so_lan_goi_ai=sum(1 for n in nhat_ky if "token_vao" in n), token_vao=token_vao, token_ra=token_ra)


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as e:
        ket_luan(trang_thai="can_hoi", cau_hoi=f"Không gọi được AI: {e}")
