"""Gọi AI cho kho hồ sơ (GĐ5): MỘT lần gọi ngắn, có giới hạn thời gian, có dự phòng.

Mặc định: Gemma 4 qua Google AI Studio (miễn phí). Khi Google bận (429/503) hoặc quá giờ thì
sang OpenRouter nếu có khóa. Không có khóa nào thì báo "chưa bật AI", trang vẫn chạy bằng chương trình.

Biến môi trường:
  GOOGLE_API_KEY (hoặc GEMINI_API_KEY)  khóa Google AI Studio
  KHO_MO_HINH            mặc định gemma-4-31b-it
  KHO_MO_HINH_PHU        mô hình Google thay thế khi Gemma bận, vd gemini-3.5-flash-lite (mặc định trống = chỉ dùng Gemma)
  KHO_AI_GOOGLE_URL      mặc định https://generativelanguage.googleapis.com/v1beta (chạy thử thì trỏ sang máy giả)
  OPENROUTER_API_KEY     khóa dự phòng (không bắt buộc)
  KHO_MO_HINH_DU_PHONG   mặc định google/gemma-4-31b-it:free
  KHO_AI_GIAY            thời gian chờ tối đa mỗi lần gọi, mặc định 40 giây (Gemma lúc bình thường mất ~20 giây)

13/12/2026 anh chọn não Claude Haiku (nhanh 1–3 giây, hiểu tiếng Việt tốt, ~0,0005 USD/câu).
Khóa Claude do quản trị dán ở trang "Cài đặt AI" (lưu /data/kho/cai-dat-ai.json, không hiện lại),
hoặc biến môi trường ANTHROPIC_API_KEY. Có khóa Claude thì Claude chạy trước, Gemma làm dự phòng.
  KHO_AI_CLAUDE_URL      mặc định https://api.anthropic.com/v1 (chạy thử thì trỏ sang máy giả)
"""
import json
import os
import re
import time
import urllib.error
import urllib.request

from . import the_thuc


class LoiAI(RuntimeError):
    pass


MO_HINH_CLAUDE = {"claude-haiku-5-5": "Claude Haiku 5.5 (nhanh, rẻ)", "claude-sonnet-5-5": "Claude Sonnet 5.5 (giỏi hơn, ~20 lần giá)"}


def _tep_cai_dat():
    from .csdl import THU_MUC_KHO
    return os.path.join(THU_MUC_KHO, "cai-dat-ai.json")


