"""Phần đo bằng code: thông số, nhấp nháy, đứng hình, mờ, và cắt khung hình."""
import base64
import itertools
import math
from dataclasses import dataclass, field

import cv2
import numpy as np

from .text import strip_marks


@dataclass
class Clip:
    width: int
    height: int
    fps: float
    duration: float
    frames: list[tuple[float, np.ndarray]] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)


def _small_gray(frame):
    h, w = frame.shape[:2]
    s = 160 / max(h, w)
    return cv2.cvtColor(cv2.resize(frame, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)


def tile_sharpness(frame, n=8):
    """Độ nét từng ô: làm mờ thêm rồi xem mất bao nhiêu nét. Hình đã mờ sẵn thì mất ít.
    Chấm theo ô để dòng chữ ghép sắc nét không che được nền mờ."""
    g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    s = 720 / min(g.shape)
    if s < 1:
        g = cv2.resize(g, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    g = cv2.GaussianBlur(g, (0, 0), 0.8).astype(np.float32)
    edges = lambda x: np.abs(cv2.Sobel(x, cv2.CV_32F, 1, 0)) + np.abs(cv2.Sobel(x, cv2.CV_32F, 0, 1))
    e, f = edges(g), edges(cv2.GaussianBlur(g, (0, 0), 3.0))
    h, w = g.shape
    cells = [np.s_[a * h // n:(a + 1) * h // n, b * w // n:(b + 1) * w // n] for a in range(n) for b in range(n)]
    out = [1 - float(f[c].mean() / (e[c].mean() + 1e-6)) for c in cells if g[c].std() > 8]  # bỏ ô trơn, không có gì để đo
    return float(np.percentile(out, 70)) if len(out) >= 8 else None


def _bands(mask, h):
    bands, start = [], None
    for y, on in enumerate([*mask, False]):
        if on and start is None:
            start = y
        elif not on and start is not None:
            if bands and start - bands[-1][1] < h * 0.006:
                bands[-1][1] = y
            else:
                bands.append([start, y])
            start = None
    return [b for b in bands if b[1] - b[0] >= h * 0.012]


def snap_rows(frames, lines):
    """AI chỉ đúng vị trí ngang và thứ tự các dòng, còn vị trí dọc hay lệch.
    Tìm lại hàng chữ bằng những nét đứng yên và đậm qua các khung liền nhau."""
    h, w = frames[0].shape[:2]
    lines = sorted((l for l in lines if l["text"].strip() and l["right"] > l["left"]), key=lambda l: l["top"])
    if not lines:
        return []
    x0, x1 = (int(max(0, min(1000, v)) * w / 1000) for v in (min(l["left"] for l in lines), max(l["right"] for l in lines)))
    if x1 - x0 < 16:
        return []
    still = None
    for f in frames:
        e = np.abs(cv2.Sobel(cv2.cvtColor(f[:, x0:x1], cv2.COLOR_BGR2GRAY).astype(np.float32), cv2.CV_32F, 1, 0))
        still = e if still is None else np.minimum(still, e)
    k = max(3, h // 160) | 1
    score = np.convolve((still > 160).mean(axis=1), np.ones(k) / k, "same")
    for cut in (0.3, 0.2, 0.12):  # chưa đủ hàng thì hạ ngưỡng, vì hàng ngắn có ít nét
        bands = _bands(score > max(0.02, score.max() * cut), h)
        if len(bands) >= len(lines):
            break
    else:
        return []
    # Vị trí tuyệt đối AI báo hay lệch nhưng khoảng cách giữa các dòng thì gần đúng, nên chọn bộ hàng vừa đậm vừa khớp khoảng cách
    weight = lambda b: float(score[b[0]:b[1]].sum())
    top = max(map(weight, bands))
    gaps = lambda tops: np.diff(np.array(tops, float))
    want = gaps([l["top"] * h / 1000 for l in lines])
    best = max(itertools.combinations(sorted(sorted(bands, key=weight)[-8:]), len(lines)),
               key=lambda c: sum(map(weight, c)) / top - 5 * float(np.abs(gaps([b[0] for b in c]) - want).sum()) / h, default=None)
    if best is None:
        return []
    # Hàng ngắn bị tính loãng trên cả bề ngang, nên đo lại chiều cao trong đúng khoảng ngang của nó
    exact = []
    for i, (l, (a, b)) in enumerate(zip(lines, best)):
        lo = max(0, int(l["left"] * w / 1000) - x0)
        hi = max(lo + 8, int(l["right"] * w / 1000) - x0)
        near = np.convolve((still[:, lo:hi] > 160).mean(axis=1), np.ones(k) / k, "same")
        top_edge = best[i - 1][1] + 1 if i else 0
        end_edge = best[i + 1][0] if i + 1 < len(best) else h
        limit = max(0.03, near[a:b].max() * 0.3)
        reach = b - a
        first, last = a, b
        while first > max(top_edge, a - reach) and near[first - 1] > limit:
            first -= 1
        while last < min(end_edge, b + reach) and near[last] > limit:
            last += 1
        exact.append((first, last))
    best = exact
    return [{**l, **_snap_sides(frames, l, a, b), "top": a * 1000 / h, "bottom": b * 1000 / h} for l, (a, b) in zip(lines, best)]


def _snap_sides(frames, line, a, b):
    """Kéo mép trái, phải về đúng chỗ dòng chữ bắt đầu và kết thúc."""
    w, still = frames[0].shape[1], None
    for f in frames:
        e = np.abs(cv2.Sobel(cv2.cvtColor(f[a:b], cv2.COLOR_BGR2GRAY).astype(np.float32), cv2.CV_32F, 1, 0))
        still = e if still is None else np.minimum(still, e)
    cols = np.flatnonzero((still > 160).mean(axis=0) > 0.12)
    if not len(cols):
        return {}
    groups = np.split(cols, np.flatnonzero(np.diff(cols) > (b - a) * 1.1) + 1)
    x0, x1 = line["left"] * w / 1000, line["right"] * w / 1000
    near = [g for g in groups if g[-1] > x0 and g[0] < x1]
    g = max(near, key=len, default=None)
    if g is not None:  # bỏ nét mảnh đứng riêng ở hai đầu, thường là viền của nhãn màu
        parts = np.split(g, np.flatnonzero(np.diff(g) > (b - a) * 0.4) + 1)
        thin = lambda p: p[-1] - p[0] < (b - a) * 0.3
        while len(parts) > 2 and thin(parts[0]):
            parts.pop(0)
        while len(parts) > 2 and thin(parts[-1]):
            parts.pop()
        g = np.concatenate(parts)
    if g is None or not 0.5 < (g[-1] - g[0]) / max(1, x1 - x0) < 2:
        return {}
    return {"left": float(g[0]) * 1000 / w, "right": float(g[-1]) * 1000 / w}


def word_crops(frame, lines, wanted):
    """Cắt riêng từng tiếng trong dòng chữ. lines: chữ và khung bao theo thang 0-1000."""
    h, w = frame.shape[:2]
    out = []
    for l in lines:
        words = l["text"].split()
        x0, x1, y0, y1 = l["left"] * w / 1000, l["right"] * w / 1000, l["top"] * h / 1000, l["bottom"] * h / 1000
        if not words or x1 - x0 < 8 or y1 - y0 < 8:
            continue
        size = lambda t: cv2.getTextSize(t, cv2.FONT_HERSHEY_DUPLEX, 1, 2)[0][0]
        plain = [strip_marks(t) if t.islower() else strip_marks(t).upper() if t.isupper() else strip_marks(t).capitalize() for t in words]
        total, at = max(1, size(" ".join(plain))), 0
        for t, p in zip(words, plain):
            a, b = x0 + (x1 - x0) * at / total, x0 + (x1 - x0) * (at + size(p)) / total
            at += size(p + " ")
            if strip_marks(t) not in wanted:
                continue
            px, py = (y1 - y0) * 0.45, (y1 - y0) * 0.55  # chừa chỗ cho dấu ở trên và dưới
            c = frame[max(0, int(y0 - py)):min(h, int(y1 + py * 0.6)), max(0, int(a - px)):min(w, int(b + px))]
            if min(c.shape[:2]) >= 8:
                k = 320 / c.shape[0]
                out.append((strip_marks(t), cv2.resize(c, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)))
    return out


def read_clip(path, per_second=2.0, max_frames=40) -> Clip:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError("Không mở được file video. Hãy dùng file .mp4 (H.264).")
    fps = cap.get(cv2.CAP_PROP_FPS) or 0
    if not math.isfinite(fps) or fps <= 0 or fps > 240:
        fps = 25.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    rate = per_second
    if total > 0:
        rate = min(per_second, max_frames / max(total / fps, 0.1))
    step = max(1, round(fps / rate))

    frames, light, moves, times, sharp, tiles = [], [], [], [], [], []
    prev, i, w, h = None, 0, 0, 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        h, w = frame.shape[:2]
        gray = _small_gray(frame)
        light.append(float(gray.mean()))
        times.append(i / fps)
        if prev is not None:
            moves.append(float(cv2.absdiff(gray, prev).mean()))
        prev = gray
        if i % step == 0 and len(frames) < max_frames:
            frames.append((round(i / fps, 2), frame.copy()))
            sharp.append(float(cv2.Laplacian(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()))
            tiles.append(tile_sharpness(frame))
        i += 1
    cap.release()
    if i == 0:
        raise ValueError("File video không có khung hình nào đọc được.")

    clip = Clip(w, h, round(fps, 2), round(i / fps, 2), frames)
    clip.metrics = {**_flicker(light, times), "still_share": round(float(np.mean(np.array(moves) < 0.15)), 3) if moves else 1.0,
                    "sharpness": round(float(np.median(sharp)), 1) if sharp else 0.0}
    tiles = [t for t in tiles if t is not None]
    clip.metrics["tile_sharpness"] = round(float(np.median(tiles)), 3) if tiles else None
    return clip


def _flicker(light, times):
    """Đếm chỗ độ sáng nhảy lên rồi xuống ngay (hoặc ngược lại). Chuyển cảnh chỉ nhảy một chiều nên không bị tính."""
    d = np.diff(np.array(light))
    hits = [k for k in range(1, len(d)) if d[k] * d[k - 1] < 0 and min(abs(d[k]), abs(d[k - 1])) > 6]
    return {"flicker_hits": len(hits), "flicker_at": round(times[hits[0]], 2) if hits else None}


def to_image_block(frame, long_edge):
    h, w = frame.shape[:2]
    s = min(1.0, long_edge / max(h, w))
    if s < 1:
        frame = cv2.resize(frame, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 88])
    if not ok:
        raise ValueError("Không nén được khung hình.")
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(buf).decode()}}


def distinct_frames(clip: Clip, limit=10):
    """Chọn các khung khác nhau rõ, để soi chữ ở độ nét cao mà không gửi khung trùng."""
    picked, last = [], None
    for t, f in clip.frames:
        g = _small_gray(f)
        if last is None or float(cv2.absdiff(g, last).mean()) > 3:
            picked.append((t, f))
            last = g
    if clip.frames[-1][0] != picked[-1][0]:
        picked.append(clip.frames[-1])
    if len(picked) > limit:
        idx = np.linspace(0, len(picked) - 1, limit).round().astype(int)
        picked = [picked[k] for k in sorted(set(idx.tolist()))]
    return picked


def frame_at(path, second):
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(second * fps)))
    ok, frame = cap.read()
    cap.release()
    if not ok:
        return None
    return cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()
