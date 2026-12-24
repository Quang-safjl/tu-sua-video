import json
import time
from pathlib import Path
from types import SimpleNamespace

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import audio, config, judges, llm, pipeline, rules, server, store
from app.schema import Brief, CODES, VISUAL_CODES
from app.video import read_clip, _flicker

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
OK = {"brand": "Cà Phê Đông Anh"}


def fr(*lines, second=1.0, legible=True):
    return [{"second": second, "lines": [{"text": t, "legible": legible} for t in lines]}]


# ---------- so chữ ----------
@pytest.mark.parametrize("seen,code", [
    ("Cà Phê Đông Anh", None), ("CÀ PHÊ ĐÔNG ANH!", None), ("Câ Phê Đông Anh", "TEXT_DIACRITIC"), ("Ca Phe Dong Anh", "TEXT_DIACRITIC"),
    ("Cà Phê Đông Ank", "TEXT_WRONG"), ("Trà sữa", "TEXT_MISSING"), ("Ghé Cà Phê Đông Anh hôm nay", None)])
def test_text(seen, code):
    out = rules.check_texts(["Cà Phê Đông Anh"], fr(seen))
    assert [f.code for f in out] == ([code] if code else [])


def test_text_split_over_lines_and_unicode_form():
    import unicodedata
    assert rules.check_texts(["Cà Phê Đông Anh"], fr("Cà Phê", unicodedata.normalize("NFD", "Đông Anh"))) == []


def test_text_wrong_in_only_one_frame_is_not_certain():
    out = rules.check_texts(["Cà Phê"], fr("Cà Phê") + fr("Câ Phê", second=2.0))
    assert out[0].code == "TEXT_DIACRITIC" and out[0].confidence == "medium"


def test_illegible_never_high():
    out = rules.check_texts(["Cà Phê"], fr("Câ Phê", legible=False))
    assert all(f.confidence != "high" for f in out)


def test_short_required_text_does_not_match_inside_word():
    assert [f.code for f in rules.check_texts(["1/1"], fr("Mở cửa 11/12"))] != []


# ---------- tầng 1 ----------
def ip(kind="third_party_logo", conf="high", name="Hãng X", second=1.0):
    return {"kind": kind, "second": second, "name": name, "detail": "thấy trên ly", "confidence": conf}


def test_rights_block_or_note():
    status = lambda *raw: rules.tier1_status(rules.rights_issues(list(raw), Brief(**OK), 6))
    assert status(ip()) == status(ip(conf="medium")) == status(ip(name="")) == "BLOCKED"
    assert status() == status(ip(conf="low")) == status(ip(kind="person", name="")) == "PASSED"
    assert status(ip(second=99)) == "PASSED"


def test_own_brand_allowed_but_not_by_substring():
    b = Brief(brand="Hãng X")
    assert rules.rights_issues([ip(name="logo Hãng X")], b, 6) == []
    assert rules.rights_issues([ip(name="Hãng XY")], b, 6)


# ---------- tầng 2 ----------
def test_ai_findings_need_valid_time_and_known_code():
    good = {"code": "ANATOMY", "second": 2, "detail": "sáu ngón", "confidence": "high"}
    bad = [{**good, "second": 99}, {**good, "detail": " "}, {**good, "code": "XX"}, {**good, "second": None}]
    assert len(rules.clean_ai([good, good] + bad, 6, VISUAL_CODES)) == 1


def test_decision_table():
    hard, soft, nice = rules.make("ANATOMY", "x"), rules.make("ANATOMY", "x", confidence="low"), rules.make("BLUR", "x")
    assert rules.decide([], []) == "READY"
    assert rules.decide([nice], []) == "READY"
    assert rules.decide([soft], []) == "HUMAN_REVIEW"
    assert rules.decide([hard, soft], []) == "NEEDS_FIX"
    assert rules.decide([], ["visual: lỗi"]) == "INCOMPLETE"
    assert rules.decide([hard], ["visual: lỗi"]) == "NEEDS_FIX"


