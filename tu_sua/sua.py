"""Vòng tự sửa: chấm, chọn cách sửa theo mã lỗi, dựng lại, chấm lại, rồi mới quyết có nhận bản sửa hay không."""
from app.text import norm

MAX_ROUNDS = 2


def _texts(p, b):
    p["chu"] = list(b["required_texts"])


def _ratio(p, b):
    p["ti_le"] = b["ratio"]


def _sound(p, b):
    p["tang_am"] = 0


def _voice(p, b):
    p["giong"] = " ".join(b["voice_lines"])
    p["tang_am"] = 0  # tiếng vỡ cũng làm máy nghe sai lời


# Chỉ những lỗi sửa được bằng cách dựng lại một lớp. Lỗi nằm trong cảnh quay hoặc bản quyền thì để người quyết.
FIXES = {
    "TEXT_DIACRITIC": ("Vẽ lại lớp chữ theo brief", _texts), "TEXT_WRONG": ("Vẽ lại lớp chữ theo brief", _texts), "TEXT_MISSING": ("Vẽ lại lớp chữ theo brief", _texts),
    "TEXT_EXTRA": ("Vẽ lại lớp chữ theo brief", _texts),
    "SPEC_RATIO": ("Dựng lại đúng tỉ lệ khung", _ratio), "AUDIO_CLIP_HEAVY": ("Đưa âm lượng về mức gốc", _sound),
    "VOICE_WRONG": ("Đọc lại theo kịch bản", _voice), "VOICE_MISSING": ("Đọc lại theo kịch bản", _voice),
}


def must(res):
    return {f["code"] for f in res["findings"] if f["level"] == "must" and f["confidence"] != "low"}


def extra_text(project, brief, res):
    """Chữ thừa so với brief. So ngay trên lớp chữ nên không cần AI, và không nhầm với biển hiệu có sẵn trong cảnh.
    Thêm sau khi người chấm chê một video có dòng chữ khách chỉ nói chuyện chứ không dặn ghi."""
    allowed = {norm(t) for t in brief["required_texts"]}
    more = [t for t in project["chu"] if t.strip() and norm(t) not in allowed and len(project["chu"]) > len(allowed)]
    if not more:
        return res
    f = {"code": "TEXT_EXTRA", "level": "must", "confidence": "high", "label": "Thừa chữ", "detail": "Brief không yêu cầu: " + " | ".join(more), "source": "code"}
    return {**res, "findings": [f, *res["findings"]], "status": "NEEDS_FIX" if res["status"] in ("READY", "HUMAN_REVIEW") else res["status"]}


def apply(project, brief, codes):
    p = {**project, "chu": list(project["chu"])}
    steps = []
    for c in sorted(codes):
        name, fn = FIXES[c]
        fn(p, brief)
        if name not in steps:
            steps.append(name)
    return p, steps


def better(old, new):
    """Nhận bản sửa khi không lớp nào đang tốt lại bị hỏng. So theo lớp chứ không theo mã lỗi: lớp vừa sửa được chép
    thẳng từ brief nên không thể tệ hơn bản cũ, kể cả khi bộ chấm nghe nhầm và báo sang mã khác.
    Lỗi trong cảnh quay không tính, vì sửa chữ hay tiếng thì không đụng tới cảnh."""
    layers = lambda res: {FIXES[c][1] for c in must(res) if c in FIXES}
    return new["status"] in ("READY", "HUMAN_REVIEW", "NEEDS_FIX") and layers(new) <= layers(old)


def run(project, brief, make, check, log=lambda s: None):
    """make(project, số) dựng video; check(số) chấm. Trả về toàn bộ quá trình."""
    make(project, 0)
    cur, res = project, extra_text(project, brief, check(0))
    trail = [{"ban": 0, "project": project, "cham": res}]
    kept, why = 0, []
    for k in range(1, MAX_ROUNDS + 1):
        todo = must(res) & set(FIXES)
        if res["status"] in ("BLOCKED", "ERROR", "INCOMPLETE") or not todo:
            break
        new, steps = apply(cur, brief, todo)
        if new == cur:  # đã đúng brief sẵn rồi, làm lại cũng ra y hệt
            why.append("Lớp chữ, khung và tiếng đã đúng brief, nghi bộ chấm báo nhầm")
            break
        log(f"  vòng {k}: {', '.join(steps)}")
        make(new, k)
        after = extra_text(new, brief, check(k))
        # Lỗi cũ hết mà bộ chấm đọc không xong: vẫn giữ bản sửa, nhưng bắt buộc có người xem
        unsure = after["status"] == "INCOMPLETE" and must(after) & set(FIXES) < todo
        ok = better(res, after) or unsure
        trail.append({"ban": k, "project": new, "cham": after, "buoc": steps, "sua_loi": sorted(todo), "nhan": ok})
        if not ok:
            why.append("Sửa xong không đỡ hơn nên giữ bản trước")
            break
        cur, res, kept = new, after, k
        if unsure:
            why.append("Đã sửa nhưng bộ chấm chưa kiểm lại chắc được")
            break
    if res["status"] == "READY":
        end = "TU_TRA"
    else:
        end = "CHUYEN_NGUOI"
        if res["status"] == "BLOCKED":
            why.append("Dính bản quyền, máy không tự gỡ")
        elif res["status"] in ("ERROR", "INCOMPLETE") and not why:
            why.append("Bộ chấm chưa chấm xong: " + "; ".join(res.get("errors", [])))
        elif rest := must(res) - set(FIXES):
            why.append("Còn lỗi phải người xem: " + ", ".join(sorted({f["label"] for f in res["findings"] if f["code"] in rest})))
        elif must(res) and not why:
            why.append(f"Hết {MAX_ROUNDS} vòng mà vẫn còn lỗi")
        elif not must(res) and not why:
            why.append("Bộ chấm chưa chắc")
    return {"ket": end, "giu_ban": kept, "vi_sao": why, "qua_trinh": trail}
