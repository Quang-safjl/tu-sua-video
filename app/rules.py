"""Luật cố định: so chữ, xét bản quyền, quyết định cuối. Cùng đầu vào luôn ra cùng kết quả."""
import re
import unicodedata
from difflib import SequenceMatcher

from .schema import CODES, IP_KINDS, Brief, Finding, RightsIssue
from .text import marks_of, norm, strip_marks


def _windows(line, n_words):
    w = line.split()
    for size in {n_words, n_words - 1, n_words + 1}:
        if size > 0:
            for i in range(max(1, len(w) - size + 1)):
                yield " ".join(w[i:i + size])


def make(code, detail, second=None, confidence="high", source="code"):
    c = CODES[code]
    return Finding(id="", code=code, label=c.label, level=c.level, second=second, detail=detail,
                   confidence=confidence, source=source, component=c.component, fix=c.fix)


def check_texts(required, frames):
    out, bad = [], None
    for want in required:
        target, plain = norm(want), strip_marks(want)
        if not target:
            continue
        exact, marks, near = False, None, (0.0, None, "", True)
        for fr in frames:
            legible = all(l["legible"] for l in fr["lines"])
            joined = norm(" ".join(l["text"] for l in fr["lines"]))
            here = f" {target} " in f" {joined} "
            exact = exact or here
            for win in _windows(joined, len(target.split())):
                if win == target:
                    continue
                if strip_marks(win) == plain and not here and marks is None:
                    marks = (fr["second"], win, legible)
                r = SequenceMatcher(None, win, target).ratio()
                if r > near[0]:
                    near = (r, fr["second"], win, legible)
        if marks:
            sec, seen, ok = marks
            # Có khung đúng, có khung sai: có thể AI đọc nhầm, nên để người xem lại
            sure = "high" if ok and not exact else "medium"
            out.append(make("TEXT_DIACRITIC", f"Đọc được “{seen}”, brief yêu cầu “{want}”", sec, sure, "ai"))
        elif exact:
            continue
        elif near[0] >= 0.75:
            out.append(make("TEXT_WRONG", f"Đọc được “{near[2]}”, brief yêu cầu “{want}”", near[1], "high" if near[3] else "medium", "ai"))
        else:
            out.append(make("TEXT_MISSING", f"Không thấy dòng “{want}” trong các khung đã xem", None, "medium" if any(not l["legible"] for f in frames for l in f["lines"]) else "high", "ai"))
    for fr in frames:
        if bad is None and any(not l["legible"] for l in fr["lines"]):
            bad = fr
    if bad:
        words = next(l["text"] for l in bad["lines"] if not l["legible"])
        out.append(make("TEXT_UNREADABLE", f"Dòng “{words}” khó đọc", bad["second"], "medium", "ai"))
    return out


def quoted(texts, brief_text):
    """Chữ AI rút từ brief chỉ được tính khi brief đặt nó trong ngoặc kép.
    "có tên quán" là lời mô tả, không phải chữ cần in lên video."""
    inside = " | ".join(norm(m) for m in re.findall(r"[“\"«]([^”\"»]+)[”\"»]", brief_text))
    return [t for t in texts if norm(t) and norm(t) in inside]


def words_to_check(required, found):
    """Các tiếng cần soi lại dấu: chỉ những dòng mà lượt đọc đầu nói là đúng, vì AI hay tự sửa chữ sai."""
    bad = " ".join(f.detail for f in found if f.code.startswith("TEXT_"))
    return {strip_marks(w): (w, want) for want in required if f"“{want}”" not in bad for w in norm(want).split() if strip_marks(w).isalpha()}


def check_marks(wanted, looks, words_ok):
    """looks: mỗi khung là danh sách (tiếng không dấu, tập dấu nhìn thấy). Phần lớn lượt soi cùng thấy một kiểu sai thì chắc, lẫn lộn thì để người xem.
    words_ok: các cách viết đúng của cùng một tiếng không dấu."""
    out, seen = [], {}
    for look in looks:
        for plain, marks in look:
            if plain in wanted:
                seen.setdefault(plain, []).append(marks)
    for plain, all_marks in seen.items():
        wrong = [m for m in all_marks if m not in words_ok[plain]]
        if len(wrong) > len(all_marks) / 4:  # sai 1 trong 4 lượt soi thì coi như nhìn nhầm
            word, want = wanted[plain]
            sure = len(wrong) >= 2 and len(wrong) >= len(all_marks) * 0.75 and len(set(wrong)) == 1
            has = ", ".join(sorted(wrong[0])) or "không có dấu"
            need = ", ".join(sorted(marks_of(word))) or "không có dấu"
            out.append(make("TEXT_DIACRITIC", f"Soi riêng tiếng “{word}” trong “{want}”: thấy {has}, đúng phải là {need}", None, "high" if sure else "medium", "ai"))
    return out


