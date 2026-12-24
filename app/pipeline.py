"""Tầng 1 bản quyền -> (dừng nếu bị chặn) -> tầng 2 -> hướng dẫn cải thiện."""
import random
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

from . import audio, config, judges, llm as llm_mod, rules, store
from .schema import BRAND_CODES, VISUAL_CODES, Brief, RightsIssue
from .text import marks_of, same_word, strip_marks
from .video import read_clip, snap_rows, word_crops


def _load_refs(run_dir):
    out = []
    for p in sorted(run_dir.glob("ref_*")):
        img = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)  # imread hỏng với đường dẫn có dấu trên Windows
        if img is not None:
            out.append(("logo" if p.name.startswith("ref_logo") else "sản phẩm", img))
    return out


def _spend(run, llm):
    u, old = llm.usage.dump(), run.get("usage") or {}
    run["usage"] = {k: (round((old.get(k) or 0) + (u[k] or 0), 5) if u[k] is not None else None) for k in u}


def tier1(run_id):
    run = store.load(run_id)
    brief, llm = Brief(**run["brief"]), llm_mod.make(run["scenario"])
    try:
        if not llm.mock and store.total_spend() >= config.BUDGET_USD:
            raise llm_mod.JudgeError(f"Đã chạm hạn mức {config.BUDGET_USD:g} USD trong file .env")
        store.update(run_id, stage="Đang đọc video")
        clip = read_clip(store.video_path(run_id))
        store.update(run_id, stage="Tầng 1: đang soi bản quyền",
                     video={"width": clip.width, "height": clip.height, "fps": clip.fps, "duration": clip.duration, **clip.metrics})
        issues = rules.rights_issues(judges.rights(llm, clip, brief, _load_refs(store.run_dir(run_id))), brief, clip.duration)
        ear = None
        if rules.tier1_status(issues) == "PASSED":  # hình đã bị chặn thì khỏi nghe
            store.update(run_id, stage="Tầng 1: đang nghe và tra nhạc")
            ear = _listen(run_id, llm)
            issues += _check_song(llm, ear, brief, len(issues) + 1)
        status = rules.tier1_status(issues)
        run = store.load(run_id)
        _spend(run, llm)
        run.update(rights=[i.model_dump() for i in issues], status=status, stage="")
        store.save(run)
    except (llm_mod.JudgeError, ValueError) as e:
        run = store.load(run_id)
        _spend(run, llm)
        run.update(status="ERROR", stage="", errors=[str(e)])
        store.save(run)
        return
    except Exception as e:
        store.update(run_id, status="ERROR", stage="", errors=[f"Lỗi ngoài dự kiến: {type(e).__name__}"])
        raise
    if status == "PASSED":
        tier2(run_id, clip, ear)


def _listen(run_id, llm):
    """Trả về {"sound", "heard", "error"}. Nghe hỏng thì vẫn chạy tiếp, nhưng cuối cùng không được báo sẵn sàng."""
    try:
        wave = audio.load_sound(store.video_path(run_id))
        info = audio.measure(wave)
        heard = audio.transcribe(wave) if info["has_sound"] and not llm.mock else []
        return {"sound": info, "heard": heard, "music": bool(heard) and audio.has_music(wave), "error": None}
    except audio.HearError as e:
        return {"sound": None, "heard": [], "music": False, "error": f"audio: {e}"}


def _check_song(llm, ear, brief, start):
    # Chỉ tốn token khi có nhạc, có lời, và lời đó không phải kịch bản đã khai
    if not ear["music"] or rules.only_script(brief.voice_lines, ear["heard"]):
        return []
    ear["song_checked"] = True
    second = ear["heard"][0]["second"]
    try:
        found, links = judges.song(llm, ear["heard"], brief)
    except llm_mod.JudgeError as e:
        return [RightsIssue(id=f"R{start}", kind="music", label="Chưa tra được nhạc", status="note", second=second,
                            detail=str(e).removeprefix("song: "), action="Tự kiểm tra nguồn nhạc, hoặc chấm lại video.")]
    return rules.song_issues(found, links, second, start)


