"""Gọi Haiku, đếm token và tiền. Chế độ giả lập trả dữ liệu soạn sẵn."""
import json
import re
import threading
import time

import httpx

from . import config


RETRY_WAIT = 1.0


class JudgeError(RuntimeError):
    pass


class Usage:
    def __init__(self):
        self.calls, self.input, self.output, self.usd = 0, 0, 0, 0.0
        self._lock = threading.Lock()

    def add(self, inp, out, searches=0, model=None):
        p = config.PRICES.get(model or config.MODEL)
        with self._lock:
            self.usd += searches * config.SEARCH_USD
            self.calls += 1
            self.input += inp
            self.output += out
            if p:
                a, b = p["high" if inp > config.LONG_PROMPT else "low"]
                self.usd += inp / 1e6 * a + out / 1e6 * b

    def dump(self):
        return {"calls": self.calls, "input_tokens": self.input, "output_tokens": self.output,
                "usd": round(self.usd, 5) if config.MODEL in config.PRICES else None}


def routes(base, style=""):
    """Các địa chỉ có thể gọi, thử lần lượt. Nhận base có hoặc không có /v1 ở cuối."""
    base = re.sub(r"/(v1/messages|messages|chat/completions)$", "", base.rstrip("/"))
    if not re.match(r"https://|http://(localhost|127\.0\.0\.1)(:|/|$)", base):
        raise JudgeError("BLUE_BASE_URL trống hoặc sai. Địa chỉ phải bắt đầu bằng https://")
    root = base[:-3] if base.endswith("/v1") else base
    out = [("anthropic", root + "/v1/messages"), ("openai", root + "/v1/chat/completions"), ("openai", base + "/chat/completions")]
    if root == "https://api.anthropic.com":
        out = out[:1]
    out = [r for r in dict.fromkeys(out) if style in ("", r[0])]
    if not out:
        raise JudgeError("BLUE_API_STYLE chỉ nhận anthropic, openai hoặc để trống.")
    return out


def matches(value, schema):
    """Kiểm tra câu trả lời đúng khuôn, vì cổng trung gian có thể không ép khuôn JSON."""
    kind = schema["type"]
    if kind == "object":
        return isinstance(value, dict) and all(k in value and matches(value[k], s) for k, s in schema["properties"].items())
    if kind == "array":
        return isinstance(value, list) and all(matches(v, schema["items"]) for v in value)
    if kind == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == "boolean":
        return isinstance(value, bool)
    return isinstance(value, str) and value in schema.get("enum", [value])


def _openai_content(content):
    return [c if c["type"] == "text" else
            {"type": "image_url", "image_url": {"url": f"data:{c['source']['media_type']};base64,{c['source']['data']}"}} for c in content]


