"""Lưu mỗi lần chấm thành một thư mục trong data/runs, và gom lỗi hay gặp."""
import json
import os
import re
import threading
import uuid
from collections import Counter
from datetime import datetime

from . import config
from .schema import CODES

_lock = threading.RLock()


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def run_dir(run_id):
    if not re.fullmatch(r"[0-9a-f]{12}", run_id):
        raise FileNotFoundError(run_id)
    return config.DATA / "runs" / run_id


def video_path(run_id):
    return next(run_dir(run_id).glob("video.*"))


def create(brief, scenario):
    run_id = uuid.uuid4().hex[:12]
    run_dir(run_id).mkdir(parents=True)
    run = {"id": run_id, "created": now(), "brief": brief.model_dump(), "scenario": scenario, "mock": config.MOCK, "model": config.MODEL,
           "prompt_version": config.PROMPT_VERSION, "status": "RUNNING", "stage": "Đang chờ", "rights": [], "findings": [], "passed": [],
           "errors": [], "summary": "", "usage": None}
    save(run)
    return run


def save(run):
    with _lock:
        p = run_dir(run["id"]) / "run.json"
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, p)


def load(run_id):
    with _lock:
        return json.loads((run_dir(run_id) / "run.json").read_text(encoding="utf-8"))


def update(run_id, **kw):
    with _lock:
        run = load(run_id)
        run.update(kw)
        save(run)
        return run


def all_runs():
    base = config.DATA / "runs"
    out = [load(p.parent.name) for p in base.glob("*/run.json")] if base.exists() else []
    return sorted(out, key=lambda r: r["created"], reverse=True)


def total_spend():
    return sum((r.get("usage") or {}).get("usd") or 0 for r in all_runs())


def insights():
    """Chỉ tính lần chấm thật, đúng model và phiên bản prompt hiện tại."""
    runs = [r for r in all_runs() if not r["mock"] and r["model"] == config.MODEL and r["prompt_version"] == config.PROMPT_VERSION]
    count = Counter()
    for r in runs:
        count.update({f["code"] for f in r["findings"] if f["confidence"] != "low"})
    weight = {"must": 3, "should": 1}
    issues = sorted(({"code": c, "label": CODES[c].label, "component": CODES[c].component, "level": CODES[c].level, "videos": n,
                      "priority": n * weight[CODES[c].level]} for c, n in count.items()), key=lambda x: -x["priority"])
    done = Counter(r["status"] for r in runs)
    return {"runs": len(runs), "ready": done["READY"], "blocked": done["BLOCKED"], "issues": issues, "spend": round(total_spend(), 4)}