def check_must_show(items, answers):
    """AI chỉ xem ảnh rời nên không bao giờ được coi là chắc khi nói thiếu cảnh."""
    out, done = [], set()
    for a in answers:
        k = a["item"]
        if a["seen"] == "no" and k == int(k) and 1 <= k <= len(items) and k not in done:
            done.add(k)
            out.append(make("BRIEF_MISS", f"Không thấy “{items[int(k) - 1]}”. {a['detail'].strip()}", None, "medium", "ai"))
    return out


def check_spec(clip, brief: Brief):
    out = []
    try:
        a, b = (float(x) for x in brief.ratio.split(":"))
        if b and abs((clip.width / clip.height) / (a / b) - 1) > 0.02:
            out.append(make("SPEC_RATIO", f"Video {clip.width}×{clip.height}, brief yêu cầu {brief.ratio}"))
    except (ValueError, ZeroDivisionError):
        pass
    if (brief.min_seconds and clip.duration < brief.min_seconds - 0.1) or (brief.max_seconds and clip.duration > brief.max_seconds + 0.1):
        out.append(make("SPEC_DURATION", f"Video dài {clip.duration} giây, brief yêu cầu {brief.min_seconds:g}–{brief.max_seconds:g} giây"))
    if min(clip.width, clip.height) < brief.min_short_side:
        out.append(make("SPEC_RESOLUTION", f"Cạnh ngắn {min(clip.width, clip.height)}px, cần ít nhất {brief.min_short_side}px"))
    m = clip.metrics
    # Các ngưỡng dưới đây là mức tạm, chưa chỉnh theo dữ liệu thật nên chỉ để mức "nên sửa"
    if m["flicker_hits"] >= 3:
        out.append(make("FLICKER", f"Độ sáng nhảy bất thường {m['flicker_hits']} lần", m["flicker_at"], "medium"))
    if m["still_share"] > 0.9:
        out.append(make("STATIC", f"{m['still_share']:.0%} thời lượng gần như không chuyển động", None, "medium"))
    # Ngưỡng nét chỉnh trên bộ 20 video ngày 23/12: video tốt từ 0,31 trở lên, bản làm mờ là 0,18.
    # Mới có một video mờ để chỉnh, và hình đồ hoạ phẳng dễ bị đo nhầm, nên chỉ chuyển người xem
    net = m.get("tile_sharpness")
    if net is not None and net < 0.20:
        out.append(make("BLUR_HEAVY", f"Độ nét đo được {net}, video tốt thường từ 0,31 trở lên", None, "medium"))
    elif net is not None and net < 0.27:
        out.append(make("BLUR", f"Độ nét đo được {net}, hơi thấp", None, "medium"))
    return out


def check_audio(m, duration):
    """Các ngưỡng là mức tạm, chưa chỉnh theo dữ liệu thật nên chỉ để mức "nên sửa"."""
    if not m["has_sound"]:
        return [make("AUDIO_NONE", "Không có đường tiếng, hoặc cả video im lặng")]
    out = []
    if m["loudness_db"] < -32:
        out.append(make("AUDIO_QUIET", f"Độ to đo được {m['loudness_db']} dB, khá nhỏ", None, "medium"))
    if m["clipped_share"] > 0.05:
        out.append(make("AUDIO_CLIP_HEAVY", f"{m['clipped_share']:.1%} âm thanh chạm mức tối đa, nghe sẽ rè"))
    elif m["clipped_share"] > 0.001:
        out.append(make("AUDIO_CLIP", f"{m['clipped_share']:.1%} âm thanh chạm mức tối đa", None, "medium"))
    if m["silence"] >= max(2.0, duration * 0.25):
        out.append(make("AUDIO_GAP", f"Im lặng liền {m['silence']} giây", m["silence_at"], "medium"))
    return out


_DIGIT = "không một hai ba bốn năm sáu bảy tám chín".split()
_NUMBER = set(_DIGIT) | set("mười mươi mốt lăm tư trăm nghìn triệu tỷ".split())


