"""Thử xem cổng API có cho model tìm mạng không. Tốn khoảng 0,01-0,03 USD. Không in key."""
import httpx

from app import config, llm

if config.MOCK:
    raise SystemExit("Chưa có key hoặc đang để MOCK=1.")
style, url = llm.routes(config.BASE_URL, config.API_STYLE)[0]
if style != "anthropic":
    raise SystemExit("Cổng này chạy kiểu OpenAI nên không dùng được công cụ tìm mạng của Claude.")
head = {"x-api-key": config.API_KEY, "anthropic-version": "2023-06-01"}
if not url.startswith("https://api.anthropic.com/"):
    head["Authorization"] = f"Bearer {config.API_KEY}"
body = {"model": config.MODEL, "max_tokens": 2000, "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": 1}],
        "messages": [{"role": "user", "content": "Dùng công cụ tìm mạng để tìm: bài Quốc ca Việt Nam do ai sáng tác? Trả lời một câu."}]}
try:
    r = httpx.post(url, headers=head, json=body, timeout=120)
    data = r.json()
except (httpx.HTTPError, ValueError) as e:
    raise SystemExit(f"KHÔNG ĐƯỢC. Cổng không trả lời đúng kiểu ({type(e).__name__}).")
if r.status_code != 200:
    raise SystemExit("KHÔNG ĐƯỢC. " + llm.Haiku._explain(r))
found = [b for b in data.get("content", []) if b.get("type") == "web_search_tool_result" and isinstance(b.get("content"), list)]
if found:
    print("ĐƯỢC: có", len(found[0]["content"]), "kết quả từ mạng.")
else:
    print("KHÔNG ĐƯỢC. Model có trả lời nhưng không hề tìm mạng, nên câu trả lời chỉ là trí nhớ của nó.")