def test_video_measures():
    c = read_clip(SAMPLES / "dung_dau.mp4")
    assert (c.width, c.height, c.duration) == (720, 1280, 6.0) and len(c.frames) == 12
    assert {f.code for f in rules.check_spec(c, Brief(min_seconds=5, max_seconds=8))} <= {"BLUR"}  # mẫu là nền phẳng, dễ bị đo mờ
    codes = {f.code for f in rules.check_spec(read_clip(SAMPLES / "sai_ti_le.mp4"), Brief(min_seconds=8, max_seconds=15))}
    assert {"SPEC_RATIO", "SPEC_DURATION", "SPEC_RESOLUTION"} <= codes


def test_scene_cut_is_not_flicker():
    t = list(range(10))
    assert _flicker([50] * 5 + [150] * 5, t)["flicker_hits"] == 0
    assert _flicker([50, 80] * 5, t)["flicker_hits"] >= 3


# ---------- Haiku: kiểm tra yêu cầu gửi đi bằng client giả ----------
class Fake:
    """Máy chủ giả: nhận đúng gói tin hệ thống gửi đi, trả lời theo từng việc."""
    def __init__(self, replies, style="anthropic", stop=None, strict_ok=True, fence=False):
        self.replies, self.style, self.strict_ok, self.fence, self.sent = replies, style, strict_ok, fence, []
        self.stop = stop or ("end_turn" if style == "anthropic" else "stop")

    def __call__(self, req):
        style = "anthropic" if req.url.path.endswith("/v1/messages") else "openai"
        if style != self.style:
            return httpx.Response(404, json={"error": {"message": "not found"}})
        body = json.loads(req.content)
        if not self.strict_ok and ("output_config" in body or "response_format" in body):
            return httpx.Response(400, json={"error": {"message": "unknown field"}})
        body["system"] = body.get("system") or body["messages"][0]["content"]
        self.sent.append({**body, "_headers": dict(req.headers), "_url": str(req.url)})
        r = next(v for k, v in self.replies.items() if k in body["system"])
        if isinstance(r, int):
            return httpx.Response(r, json={"error": {"message": "key test-key bị từ chối"}})
        if isinstance(r, Exception):
            raise r
        if "tools" in body:
            links, value = r
            return httpx.Response(200, json={"content": [{"type": "text", "text": "Để tôi tìm {thử}."}, {"type": "web_search_tool_result", "content": [{"type": "web_search_result", "url": u} for u in links]},
                {"type": "text", "text": "Kết quả: "}, {"type": "text", "text": json.dumps(value)}], "stop_reason": self.stop,
                "usage": {"input_tokens": 1000, "output_tokens": 100, "server_tool_use": {"web_search_requests": len(links)}}})
        text = json.dumps(r)
        text = f"```json\n{text}\n```" if self.fence else text
        if style == "anthropic":
            return httpx.Response(200, json={"content": [{"type": "text", "text": text}], "stop_reason": self.stop, "usage": {"input_tokens": 1000, "output_tokens": 100}})
        return httpx.Response(200, json={"choices": [{"message": {"content": text}, "finish_reason": self.stop}], "usage": {"prompt_tokens": 1000, "completion_tokens": 100}})


def box(text):
    return {"text": text, "left": 200, "right": 800, "top": 400, "bottom": 480}


REPLIES = {"soi rủi ro bản quyền": {"findings": []}, "Đọc brief": {"required_texts": ["Khai trương 1/1"], "must_show": ["ly cà phê"], "forbidden": []},
           "Chép lại chữ": {"frames": fr("Câ Phê Đông Anh", "Khai trương 1/1")}, "soi lỗi hình ảnh": {"findings": []}, "đúng thương hiệu": {"findings": [], "must_show": []}, "Tìm từng dòng chữ": {"lines": [box("Cà Phê Đông Anh")]},
           "cắt rời": {"items": []},
           "LỜI BÀI HÁT": ([], {"is_song": False, "title": "", "artist": "", "url": "", "free": False, "confidence": "high"}), "Viết hướng dẫn": {"items": [{"id": "L1", "fix": "Đổi Câ thành Cà"}, {"id": "L99", "fix": "bịa"}], "summary": "Sửa chữ trước"}}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path)
    monkeypatch.setattr(config, "MOCK", True)
    with TestClient(server.app) as c:
        yield c


