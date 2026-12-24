from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import ValidationError

from . import config, pipeline, store
from .schema import Brief
from .video import frame_at



@asynccontextmanager
async def lifespan(_):
    # Tắt server giữa chừng thì lần chấm dở không được treo mãi ở "đang chạy"
    for r in store.all_runs():
        if r["status"] in ("RUNNING", "PASSED"):
            store.update(r["id"], status="ERROR", stage="", errors=["Server bị tắt khi đang chấm. Hãy kiểm tra lại video này."])
    yield


app = FastAPI(title="Chấm video thương hiệu", lifespan=lifespan)
STATIC = Path(__file__).parent / "static"
VIDEO_EXT = {".mp4", ".mov", ".webm", ".m4v"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}


def _get(run_id):
    try:
        return store.load(run_id)
    except FileNotFoundError:
        raise HTTPException(404, "Không tìm thấy lần chấm này.")


async def _write(up: UploadFile, dest: Path, limit_mb):
    size = 0
    with dest.open("wb") as f:
        while chunk := await up.read(1 << 20):
            size += len(chunk)
            if size > limit_mb << 20:
                raise HTTPException(413, f"File quá {limit_mb} MB.")
            f.write(chunk)


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/api/config")
def cfg():
    return {"mock": config.MOCK, "model": config.MODEL, "budget": config.BUDGET_USD}


@app.post("/api/runs")
async def create(tasks: BackgroundTasks, video: UploadFile = File(...), brief: str = Form("{}"),
                 scenario: Literal["fix", "block", "note", "ready"] = Form("fix"), logo: list[UploadFile] = File([]), product: list[UploadFile] = File([])):
    try:
        b = Brief.model_validate_json(brief)
    except ValidationError:
        raise HTTPException(422, "Brief không đúng khuôn.")
    ext = Path(video.filename or "").suffix.lower()
    if ext not in VIDEO_EXT:
        raise HTTPException(415, "Chỉ nhận file .mp4, .mov, .webm, .m4v.")
    refs = [(k, u) for k, ups in (("logo", logo[:2]), ("product", product[:4])) for u in ups if u.filename]
    if any(Path(u.filename).suffix.lower() not in IMAGE_EXT for _, u in refs):
        raise HTTPException(415, "Logo và ảnh sản phẩm phải là .png, .jpg hoặc .webp.")
    run = store.create(b, scenario)
    d = store.run_dir(run["id"])
    try:
        await _write(video, d / f"video{ext}", config.MAX_UPLOAD_MB)
        for i, (kind, u) in enumerate(refs):
            await _write(u, d / f"ref_{kind}_{i}{Path(u.filename).suffix.lower()}", 20)
    except HTTPException as e:
        store.update(run["id"], status="ERROR", stage="", errors=[e.detail])
        raise
    tasks.add_task(pipeline.tier1, run["id"])
    return {"id": run["id"]}


@app.get("/api/runs")
def runs():
    return [{"id": r["id"], "created": r["created"], "title": r["brief"]["title"], "status": r["status"], "mock": r["mock"]} for r in store.all_runs()[:50]]


@app.get("/api/runs/{run_id}")
def one(run_id: str):
    return _get(run_id)


@app.get("/api/runs/{run_id}/video")
def video(run_id: str):
    _get(run_id)
    return FileResponse(store.video_path(run_id))


@app.get("/api/runs/{run_id}/frame")
def frame(run_id: str, t: float = 0):
    _get(run_id)
    jpg = frame_at(store.video_path(run_id), t)
    if jpg is None:
        raise HTTPException(404, "Không có khung hình ở giây này.")
    return Response(jpg, media_type="image/jpeg")


@app.get("/api/insights")
def insights():
    return store.insights()