def _look_closer(llm, clip, texts, transcript, findings, errors):
    """Chữ mà lượt đọc đầu nói là đúng thì cắt từng tiếng ở hai khung ra soi lại dấu."""
    wanted = rules.words_to_check(texts, findings)
    if not wanted:
        return []
    times = set()  # mỗi dòng chữ soi ở hai khung
    for want in texts:
        need = {strip_marks(w) for w in want.split()} & set(wanted)
        full = [f["second"] for f in transcript if need and need <= set(strip_marks(" ".join(l["text"] for l in f["lines"] if l["legible"])).split())]
        times |= {full[len(full) // 3], full[-1]} if full else set()
    crops, trace = [], []  # crops: (khung thứ mấy, tiếng, ảnh)
    for k, t in enumerate(sorted(times)[:6]):
        i = min(range(len(clip.frames)), key=lambda n: abs(clip.frames[n][0] - t))
        frame = clip.frames[i][1]
        found = judges.locate(llm, frame)
        lines = snap_rows([f for _, f in clip.frames[max(0, i - 1):i + 2]], found) or snap_rows([frame], found)  # chữ đang chạy thì chỉ dùng một khung
        trace.append({"second": t, "lines": lines})
        crops += [(k, w, img) for w, img in word_crops(frame, lines, wanted)]
    if not crops:
        raise llm_mod.JudgeError("text: chưa cắt được chữ ra để soi dấu")
    random.Random(7).shuffle(crops)  # xếp lẫn để AI không đọc ra cả câu
    ok = {}
    for want in texts:
        for w in want.split():
            ok.setdefault(strip_marks(w), set()).add(marks_of(w))

    def look(batch):
        answers = {int(a["image"]): a for a in judges.marks(llm, [c[2] for c in batch])}
        trace.append([{"word": w, **answers.get(n, {})} for n, (_, w, _) in enumerate(batch, 1)])
        return [(w, marks_of(t)) for n, (_, w, _) in enumerate(batch, 1) if n in answers and answers[n]["clear"]
                for t in [x for x in answers[n]["written"].split() if same_word(x, w)][:1]]

    looks = [look(crops)]
    # Tiếng bị nghi sai hoặc chưa rõ thì soi lại lần hai bằng ảnh xám, trước khi kết luận
    doubt = {w for w, m in looks[0] if m not in ok[w]} | (set(wanted) - {w for w, _ in looks[0]})
    if doubt:
        again = [(k, w, cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)) for k, w, img in reversed(crops) if w in doubt]
        second = look(again)
        # Lượt đọc cả câu và lượt soi kỹ này đều nói đúng thì hai chọi một: bỏ nghi ngờ của lượt đầu
        cleared = {w for w in doubt if (seen := [m for p, m in second if p == w]) and all(m in ok[w] for m in seen)}
        looks = [[(w, m) for w, m in looks[0] if w not in cleared], second]
    findings += rules.check_marks(wanted, looks, ok)
    # Tiếng nào chưa soi rõ thì phải nói ra, không được lặng lẽ cho qua
    unclear = [wanted[w][0] for w in wanted if not any(w == p for look in looks for p, _ in look)]
    if unclear:
        errors.append("text: chưa soi rõ dấu của: " + ", ".join(unclear))
    return trace


def tier2(run_id, clip, ear):
    try:
        _tier2(run_id, clip, ear)
    except Exception as e:
        store.update(run_id, status="ERROR", stage="", errors=[f"Lỗi ngoài dự kiến: {type(e).__name__}"])
        raise


def _tier2(run_id, clip, ear):
    run = store.update(run_id, status="PASSED", stage="Tầng 2: đang chấm chất lượng và thương hiệu")
    brief, llm = Brief(**run["brief"]), llm_mod.make(run["scenario"])
    refs, errors = _load_refs(store.run_dir(run_id)), []

    checklist = {"required_texts": [], "must_show": [], "forbidden": []}
    if brief.text.strip():
        try:
            checklist = judges.read_brief(llm, brief)
        except llm_mod.JudgeError as e:
            errors.append(str(e))
    # Chữ người dùng tự nhập là chuẩn; chữ AI rút từ brief chỉ thêm vào khi brief để trong ngoặc kép
    texts, seen = [], set()
    for t in brief.required_texts + rules.quoted(checklist["required_texts"], brief.text):
        if rules.strip_marks(t) and rules.strip_marks(t) not in seen:
            seen.add(rules.strip_marks(t))
            texts.append(t.strip())
    checklist = {"required_texts": texts, "must_show": checklist["must_show"], "forbidden": brief.forbidden + checklist["forbidden"]}

    findings = rules.check_spec(clip, brief)
    transcript, heard, sound = [], ear["heard"], ear["sound"]
    if ear["error"]:
        errors.append(ear["error"])
    else:
        findings += rules.check_audio(sound, clip.duration)
        if not llm.mock:
            findings += rules.check_voice(brief.voice_lines, heard, sound["has_sound"])

    with ThreadPoolExecutor(3) as pool:
        jobs = {"text": pool.submit(judges.read_text, llm, clip), "visual": pool.submit(judges.visual, llm, clip),
                "brand": pool.submit(judges.brand, llm, clip, brief, checklist, refs, heard)}
        for name, job in jobs.items():
            try:
                raw = job.result()
            except llm_mod.JudgeError as e:
                errors.append(str(e))
                continue
            if name == "text":
                transcript = raw
                findings += rules.check_texts(texts, raw)
            elif name == "brand":
                findings += rules.clean_ai(raw["findings"], clip.duration, BRAND_CODES) + rules.check_must_show(checklist["must_show"], raw["must_show"])
            else:
                findings += rules.clean_ai(raw, clip.duration, VISUAL_CODES)
    looks = []
    if transcript and not llm.mock:
        try:
            looks = _look_closer(llm, clip, texts, transcript, findings, errors)
        except llm_mod.JudgeError as e:
            errors.append(str(e))

    findings.sort(key=lambda f: (f.level != "must", {"high": 0, "medium": 1, "low": 2}[f.confidence], f.second or 0))
    for k, f in enumerate(findings, 1):
        f.id = f"L{k}"
    status, summary = rules.decide(findings, errors), ""
    if findings:
        store.update(run_id, stage="Đang viết hướng dẫn cải thiện")
        try:
            tips = judges.advice(llm, findings, brief)
            by_id = {f.id: f for f in findings}
            for t in tips["items"]:
                if t["id"] in by_id and t["fix"].strip():
                    by_id[t["id"]].fix = t["fix"].strip()
            summary = tips["summary"].strip()
        except llm_mod.JudgeError:
            pass  # vẫn còn hướng dẫn mặc định theo từng mã lỗi

    failed = {f.code for f in findings}
    checks = [("Tỉ lệ khung hình", {"SPEC_RATIO"}), ("Thời lượng", {"SPEC_DURATION"}), ("Độ phân giải", {"SPEC_RESOLUTION"}), ("Độ nét", {"BLUR", "BLUR_HEAVY"})]
    checks = [c for c in checks if c[0] != "Thời lượng" or brief.min_seconds or brief.max_seconds]
    done = {n for n in ("text", "visual", "brand", "audio") if not any(e.startswith(n + ":") for e in errors)}
    if "text" in done and texts:
        checks.append(("Chữ bắt buộc", {"TEXT_DIACRITIC", "TEXT_WRONG", "TEXT_MISSING"}))
    if "audio" in done and sound["has_sound"]:
        checks.append(("Âm thanh", {"AUDIO_QUIET", "AUDIO_CLIP", "AUDIO_CLIP_HEAVY", "AUDIO_GAP"}))
        if brief.voice_lines and not llm.mock:
            checks.append(("Lời đọc", {"VOICE_WRONG", "VOICE_MISSING"}))
    if "visual" in done:
        checks += [("Hình người, nhân vật", {"ANATOMY", "IDENTITY"}), ("Chuyển động, vật thể", {"OBJECT_POP", "PHYSICS", "FLICKER", "STATIC"})]
    if "brand" in done:
        checks.append(("Brief", {"BRIEF_MISS", "FORBIDDEN"}))
        if any(n == "logo" for n, _ in refs):
            checks.append(("Logo", {"LOGO_WRONG"}))
        if any(n == "sản phẩm" for n, _ in refs):
            checks.append(("Sản phẩm", {"PRODUCT_WRONG"}))

    run = store.load(run_id)
    _spend(run, llm)
    run.update(status=status, stage="", errors=errors, findings=[f.model_dump() for f in findings], checklist=checklist,
               transcript=transcript, marks_seen=looks, sound=sound, song_checked=ear.get("song_checked", False), heard=[{"second": h["second"], "text": h["text"]} for h in heard], summary=summary, passed=[n for n, codes in checks if not codes & failed])
    store.save(run)