def real(monkeypatch, replies, base="https://blue.example/v1", **kw):
    monkeypatch.setattr(config, "MOCK", False)
    monkeypatch.setattr(config, "API_KEY", "test-key")
    monkeypatch.setattr(config, "MODEL", "claude-haiku-5-5")
    monkeypatch.setattr(config, "BASE_URL", base)
    monkeypatch.setattr(llm, "RETRY_WAIT", 0)
    monkeypatch.setattr(llm.Haiku, "known", {})
    fake, old = Fake(replies, **kw), llm.Haiku.__init__
    monkeypatch.setattr(llm.Haiku, "__init__", lambda self: old(self, httpx.MockTransport(fake)))
    return fake


def send(client, scenario="fix", brief=None, name="dung_dau.mp4", **data):
    b = {**OK, "required_texts": ["Cà Phê Đông Anh"], "text": "Quảng cáo quán", **(brief or {})}
    r = client.post("/api/runs", files={"video": (name, (SAMPLES / name).read_bytes())}, data={"brief": json.dumps(b), "scenario": scenario, **data})
    assert r.status_code == 200, r.text
    for _ in range(100):
        run = client.get("/api/runs/" + r.json()["id"]).json()
        if run["status"] not in ("RUNNING", "PASSED"):
            return run
        time.sleep(.05)
    raise AssertionError(run)


def test_full_real_path(client, monkeypatch):
    fake = real(monkeypatch, REPLIES)
    run = send(client)
    assert run["status"] == "NEEDS_FIX" and [f["code"] for f in run["findings"]] == ["TEXT_DIACRITIC", "AUDIO_NONE", "BLUR"]
    assert run["findings"][0]["fix"] == "Đổi Câ thành Cà" and run["summary"] == "Sửa chữ trước"
    assert run["checklist"]["required_texts"] == ["Cà Phê Đông Anh"]  # brief không để chữ nào trong ngoặc kép
    assert run["usage"]["calls"] == 6 == len(fake.sent) and run["usage"]["usd"] == pytest.approx(6 * .00015, abs=1e-5)
    assert all(k["model"] == "claude-haiku-5-5" and k["output_config"]["format"]["type"] == "json_schema" for k in fake.sent)
    # Giám khảo đọc chữ không được biết chữ đúng
    reader = next(k for k in fake.sent if "Chép lại chữ" in k["system"])
    assert "Đông Anh" not in reader["system"] + "".join(c.get("text", "") for c in reader["messages"][0]["content"])


def test_block_stops_before_tier2(client, monkeypatch):
    fake = real(monkeypatch, {**REPLIES, "soi rủi ro bản quyền": {"findings": [ip()]}})
    run = send(client)
    assert run["status"] == "BLOCKED" and len(fake.sent) == 1 and run["findings"] == []


def test_failed_judge_is_never_ready(client, monkeypatch):
    real(monkeypatch, {**REPLIES, "Chép lại chữ": {"frames": fr("Cà Phê Đông Anh", "Khai trương 1/1")}, "soi lỗi hình ảnh": httpx.ConnectError("mất mạng")})
    run = send(client)
    assert run["status"] == "INCOMPLETE" and "Hình người, nhân vật" not in run["passed"]


def test_truncated_answer_and_budget(client, monkeypatch):
    real(monkeypatch, REPLIES, stop="max_tokens")
    assert send(client)["status"] == "ERROR"
    monkeypatch.setattr(config, "BUDGET_USD", 0)
    assert "hạn mức" in send(client)["errors"][0]


def test_mock_scenarios(client):
    assert send(client, "block")["status"] == "BLOCKED"
    assert send(client, "fix")["status"] == "NEEDS_FIX"
    assert send(client, "ready")["status"] == "READY"
    run = send(client, "note")
    assert run["status"] == "READY" and run["rights"][0]["status"] == "note"


def test_insights_skip_mock(client, monkeypatch):
    send(client, "fix")
    assert client.get("/api/insights").json()["runs"] == 0
    real(monkeypatch, REPLIES)
    send(client)
    s = client.get("/api/insights").json()
    assert s["runs"] == 1 and s["issues"][0]["code"] == "TEXT_DIACRITIC"


def test_bad_input(client):
    bad = lambda name, body=b"x": client.post("/api/runs", files={"video": (name, body)}, data={"brief": "{}"})
    assert bad("a.exe").status_code == 415
    assert client.get("/api/runs/" + bad("a.mp4").json()["id"]).json()["status"] == "ERROR"
    assert client.get("/api/runs/..%2F..%2Fetc").status_code == 404