def cai_dat() -> dict:
    try:
        with open(_tep_cai_dat(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def luu_cai_dat(**moi) -> None:
    cd = cai_dat()
    cd.update({k: v for k, v in moi.items() if v is not None})
    duong = _tep_cai_dat()
    os.makedirs(os.path.dirname(duong), exist_ok=True)
    tam = duong + ".tam"
    with open(os.open(tam, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(cd, f, ensure_ascii=False)
    os.replace(tam, duong)


def _khoa_claude():
    return cai_dat().get("khoa_claude") or os.environ.get("ANTHROPIC_API_KEY")


def mo_hinh_claude() -> str:
    m = cai_dat().get("mo_hinh_claude") or os.environ.get("KHO_MO_HINH_CLAUDE", "claude-haiku-5-5")
    return m if m in MO_HINH_CLAUDE else "claude-haiku-5-5"


def dung_claude() -> bool:
    return bool(_khoa_claude()) and cai_dat().get("nao", "claude") == "claude"


def mo_ta_nao() -> str:
    return MO_HINH_CLAUDE[mo_hinh_claude()] if dung_claude() else os.environ.get("KHO_MO_HINH", "gemma-4-31b-it")


# Gemma vừa bận thì 5 phút sau mới thử lại, trong lúc đó đi thẳng sang mô hình phụ (khỏi bắt người hỏi chờ)
_CHINH_BAN_DEN = 0.0


def co_ai() -> bool:
    return bool(dung_claude() or _khoa_google() or os.environ.get("OPENROUTER_API_KEY"))


def _khoa_google():
    return os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")


def _post(url, body, headers, giay):
    req = urllib.request.Request(url, json.dumps(body).encode(), headers)
    with urllib.request.urlopen(req, timeout=giay) as r:
        return json.loads(r.read())


def _goi_google(loi_nhac, giay, mo_hinh, toi_da=600):
    goc = os.environ.get("KHO_AI_GOOGLE_URL", "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
    kq = _post(f"{goc}/models/{mo_hinh}:generateContent",
               {"contents": [{"role": "user", "parts": [{"text": loi_nhac}]}],
                "generationConfig": {"temperature": 0, "maxOutputTokens": toi_da}},
               {"x-goog-api-key": _khoa_google(), "Content-Type": "application/json"}, giay)
    van_ban = "".join(p.get("text", "") for p in kq["candidates"][0]["content"]["parts"] if not p.get("thought"))
    u = kq.get("usageMetadata", {})
    return van_ban, {"mo_hinh": mo_hinh, "token_vao": u.get("promptTokenCount"), "token_ra": u.get("candidatesTokenCount")}


def _goi_claude(loi_nhac, giay, mo_hinh=None, toi_da=1500):
    mo_hinh = mo_hinh or mo_hinh_claude()
    goc = os.environ.get("KHO_AI_CLAUDE_URL", "https://api.anthropic.com/v1").rstrip("/")
    kq = _post(f"{goc}/messages",
               {"model": mo_hinh, "max_tokens": toi_da,
                "thinking": {"type": "adaptive"}, "output_config": {"effort": "low"},
                "messages": [{"role": "user", "content": loi_nhac}]},
               {"x-api-key": _khoa_claude(), "anthropic-version": "2023-06-01", "Content-Type": "application/json"}, giay)
    if kq.get("stop_reason") == "refusal":
        raise LoiAI("Claude từ chối câu hỏi")
    van_ban = "".join(b.get("text", "") for b in kq.get("content", []) if b.get("type") == "text")
    u = kq.get("usage", {})
    return van_ban, {"mo_hinh": mo_hinh, "token_vao": u.get("input_tokens"), "token_ra": u.get("output_tokens"),
                     "bi_cat": kq.get("stop_reason") == "max_tokens"}


LOI_NHAC_SO_HIEU = """Ảnh là góc trên bên trái trang đầu một văn bản hành chính của trường học Việt Nam.
Bên dưới tên cơ quan (vd "TRƯỜNG TIỂU HỌC ĐỐNG ĐA") có MỘT dòng duy nhất dạng "Số: 432/KH-ĐĐ".
Con số đứng giữa "Số:" và dấu "/" là số hiệu văn bản, thường được VIẾT TAY bằng bút (nét chữ số có thể nghiêng, dính).
Chỉ đọc con số đó. Không lấy số nào khác trong ảnh (năm, ngày, số điện thoại...). Không đoán: nhìn không rõ thì để trống.
Chỉ trả JSON: {"so": "432"} hoặc {"so": ""}"""


def doc_so_hieu_trong_anh(anh_png: bytes) -> str:
    """Nhờ Claude (có nhìn ảnh) đọc số hiệu viết tay ở dòng "Số:". Trả chuỗi chữ số, hoặc "" nếu không chắc."""
    import base64
    goc = os.environ.get("KHO_AI_CLAUDE_URL", "https://api.anthropic.com/v1").rstrip("/")
    mo_hinh = mo_hinh_claude()
    kq = _post(f"{goc}/messages",
               {"model": mo_hinh, "max_tokens": 200,
                "messages": [{"role": "user", "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                 "data": base64.b64encode(anh_png).decode()}},
                    {"type": "text", "text": LOI_NHAC_SO_HIEU}]}]},
               {"x-api-key": _khoa_claude(), "anthropic-version": "2023-06-01", "Content-Type": "application/json"}, 30)
    van_ban = "".join(b.get("text", "") for b in kq.get("content", []) if b.get("type") == "text")
    u = kq.get("usage", {})
    print(f"[so-hieu] {mo_hinh}: {u.get('input_tokens')}+{u.get('output_tokens')} token", flush=True)
    so = str(lay_json(van_ban).get("so", "")).strip()
    return so if re.fullmatch(r"\d{1,5}", so) else ""


LOI_NHAC_CHEP_TRANG = the_thuc.CHO_AI + """

Ảnh là một trang văn bản tiếng Việt được quét (kế hoạch, báo cáo, quyết định... của trường học).
Hãy CHÉP LẠI NGUYÊN VĂN mọi chữ trên trang, đúng chính tả và đúng DẤU tiếng Việt như trong ảnh.
- Giữ thứ tự từ trên xuống, mỗi dòng của văn bản một dòng. Phần đầu hai cột (tên cơ quan bên trái, quốc hiệu bên phải) thì chép cột trái trước rồi cột phải.
- Giữ nguyên mọi con số, dấu chấm phẩy trong số (1.318; 92,35%), số hiệu (Số: 432/KH-ĐĐ), ngày tháng.
- Số La Mã viết đúng chữ La Mã: I, II, III, IV, V, VI... (không viết thành H, IH, Ill).
- Bảng: mỗi hàng một dòng, các ô cách nhau bằng " | ".
- Chữ viết tay (số hiệu, ngày, chữ ký) đọc được thì chép; không đọc được thì ghi [?]. Không đoán, không thêm, không tóm tắt, không sửa nội dung.
- Bỏ qua hình con dấu và chữ ký (chỉ chép chữ in trong dấu nếu đọc rõ).
Chỉ trả về phần chữ đã chép, không viết lời giải thích."""

# Giá Claude Haiku 5.5 (USD / 1 triệu token, prompt dưới 100k) – trang giá Anthropic 12/2026
GIA_VAO, GIA_RA = 0.10, 0.50


def chep_trang_anh(anh_jpeg: bytes, giay: int = 120) -> tuple[str, dict]:
    """Nhờ Claude (nhìn ảnh) chép nguyên văn một trang quét. Trả (chữ, {mo_hinh, token_vao, token_ra, usd})."""
    import base64
    goc = os.environ.get("KHO_AI_CLAUDE_URL", "https://api.anthropic.com/v1").rstrip("/")
    mo_hinh = mo_hinh_claude()
    kq = _post(f"{goc}/messages",
               {"model": mo_hinh, "max_tokens": 8000, "output_config": {"effort": "low"},
                "messages": [{"role": "user", "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                 "data": base64.b64encode(anh_jpeg).decode()}},
                    {"type": "text", "text": LOI_NHAC_CHEP_TRANG}]}]},
               {"x-api-key": _khoa_claude(), "anthropic-version": "2023-06-01", "Content-Type": "application/json"}, giay)
    if kq.get("stop_reason") in ("refusal", "max_tokens"):
        raise LoiAI(f"Claude không chép hết trang ({kq.get('stop_reason')})")
    van_ban = "".join(b.get("text", "") for b in kq.get("content", []) if b.get("type") == "text").strip()
    u = kq.get("usage", {})
    vao, ra = u.get("input_tokens") or 0, u.get("output_tokens") or 0
    return van_ban, {"mo_hinh": mo_hinh, "token_vao": vao, "token_ra": ra,
                     "usd": (vao * GIA_VAO + ra * GIA_RA) / 1e6}


def thu_claude(khoa: str, mo_hinh: str) -> str:
    """Thử khóa mới trước khi lưu. Trả '' nếu được, ngược lại là lời báo lỗi dễ hiểu."""
    goc = os.environ.get("KHO_AI_CLAUDE_URL", "https://api.anthropic.com/v1").rstrip("/")
    try:
        _post(f"{goc}/messages", {"model": mo_hinh, "max_tokens": 16, "messages": [{"role": "user", "content": "Chào"}]},
              {"x-api-key": khoa, "anthropic-version": "2023-06-01", "Content-Type": "application/json"}, 30)
        return ""
    except urllib.error.HTTPError as e:
        return {401: "Khóa không đúng (401).", 403: "Khóa không có quyền (403).",
                400: "Tài khoản hết tiền hoặc yêu cầu sai (400).", 429: "Đang bị giới hạn lượt (429), thử lại sau.",
                529: "Claude đang quá tải (529), thử lại sau."}.get(e.code, f"Lỗi {e.code}.")
    except Exception as e:
        return f"Không kết nối được ({type(e).__name__})."


def _goi_openrouter(loi_nhac, giay):
    mo_hinh = os.environ.get("KHO_MO_HINH_DU_PHONG", "google/gemma-4-31b-it:free")
    kq = _post("https://openrouter.ai/api/v1/chat/completions",
               {"model": mo_hinh, "temperature": 0, "max_tokens": 600,
                "messages": [{"role": "user", "content": loi_nhac}]},
               {"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}", "Content-Type": "application/json"}, giay)
    u = kq.get("usage", {})
    return kq["choices"][0]["message"]["content"], {"mo_hinh": mo_hinh, "token_vao": u.get("prompt_tokens"),
                                                     "token_ra": u.get("completion_tokens")}


def goi(loi_nhac: str, phu: str | None = None, toi_da: int | None = None) -> tuple[str, dict]:
    """Trả (văn bản, thông tin). Gemma 1 lần; bận/quá giờ thì sang mô hình phụ của Google, rồi OpenRouter.
    (Đo 11/12 đêm: Gemma gói miễn phí hay báo 503 "nhu cầu cao" hoặc quá 60 giây, thử lại ngay cũng vô ích.)"""
    giay = float(os.environ.get("KHO_AI_GIAY", "40"))
    chinh = os.environ.get("KHO_MO_HINH", "gemma-4-31b-it")
    if phu is None:
        phu = os.environ.get("KHO_MO_HINH_PHU", "")   # anh chọn 11/12: chỉ dùng Gemma (mã nguồn mở)
    global _CHINH_BAN_DEN
    cach = []
    if dung_claude():
        cach.append(("claude", lambda l, g: _goi_claude(l, min(g, 30) if not toi_da else max(g, 90, toi_da / 100), toi_da=toi_da or 1500)))
    if _khoa_google():
        if time.time() >= _CHINH_BAN_DEN or not (phu and phu != chinh):
            cach.append(("google", lambda l, g: _goi_google(l, g, chinh, toi_da or 600)))
        if phu and phu != chinh:
            cach.append(("google-phu", lambda l, g: _goi_google(l, min(g, 20), phu, toi_da or 600)))
    if os.environ.get("OPENROUTER_API_KEY"):
        cach.append(("openrouter", _goi_openrouter))
    if not cach:
        raise LoiAI("Chưa bật AI (chưa có khóa)")
    loi = ""
    while cach:
        nguon, ham = cach.pop(0)
        t0 = time.perf_counter()
        try:
            van_ban, tt = ham(loi_nhac, giay)
            tt.update(nguon=nguon, ms=round((time.perf_counter() - t0) * 1000))
            return van_ban, tt
        except urllib.error.HTTPError as e:
            loi = f"{nguon} báo lỗi {e.code}"
            if nguon == "claude":
                print(f"[ai] claude lỗi {e.code}: {e.read()[:300]!r}", flush=True)
            if nguon == "google" and e.code in (429, 500, 502, 503, 504):
                _CHINH_BAN_DEN = time.time() + 300
            if e.code not in (429, 500, 502, 503, 504):
                cach = [x for x in cach if x[0] != nguon]   # lỗi khóa/mô hình: thử lại cũng vô ích
        except Exception as e:  # quá giờ, mất mạng, trả về lạ
            loi = f"{nguon}: {type(e).__name__}"
            if nguon == "google":
                _CHINH_BAN_DEN = time.time() + 300
    raise LoiAI(f"AI đang bận ({loi})")


def lay_json(van_ban: str) -> dict:
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", van_ban, re.S) or re.search(r"(\{.*\})", van_ban, re.S)
    if not m:
        raise LoiAI("AI không trả về JSON")
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError as e:
        raise LoiAI("AI trả về JSON hỏng") from e
