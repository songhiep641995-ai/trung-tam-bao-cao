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
"""
import json
import os
import re
import time
import urllib.error
import urllib.request


class LoiAI(RuntimeError):
    pass


# Gemma vừa bận thì 5 phút sau mới thử lại, trong lúc đó đi thẳng sang mô hình phụ (khỏi bắt người hỏi chờ)
_CHINH_BAN_DEN = 0.0


def co_ai() -> bool:
    return bool(_khoa_google() or os.environ.get("OPENROUTER_API_KEY"))


def _khoa_google():
    return os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")


def _post(url, body, headers, giay):
    req = urllib.request.Request(url, json.dumps(body).encode(), headers)
    with urllib.request.urlopen(req, timeout=giay) as r:
        return json.loads(r.read())


def _goi_google(loi_nhac, giay, mo_hinh):
    goc = os.environ.get("KHO_AI_GOOGLE_URL", "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
    kq = _post(f"{goc}/models/{mo_hinh}:generateContent",
               {"contents": [{"role": "user", "parts": [{"text": loi_nhac}]}],
                "generationConfig": {"temperature": 0, "maxOutputTokens": 600}},
               {"x-goog-api-key": _khoa_google(), "Content-Type": "application/json"}, giay)
    van_ban = "".join(p.get("text", "") for p in kq["candidates"][0]["content"]["parts"] if not p.get("thought"))
    u = kq.get("usageMetadata", {})
    return van_ban, {"mo_hinh": mo_hinh, "token_vao": u.get("promptTokenCount"), "token_ra": u.get("candidatesTokenCount")}


def _goi_openrouter(loi_nhac, giay):
    mo_hinh = os.environ.get("KHO_MO_HINH_DU_PHONG", "google/gemma-4-31b-it:free")
    kq = _post("https://openrouter.ai/api/v1/chat/completions",
               {"model": mo_hinh, "temperature": 0, "max_tokens": 600,
                "messages": [{"role": "user", "content": loi_nhac}]},
               {"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}", "Content-Type": "application/json"}, giay)
    u = kq.get("usage", {})
    return kq["choices"][0]["message"]["content"], {"mo_hinh": mo_hinh, "token_vao": u.get("prompt_tokens"),
                                                     "token_ra": u.get("completion_tokens")}


def goi(loi_nhac: str, phu: str | None = None) -> tuple[str, dict]:
    """Trả (văn bản, thông tin). Gemma 1 lần; bận/quá giờ thì sang mô hình phụ của Google, rồi OpenRouter.
    (Đo 11/12 đêm: Gemma gói miễn phí hay báo 503 "nhu cầu cao" hoặc quá 60 giây, thử lại ngay cũng vô ích.)"""
    giay = float(os.environ.get("KHO_AI_GIAY", "40"))
    chinh = os.environ.get("KHO_MO_HINH", "gemma-4-31b-it")
    if phu is None:
        phu = os.environ.get("KHO_MO_HINH_PHU", "")   # anh chọn 11/12: chỉ dùng Gemma (mã nguồn mở)
    global _CHINH_BAN_DEN
    cach = []
    if _khoa_google():
        if time.time() >= _CHINH_BAN_DEN or not (phu and phu != chinh):
            cach.append(("google", lambda l, g: _goi_google(l, g, chinh)))
        if phu and phu != chinh:
            cach.append(("google-phu", lambda l, g: _goi_google(l, min(g, 20), phu)))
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