# ---------- cổng trung gian ----------
def test_routes():
    r = llm.routes("https://x.vn/v1/")
    assert r == [("anthropic", "https://x.vn/v1/messages"), ("openai", "https://x.vn/v1/chat/completions")]
    assert llm.routes("https://x.vn/api")[-1][1] == "https://x.vn/api/chat/completions"
    assert llm.routes("https://api.anthropic.com") == [("anthropic", "https://api.anthropic.com/v1/messages")]
    for bad in ("", "x.vn", "http://x.vn"):
        with pytest.raises(llm.JudgeError):
            llm.routes(bad)


@pytest.mark.parametrize("kw", [{"style": "openai"}, {"style": "openai", "strict_ok": False, "fence": True}, {"strict_ok": False}])
def test_gateways(client, monkeypatch, kw):
    fake = real(monkeypatch, REPLIES, **kw)
    run = send(client)
    assert run["status"] == "NEEDS_FIX" and run["usage"]["calls"] == 6
    assert all(s["_headers"]["authorization"] == "Bearer test-key" for s in fake.sent)
    if kw.get("style") == "openai":
        img = [c for c in fake.sent[0]["messages"][1]["content"] if c["type"] == "image_url"]
        assert img[0]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_bad_key_message_hides_key(client, monkeypatch):
    real(monkeypatch, {"": 401})
    run = send(client)
    assert run["status"] == "ERROR" and "key sai" in run["errors"][0] and "test-key" not in run["errors"][0]


def test_wrong_shape_rejected(client, monkeypatch):
    real(monkeypatch, {"": {"findings": [{"kind": "lạ"}]}})
    assert "không đúng khuôn" in send(client)["errors"][0]


def test_env_mapping():
    import os, subprocess, sys
    code = "from app import config as c; print(c.API_KEY, c.BASE_URL, c.MODEL, c.MOCK)"
    def run(**env):
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("BLUE_", "ANTHROPIC_")) and k not in ("MOCK", "MODEL")}
        return subprocess.run([sys.executable, "-c", code], env={**clean, **env}, capture_output=True, text=True, cwd=SAMPLES.parent).stdout.split()
    assert run(BLUE_API_KEY="k", BLUE_BASE_URL="https://b.vn", BLUE_MODEL_GENERATE="g", BLUE_MODEL_JUDGE="") == ["k", "https://b.vn", "g", "False"]
    assert run(BLUE_API_KEY="k", BLUE_BASE_URL="") == ["k", "claude-haiku-5-5", "False"]  # thiếu địa chỉ: để rỗng, không gửi đi đâu
    assert run()[-1] == "True"


def test_haiku_45_is_priced(monkeypatch):
    monkeypatch.setattr(config, "MODEL", "claude-haiku-4-5-20251001")
    u = llm.Usage()
    u.add(1_000_000, 100_000)
    assert u.dump()["usd"] == 1.5


# ---------- âm thanh ----------
def tone(sec, amp=0.3):
    return (amp * np.sin(np.arange(int(sec * audio.RATE)) * 0.17)).astype("float32")


def sound_codes(wave, dur=6):
    return [f.code for f in rules.check_audio(audio.measure(wave), dur)]


def test_sound_measures():
    quiet = np.zeros(3 * audio.RATE, "float32")
    assert sound_codes(None) == sound_codes(np.zeros(audio.RATE, "float32")) == ["AUDIO_NONE"]
    assert sound_codes(tone(6)) == []
    assert sound_codes(tone(6, 0.01)) == ["AUDIO_QUIET"]
    assert sound_codes(np.clip(tone(6, 3), -1, 1)) == ["AUDIO_CLIP_HEAVY"]
    m = audio.measure(np.concatenate([tone(1.5), quiet, tone(1.5)]))
    assert (m["silence"], m["silence_at"]) == (3.0, 1.5) and sound_codes(np.concatenate([tone(1.5), quiet, tone(1.5)])) == ["AUDIO_GAP"]
    assert audio.load_sound(SAMPLES / "dung_dau.mp4") is None


def heard(text):
    return [{"second": 1.0, "text": text, "words": [[1.0 + i, w] for i, w in enumerate(text.split())]}]