def _say_group(n, full):
    h, t, u = n // 100, n // 10 % 10, n % 10
    out = [_DIGIT[h], "trăm"] if h or full else []
    if t == 0 and u and out:
        out.append("lẻ")
    elif t == 1:
        out.append("mười")
    elif t > 1:
        out += [_DIGIT[t], "mươi"]
    if u:
        out.append("lăm" if u == 5 and t else "mốt" if u == 1 and t > 1 else _DIGIT[u])
    return out


def say_number(n):
    if n == 0:
        return "không"
    if n >= 10 ** 12:
        return " ".join(_DIGIT[int(c)] for c in str(n))
    out = []
    for unit, name in ((10 ** 9, "tỷ"), (10 ** 6, "triệu"), (1000, "nghìn"), (1, "")):
        g, n = divmod(n, unit)
        if g:
            out += _say_group(g, bool(out)) + ([name] if name else [])
    return " ".join(out)


def spoken(s):
    """Đưa về cùng cách đọc: 50% -> năm mươi phần trăm, 49.000đ -> bốn mươi chín nghìn đồng."""
    s = re.sub(r"(?<=\d)[.,](?=\d{3}(?!\d))", "", unicodedata.normalize("NFC", s).casefold())
    s = re.sub(r"(?<=\d)\s*(?:đ|vnd|vnđ)(?!\w)", " đồng", re.sub(r"(?<=\d)k(?!\w)", "000", s)).replace("%", " phần trăm")
    s = norm(re.sub(r"\d+", lambda m: f" {say_number(int(m[0]))} ", s.replace("/", " ")))
    swap = {"ngàn": "nghìn", "linh": "lẻ", "tỉ": "tỷ", "mồng": "mùng"}
    return [swap.get(w, w) for w in s.split()]


def _sound(word):
    """Bỏ dấu và gộp các âm đầu Whisper hay lẫn: tr/ch, s/x, d/gi/r."""
    w = strip_marks(word)
    for a, b in (("tr", "ch"), ("gi", "d"), ("r", "d"), ("s", "x")):
        if w.startswith(a) and len(w) > len(a):
            return b + w[len(a):]
    return w


def check_voice(required, heard, has_sound):
    """So lời nghe được với kịch bản. Whisper hay nhầm âm đầu nên lệch nhẹ thì bỏ qua;
    chỉ báo khi sai số, sai dấu, hoặc cả câu khác hẳn. Không bao giờ để mức "chắc"."""
    words = [(t, n) for part in heard for t, w in part["words"] for n in spoken(w)]
    out = []
    for want in required:
        target = spoken(want)
        if not target:
            continue
        if not has_sound:
            out.append(make("VOICE_MISSING", f"Video không có tiếng, kịch bản cần “{want}”"))
            continue
        plain, best = " ".join(map(_sound, target)), (0.0, [])
        for size in sorted(range(max(1, len(target) - 2), len(target) + 3), key=lambda k: abs(k - len(target))):
            for i in range(max(1, len(words) - size + 1)):
                win = words[i:i + size]
                r = SequenceMatcher(None, " ".join(_sound(w) for _, w in win), plain, autojunk=False).ratio()
                if win and r > best[0]:
                    best = (r, win)
        ratio, win = best
        got = [w for _, w in win]
        if ratio < 0.6:
            out.append(make("VOICE_MISSING", f"Không nghe thấy câu “{want}”", None, "medium", "ai"))
            continue
        numbers = [w for w in got if w in _NUMBER] != [w for w in target if w in _NUMBER]
        tone = next(((g, t) for g, t in zip(got, target) if g != t and strip_marks(g) == strip_marks(t)), None) if len(got) == len(target) else None
        said = f"Nghe được “{' '.join(got)}”, kịch bản là “{want}”"
        if numbers:
            out.append(make("VOICE_WRONG", "Có thể đọc sai số. " + said, win[0][0], "medium", "ai"))
        elif tone:
            out.append(make("VOICE_TONE", f"“{tone[0]}” thay vì “{tone[1]}”. " + said, win[0][0], "medium", "ai"))
        elif ratio < 0.75:
            out.append(make("VOICE_WRONG", said, win[0][0], "medium", "ai"))
    return out