class Haiku:
    """Gọi model qua API của Anthropic hoặc qua cổng trung gian (kiểu Anthropic hay kiểu OpenAI)."""
    mock = False
    known = {}  # nhớ đường gọi đã chạy được, khỏi dò lại

    def __init__(self, transport=None):
        self.http = httpx.Client(timeout=180, transport=transport)
        self.usage = Usage()

    def _post(self, style, url, name, system, content, schema, strict, searches=0, model=None):
        if not strict:
            system += "\n\nChỉ trả về một đối tượng JSON, không kèm chữ nào khác, đúng JSON Schema này:\n" + json.dumps(schema, ensure_ascii=False)
        if style == "anthropic":
            head = {"x-api-key": config.API_KEY, "anthropic-version": "2023-06-01"}
            if not url.startswith("https://api.anthropic.com/"):
                head["Authorization"] = f"Bearer {config.API_KEY}"
            body = {"model": model or config.MODEL, "max_tokens": 12000, "system": system, "messages": [{"role": "user", "content": content}]}
            if searches:
                body["tools"] = [{"type": "web_search_20250305", "name": "web_search", "max_uses": searches}]
            if strict:
                body["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
        else:
            head = {"Authorization": f"Bearer {config.API_KEY}"}
            body = {"model": model or config.MODEL, "max_tokens": 12000,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": _openai_content(content)}]}
            if strict:
                body["response_format"] = {"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": schema}}
        for attempt in range(4):
            try:
                r = self.http.post(url, headers=head, json=body)
            except httpx.HTTPError as e:
                if attempt == 3 or isinstance(e, httpx.ReadTimeout):  # hết giờ chờ thì không gửi lại, tránh trả tiền hai lần
                    raise JudgeError(f"{name}: không kết nối được tới {httpx.URL(url).host} ({type(e).__name__})") from e
            else:
                if r.status_code not in (429, 500, 502, 503, 504, 529) or attempt == 3:
                    return r
            time.sleep(RETRY_WAIT * 2 ** attempt)

    @staticmethod
    def _parse(style, r, name):
        data = r.json()
        if style == "anthropic":
            u, text = data.get("usage") or {}, "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
            inp = sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
            return text, inp, u.get("output_tokens") or 0, data.get("stop_reason"), data.get("stop_reason") == "end_turn"
        u, c = data.get("usage") or {}, data["choices"][0]
        return c["message"]["content"] or "", u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0, c.get("finish_reason"), c.get("finish_reason") == "stop"

    def ask(self, name, system, content, schema, model=None):
        key = (config.BASE_URL, config.API_STYLE, model or config.MODEL)
        saved = self.known.get(key)
        plans = [saved] if saved else [(s, u, True) for s, u in routes(config.BASE_URL, config.API_STYLE)]
        r = None
        for style, url, strict in plans:
            r = self._post(style, url, name, system, content, schema, strict, model=model)
            if strict and r.status_code in (400, 422):  # cổng không hỗ trợ ép khuôn JSON
                strict, r = False, self._post(style, url, name, system, content, schema, False, model=model)
            try:
                if r.status_code == 200:
                    text, inp, out, why, finished = self._parse(style, r, name)
                    break
            except (ValueError, KeyError, IndexError, TypeError):
                pass  # trả về trang web hoặc khuôn lạ: thử đường khác
            if r.status_code in (401, 403, 429) or r.status_code >= 500:
                break
        if r.status_code != 200:
            raise JudgeError(f"{name}: {self._explain(r)}")
        if "text" not in locals():
            raise JudgeError(f"{name}: địa chỉ BLUE_BASE_URL không trả lời như một API. Kiểm tra lại địa chỉ.")
        self.known[key] = (style, url, strict)
        self.usage.add(inp, out, model=model)
        if not finished:
            raise JudgeError(f"{name}: AI trả lời dở dang ({why})")
        try:
            value = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip()))
        except json.JSONDecodeError as e:
            raise JudgeError(f"{name}: câu trả lời không phải JSON") from e
        if not matches(value, schema):
            raise JudgeError(f"{name}: câu trả lời không đúng khuôn")
        return value

    def ask_web(self, name, system, content, schema, searches=2):
        """Như ask, nhưng cho tìm mạng. Trả về (câu trả lời, các địa chỉ web thật sự tìm được)."""
        saved = self.known.get((config.BASE_URL, config.API_STYLE, config.MODEL))
        style, url = saved[:2] if saved else routes(config.BASE_URL, config.API_STYLE)[0]
        if style != "anthropic":
            raise JudgeError(f"{name}: cổng này không hỗ trợ tìm mạng")
        # Kết quả tìm mạng kèm trích dẫn nên không dùng chung được với chế độ ép khuôn JSON
        r = self._post(style, url, name, system, content, schema, False, searches)
        if r.status_code != 200:
            raise JudgeError(f"{name}: {self._explain(r)}")
        try:
            text, inp, out, why, finished = self._parse(style, r, name)
            data = r.json()
            links = {x["url"] for b in data["content"] if b.get("type") == "web_search_tool_result" and isinstance(b.get("content"), list)
                     for x in b["content"] if x.get("url")}
            used = ((data.get("usage") or {}).get("server_tool_use") or {}).get("web_search_requests") or 0
        except (ValueError, KeyError, TypeError) as e:
            raise JudgeError(f"{name}: cổng trả lời không đúng khuôn") from e
        self.usage.add(inp, out, used)
        if not finished:
            raise JudgeError(f"{name}: AI trả lời dở dang ({why})")
        # Có thể có lời dẫn trước JSON: lấy đối tượng JSON đúng khuôn cuối cùng
        found, reader = None, json.JSONDecoder()
        for m in re.finditer(r"\{", text):
            try:
                value, _ = reader.raw_decode(text[m.start():])
            except json.JSONDecodeError:
                continue
            if matches(value, schema):
                found = value
        if found is None:
            raise JudgeError(f"{name}: câu trả lời không đúng khuôn")
        return found, links

    @staticmethod
    def _explain(r):
        hint = {401: "key sai hoặc hết hạn", 403: "key không có quyền dùng model này", 404: "sai địa chỉ hoặc sai tên model",
                402: "hết tiền", 413: "video gửi đi quá lớn", 429: "gọi quá nhanh hoặc hết hạn mức"}.get(r.status_code, "máy chủ báo lỗi")
        try:
            e = r.json().get("error")
            more = e.get("message", "") if isinstance(e, dict) else str(e or "")
        except (ValueError, AttributeError):
            more = ""
        more = more.replace(config.API_KEY, "***")[:200]
        return f"{hint} (mã {r.status_code}{': ' + more if more else ''})"


class Mock:
    """Không gọi AI. Kết quả giám khảo là dữ liệu soạn sẵn theo kịch bản, chỉ để xem luồng chạy."""
    mock = True

    def __init__(self, scenario="fix"):
        self.scenario, self.usage = scenario, Usage()

    def ask(self, name, system, content, schema, model=None):
        s = self.scenario
        if name == "brief":
            return {"required_texts": [], "must_show": [], "forbidden": []}
        if name == "rights":
            hit = {"block": [{"kind": "third_party_logo", "second": 1.0, "name": "một hãng nước ngọt", "detail": "Logo của hãng khác trên ly nước", "confidence": "high"}],
                   "note": [{"kind": "character", "second": 1.0, "name": "một nhân vật hoạt hình", "detail": "Hình trên tường hơi giống một nhân vật hoạt hình nổi tiếng", "confidence": "low"}]}
            return {"findings": hit.get(s, [])}
        if name == "text":
            line = "Câ Phê Đông Anh" if s == "fix" else "Cà Phê Đông Anh"
            return {"frames": [{"second": 1.0, "lines": [{"text": line, "legible": True}, {"text": "Khai trương 1/1", "legible": True}]}]}
        if name == "visual":
            return {"findings": [{"code": "ANATOMY", "second": 2.0, "detail": "Bàn tay cầm ly có sáu ngón", "confidence": "high"}] if s == "fix" else []}
        if name == "brand":
            return {"findings": [], "must_show": []}
        if name == "advice":
            return {"items": [], "summary": ""}
        raise JudgeError(name)


def make(scenario="fix"):
    return Mock(scenario) if config.MOCK else Haiku()