@pytest.mark.parametrize("text,code", [("Mời bạn ghé Cà phê Đông Anh.", None), ("Mời bạn ghé cà phê Đông Ánh", "VOICE_TONE"), ("Trời hôm nay đẹp", "VOICE_MISSING"), ("", "VOICE_MISSING")])
def test_voice(text, code):
    out = rules.check_voice(["ghé cà phê Đông Anh"], heard(text), True)
    assert [f.code for f in out] == ([code] if code else []) and all(f.confidence == "medium" for f in out)


def test_voice_goes_to_brand_judge_and_needs_human(client, monkeypatch):
    fake = real(monkeypatch, {**REPLIES, "Chép lại chữ": {"frames": fr("Cà Phê Đông Anh", "Khai trương 1/1")}})
    monkeypatch.setattr(audio, "load_sound", lambda p: tone(6))
    monkeypatch.setattr(audio, "transcribe", lambda w: heard("giảm năm mươi phần trăm"))
    monkeypatch.setattr(pipeline, "_look_closer", lambda *a: [])
    run = send(client, brief={"voice_lines": ["giảm mười lăm phần trăm"]})
    assert run["status"] == "HUMAN_REVIEW" and run["findings"][0]["code"].startswith("VOICE")
    judge = next(k for k in fake.sent if "đúng thương hiệu" in k["system"])
    assert "năm mươi" in judge["messages"][0]["content"][0]["text"]


def test_deaf_is_never_ready(client, monkeypatch):
    real(monkeypatch, {**REPLIES, "Chép lại chữ": {"frames": fr("Cà Phê Đông Anh", "Khai trương 1/1")}})
    def broken(_):
        raise audio.HearError("chưa tải được model")
    monkeypatch.setattr(audio, "load_sound", lambda p: tone(6))
    monkeypatch.setattr(audio, "transcribe", broken)
    assert send(client)["status"] == "INCOMPLETE"


@pytest.mark.parametrize("a,b", [("50%", "năm mươi phần trăm"), ("49.000đ", "bốn mươi chín nghìn đồng"), ("49k", "bốn mươi chín nghìn"), ("1/1", "một một"), ("105", "một trăm lẻ năm"),
                                 ("21", "hai mươi mốt"), ("1.250.000", "một triệu hai trăm năm mươi nghìn"), ("2026", "hai nghìn không trăm hai mươi sáu"), ("15", "mười lăm")])
def test_spoken_numbers(a, b):
    assert " ".join(rules.spoken(a)) == b


@pytest.mark.parametrize("text,bad", [
    ("Đã phê Đông Anh khai chương mục 1 tháng 1 giảm giá 50% cho 100 khách", 0),
    ("Tà Phi Đông Ánh khai chương mùng 1 tháng 1 giảm 15% cho 100 khách", 2)])
def test_voice_real_whisper_output(text, bad):
    out = rules.check_voice(["Cà phê Đông Anh", "khai trương mùng một tháng một", "giảm giá năm mươi phần trăm"], heard(text), True)
    assert len(out) == bad, [f.detail for f in out]


def test_split_numbers_are_joined():
    w = lambda t: SimpleNamespace(start=1.0, word=t)
    assert audio._join([w(" chỉ"), w(" 29"), w(".000"), w(" đồng.")]) == [[1.0, "chỉ"], [1.0, "29.000"], [1.0, "đồng."]]


# ---------- tra bài hát ----------
def song(**kw):
    return {"is_song": True, "title": "Bài X", "artist": "Ca sĩ Y", "url": "https://nhac.vn/x", "free": False, "confidence": "high", **kw}


@pytest.mark.parametrize("found,status", [(song(), "block"), (song(confidence="medium"), "block"), (song(confidence="low"), "note"), (song(url="https://bia.vn"), "note"),
                                          (song(title=""), "note"), (song(free=True), "note"), (song(free=True, confidence="medium"), "block")])
def test_song_rules(found, status):
    out = rules.song_issues(found, {"https://nhac.vn/x"}, 1.0)
    assert [i.status for i in out] == [status]