def clean_ai(raw, duration, allowed):
    """Bỏ lỗi AI không chỉ ra được giây hợp lệ, không mô tả, hoặc dùng mã lạ."""
    out, seen = [], set()
    for r in raw:
        sec, detail = r.get("second"), (r.get("detail") or "").strip()
        if r.get("code") not in allowed or not detail or not isinstance(sec, (int, float)) or not 0 <= sec <= duration + 0.5:
            continue
        key = (r["code"], round(sec))
        if key not in seen:
            seen.add(key)
            out.append(make(r["code"], detail, None if r["code"] == "BRIEF_MISS" else round(float(sec), 2), r["confidence"], "ai"))
    return out


# ---------- Tầng 1 ----------
def rights_issues(raw, brief: Brief, duration):
    """Chắc hoặc nghi vừa thì chặn. Nghi ít và có mặt người thì chỉ ghi lưu ý, không chặn."""
    out, own, seen = [], norm(brief.brand), set()
    for r in raw:
        sec, detail, name = r.get("second"), (r.get("detail") or "").strip(), (r.get("name") or "").strip()
        if r.get("kind") not in IP_KINDS or not detail or not isinstance(sec, (int, float)) or not 0 <= sec <= duration + 0.5:
            continue
        if len(own) >= 2 and re.search(rf"(?<!\w){re.escape(own)}(?!\w)", norm(name)):
            continue
        key = (r["kind"], "" if r["kind"] == "person" else norm(name) or detail)
        if key in seen:
            continue
        seen.add(key)
        if r["kind"] == "person":
            status, action = "note", "Nếu là người thật thì cần họ đồng ý, và có thể phải gắn nhãn nội dung AI."
        elif r["confidence"] in ("high", "medium"):
            status, action = "block", "Xoá hoặc thay chi tiết này rồi kiểm tra lại."
        else:
            status, action = "note", "Dấu hiệu yếu nên không chặn, nhưng nên xem lại."
        out.append(RightsIssue(id=f"R{len(out) + 1}", kind=r["kind"], label=IP_KINDS[r["kind"]], status=status, second=sec,
                               detail=f"{detail} (giống: {name})" if name and r["kind"] != "person" else detail, action=action))
    return out


def only_script(voice_lines, heard):
    """Lời nghe được chỉ gồm kịch bản đã khai: khỏi tra bài hát."""
    script = [w for line in voice_lines for w in spoken(line)]
    said = [w for part in heard for _, w in part["words"] for w in spoken(w)]
    return bool(script) and len(said) <= len(script) * 1.2 + 2 and not check_voice(voice_lines, heard, True)


def song_issues(found, links, second, start=1):
    """Tìm ra bài hát có thật thì chặn. Địa chỉ web AI đưa ra phải nằm trong kết quả tìm mạng, không thì coi như nó đoán."""
    if not found["is_song"]:
        return []
    title, artist, url = (found[k].strip() for k in ("title", "artist", "url"))
    base = {"id": f"R{start}", "kind": "music", "label": "Bài hát có chủ", "second": second}
    name = f"“{title}”" + (f" ({artist})" if artist else "")
    if title and url in links and found["confidence"] != "low":
        if found["free"] and found["confidence"] == "high":
            return [RightsIssue(**{**base, "label": "Bài hát có thể dùng tự do"}, status="note", link=url, detail=f"Lời nghe được khớp với {name}",
                                action="Lời bài có thể đã tự do, nhưng bản thu vẫn có thể có chủ. Nên xem lại nguồn bản thu.")]
        return [RightsIssue(**base, status="block", link=url, detail=f"Lời nghe được khớp với {name}", action="Thay nhạc khác rồi kiểm tra lại.")]
    return [RightsIssue(**{**base, "label": "Có tiếng hát nhưng chưa tra ra bài"}, status="note",
                        detail="Máy nghe thấy lời giống lời bài hát nhưng không tìm được bài nào khớp chắc.", action="Tự kiểm tra lại nguồn nhạc trước khi đăng.")]


def tier1_status(issues):
    return "BLOCKED" if any(i.status == "block" for i in issues) else "PASSED"


# ---------- Tầng 2 ----------
def decide(findings, errors):
    """Giám khảo nào hỏng thì không bao giờ được báo sẵn sàng."""
    must = [f for f in findings if f.level == "must"]
    if any(f.confidence == "high" for f in must):
        return "NEEDS_FIX"
    if errors:
        return "INCOMPLETE"
    if must:
        return "HUMAN_REVIEW"
    return "READY"
