import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _env(*names, default=""):
    """Lấy biến đầu tiên có giá trị."""
    return next((v for n in names if (v := os.getenv(n, "").strip().strip("\"'"))), default)


DATA = Path(os.getenv("DATA_DIR", ROOT / "data"))
API_KEY = _env("BLUE_API_KEY", "ANTHROPIC_API_KEY")
# Có key BLUE mà thiếu địa chỉ thì để rỗng và báo lỗi, tuyệt đối không gửi key BLUE sang nơi khác
BASE_URL = _env("BLUE_BASE_URL") if _env("BLUE_API_KEY") else "https://api.anthropic.com"
MODEL = _env("BLUE_MODEL_JUDGE", "BLUE_MODEL_GENERATE", "BLUE_MODEL_CLASSIFY", "MODEL", default="claude-haiku-5-5")
# Bước soi dấu tiếng Việt cần nhìn kỹ, nên dùng model ở dòng CLASSIFY nếu có
MODEL_LOOK = _env("BLUE_MODEL_CLASSIFY", default=MODEL)
# Kiểu API của cổng: anthropic, openai, hoặc để trống cho hệ thống tự dò
API_STYLE = _env("BLUE_API_STYLE").lower()
MOCK = _env("MOCK") == "1" or not API_KEY
BUDGET_USD = float(_env("BUDGET_USD", default="5"))
MAX_UPLOAD_MB = 200
# Model nghe, chạy trên máy: tiny, base, small, medium. Lớn hơn thì nghe chuẩn hơn nhưng chậm hơn.
WHISPER_MODEL = _env("WHISPER_MODEL", default="small")
WHISPER_LANG = _env("WHISPER_LANG", default="vi")

# Đổi prompt hoặc luật thì tăng số này: kết quả cũ và mới không được trộn khi đo.
PROMPT_VERSION = "2026-12-24.1"

# USD cho 1 triệu token (vào, ra): dưới và trên mốc 100.000 token mỗi lần gọi.
# Đây là giá niêm yết của Anthropic; cổng trung gian có thể tính khác.
_HAIKU_45 = {"low": (1.0, 5.0), "high": (1.0, 5.0)}
PRICES = {"claude-haiku-5-5": {"low": (0.10, 0.50), "high": (0.50, 2.50)},
          "claude-haiku-4-5": _HAIKU_45, "claude-haiku-4-5-20251001": _HAIKU_45}
LONG_PROMPT = 100_000
SEARCH_USD = 0.01  # mỗi lần tìm mạng