def test_song_blocks_in_tier1_and_costs_search(client, monkeypatch):
    fake = real(monkeypatch, {**REPLIES, "LỜI BÀI HÁT": (["https://nhac.vn/x"], song())})
    monkeypatch.setattr(audio, "load_sound", lambda p: tone(6))
    monkeypatch.setattr(audio, "transcribe", lambda w: heard("la la la"))
    monkeypatch.setattr(audio, "has_music", lambda w: True)
    run = send(client)
    assert run["status"] == "BLOCKED" and run["rights"][0]["link"] == "https://nhac.vn/x" and run["findings"] == []
    assert len(fake.sent) == 2 and fake.sent[1]["tools"][0]["max_uses"] == 2 and 0.01 < run["usage"]["usd"] < 0.011


def test_song_lookup_failure_is_noted(client, monkeypatch):
    real(monkeypatch, {**REPLIES, "LỜI BÀI HÁT": 500})
    monkeypatch.setattr(audio, "load_sound", lambda p: tone(6))
    monkeypatch.setattr(audio, "transcribe", lambda w: heard("la la la"))
    monkeypatch.setattr(audio, "has_music", lambda w: True)
    run = send(client)
    assert run["status"] == "NEEDS_FIX" and run["rights"][0]["label"] == "Chưa tra được nhạc"


@pytest.mark.parametrize("music,script,calls", [(False, [], 6), (True, ["la la la"], 6), (True, [], 7)])
def test_song_lookup_only_when_needed(client, monkeypatch, music, script, calls):
    fake = real(monkeypatch, REPLIES)
    monkeypatch.setattr(audio, "load_sound", lambda p: tone(6))
    monkeypatch.setattr(audio, "transcribe", lambda w: heard("la la la"))
    monkeypatch.setattr(audio, "has_music", lambda w: music)
    run = send(client, brief={"voice_lines": script})
    assert len(fake.sent) == calls and run["song_checked"] == (calls == 7)


# ---------- bốn chỗ sửa sau khi so với người chấm ----------
def test_only_quoted_brief_text_is_required():
    assert rules.quoted(["tên quán", "ngày khai trương"], "Quảng cáo có tên quán và ngày khai trương.") == []
    assert rules.quoted(["Mua 1 tặng 1"], "Có dòng “Mua 1 tặng 1” ở cuối") == ["Mua 1 tặng 1"]


def test_missing_scene_never_certain():
    ans = lambda *x: [{"item": i, "seen": s, "detail": "x"} for i, s in x]
    out = rules.check_must_show(["ly", "xe"], ans((1, "yes"), (2, "no"), (2, "no"), (9, "no")))
    assert [(f.code, f.confidence) for f in out] == [("BRIEF_MISS", "medium")] and "xe" in out[0].detail
    assert rules.check_must_show(["ly"], ans((1, "unsure"))) == []


def test_marks_of():
    from app.text import marks_of
    assert marks_of("Đồng") == {"mũ", "huyền"} and marks_of("trường") == {"móc", "huyền"} and marks_of("Anh") == marks_of("đ") == set()


BIG = {"mũ"}


@pytest.mark.parametrize("dong,conf", [([BIG, BIG], None), ([BIG | {"huyền"}] * 2, "high"), ([BIG, BIG | {"huyền"}], "medium"), ([BIG | {"huyền"}], "medium"), ([BIG | {"huyền"}, set()], "medium")])
def test_check_marks(dong, conf):
    out = rules.check_marks({"dong": ("đông", "Cà Phê Đông Anh")}, [[("dong", frozenset(m))] for m in dong], {"dong": {frozenset(BIG)}})
    assert [f.confidence for f in out] == ([conf] if conf else [])


def test_blur_not_hidden_by_sharp_text():
    import cv2
    from app.video import tile_sharpness
    rng = np.random.default_rng(1)
    sharp = cv2.GaussianBlur(rng.integers(0, 255, (720, 1280, 3), np.uint8), (0, 0), 1.2)
    soft = cv2.normalize(cv2.GaussianBlur(sharp, (0, 0), 8), None, 0, 255, cv2.NORM_MINMAX)
    cv2.putText(soft, "Ca Phe Dong Anh", (300, 600), cv2.FONT_HERSHEY_DUPLEX, 2.5, (255, 255, 255), 6)
    assert tile_sharpness(sharp) > 0.3 and tile_sharpness(soft) < 0.2


@pytest.mark.parametrize("dong,status", [("Đông", "READY"), ("Đồng", "NEEDS_FIX")])
def test_autocorrected_text_is_caught_by_closer_look(client, monkeypatch, dong, status):
    """Lượt đọc đầu nói đúng, nhưng cắt riêng từng tiếng thì lộ dấu sai."""
    from app import judges
    fake = real(monkeypatch, {**REPLIES, "Chép lại chữ": {"frames": fr("Cà Phê Đông Anh") + fr("Cà Phê Đông Anh", second=4.0)}})
    monkeypatch.setattr(judges, "marks", lambda l, crops: [{"image": k, "look": "", "written": truth[c.shape], "clear": True} for k, c in enumerate(crops, 1)])
    truth, old = {}, pipeline.word_crops
    right = {"ca": "Cà", "phe": "Phê", "dong": dong, "anh": "Anh"}
    def spy(*a):
        out = old(*a)
        truth.update({img.shape: right[w] for w, img in out})
        return out
    monkeypatch.setattr(pipeline, "word_crops", spy)
    run = send(client)
    assert run["status"] == status and len(truth) == 4
    looker = next(k for k in fake.sent if "Tìm từng dòng chữ" in k["system"])
    assert "Đông Anh" not in looker["system"] + "".join(c.get("text", "") for c in looker["messages"][0]["content"])


def test_unclear_marks_are_never_ready(client, monkeypatch):
    from app import judges
    real(monkeypatch, {**REPLIES, "Chép lại chữ": {"frames": fr("Cà Phê Đông Anh") + fr("Cà Phê Đông Anh", second=4.0)}})
    monkeypatch.setattr(judges, "marks", lambda l, crops: [{"image": k, "look": "", "written": "", "clear": False} for k, _ in enumerate(crops, 1)])
    run = send(client)
    assert run["status"] == "INCOMPLETE" and "chưa soi rõ" in run["errors"][0]


def test_rows_found_even_when_ai_height_is_wrong():
    import cv2
    from app.video import snap_rows
    rng, frames = np.random.default_rng(2), []
    for _ in range(3):  # nền đổi, chữ đứng yên
        f = cv2.GaussianBlur(rng.integers(0, 120, (720, 1280, 3), np.uint8), (0, 0), 3)
        cv2.putText(f, "Ca Phe Dong Anh", (320, 560), cv2.FONT_HERSHEY_DUPLEX, 2.5, (255, 255, 255), 6)
        cv2.putText(f, "Khai truong", (480, 640), cv2.FONT_HERSHEY_DUPLEX, 1.3, (255, 255, 255), 3)
        frames.append(f)
    out = snap_rows(frames, [{"text": t, "left": 240, "right": 780, "top": y, "bottom": y + 60} for t, y in (("Khai truong", 600), ("Ca Phe Dong Anh", 480))])
    assert [l["text"] for l in out] == ["Ca Phe Dong Anh", "Khai truong"]
    assert abs(out[0]["bottom"] * .72 - 560) < 25 and abs(out[1]["bottom"] * .72 - 640) < 20


def test_uncut_text_is_never_ready(client, monkeypatch):
    real(monkeypatch, {**REPLIES, "Chép lại chữ": {"frames": fr("Cà Phê Đông Anh")}, "Tìm từng dòng chữ": {"lines": []}})
    assert send(client)["status"] == "INCOMPLETE"


@pytest.mark.parametrize("second,status", [("Đông", "READY"), ("Đồng", "NEEDS_FIX")])
def test_second_look_settles_doubt(client, monkeypatch, second, status):
    from app import judges
    real(monkeypatch, {**REPLIES, "Chép lại chữ": {"frames": fr("Cà Phê Đông Anh") + fr("Cà Phê Đông Anh", second=4.0)}})
    calls, right, old = [], {"ca": "Cà", "phe": "Phê", "dong": "Đồng", "anh": "Anh"}, pipeline.word_crops
    shapes = {}
    def spy(*a):
        out = old(*a)
        shapes.update({img.shape: w for w, img in out})
        return out
    def marks(l, crops):
        calls.append(len(crops))
        say = right if len(calls) == 1 else {**right, "dong": second}
        return [{"image": k, "look": "", "written": say[shapes[c.shape]], "clear": True} for k, c in enumerate(crops, 1)]
    monkeypatch.setattr(pipeline, "word_crops", spy)
    monkeypatch.setattr(judges, "marks", marks)
    assert send(client)["status"] == status and calls == [8, 2]
