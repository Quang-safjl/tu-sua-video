"""Dựng video từ các lớp rời: nền, chữ, giọng đọc, logo. Nhờ giữ lớp rời nên sửa được từng phần."""
import subprocess
import tempfile
import threading
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).parent
SIZES = {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (720, 720), "4:5": (720, 900)}
VOICE = HERE / "giong" / "vi_VN-vais1000-medium.onnx"
_voice, _lock = None, threading.Lock()


def _ffmpeg(*args):
    r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", *map(str, args)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError("ffmpeg: " + r.stderr.strip()[-400:])


def _font(size, weight):
    f = ImageFont.truetype(str(HERE / "font" / "Montserrat.ttf"), size)
    f.set_variation_by_axes([weight])
    return f


def _wrap(d, text, font, width):
    lines, cur = [], ""
    for w in text.split():
        if cur and d.textlength(f"{cur} {w}", font=font) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return lines + [cur]


def _fit(d, text, size, weight, width):
    """Hạ cỡ chữ tới khi vừa tối đa hai dòng."""
    while True:
        font = _font(size, weight)
        lines = _wrap(d, text, font, width)
        if (len(lines) <= 2 and max(d.textlength(x, font=font) for x in lines) <= width) or size <= 28:
            return font, lines
        size -= 4


def text_layer(texts, w, h, logo=None):
    ink, shade = Image.new("RGBA", (w, h)), Image.new("RGBA", (w, h))
    d, s = ImageDraw.Draw(ink), ImageDraw.Draw(shade)
    blocks = []
    for i, t in enumerate(x for x in texts if x.strip()):
        font, lines = _fit(d, t, 72 if i == 0 else 40, 800 if i == 0 else 700, w * 0.84)
        blocks.append((i, font, lines, int(font.size * 1.28)))
    y = h - int(h * 0.09) - sum(len(b[2]) * b[3] + 22 for b in blocks)
    for i, font, lines, step in blocks:
        if i:  # dòng phụ nằm trong nhãn vàng
            bw = max(d.textlength(x, font=font) for x in lines)
            box = ((w - bw) / 2 - 26, y - 6, (w + bw) / 2 + 26, y + step * len(lines) + 8)
            s.rounded_rectangle(box, 26, fill=(0, 0, 0, 190))
            d.rounded_rectangle(box, 26, fill=(244, 180, 60, 255))
        for x in lines:
            left = (w - d.textlength(x, font=font)) / 2
            if not i:
                s.text((left, y), x, font=font, fill=(0, 0, 0, 255))
            d.text((left, y), x, font=font, fill=(50, 25, 10, 255) if i else (255, 255, 255, 255))
            y += step
        y += 22
    out = Image.alpha_composite(shade.filter(ImageFilter.GaussianBlur(10)), ink)
    if logo:
        d = ImageDraw.Draw(out)
        d.ellipse((w - 200, 36, w - 50, 186), fill=(170, 30, 40, 255), outline="white", width=5)
        d.polygon([(w - 170, 118), (w - 140, 72), (w - 122, 98), (w - 108, 80), (w - 80, 118)], fill="white")
        f = _font(16, 800)
        d.text((w - 125 - d.textlength(logo, font=f) / 2, 126), logo, font=f, fill="white")
    return out


def speak(text, path):
    global _voice
    import wave
    from piper import PiperVoice
    with _lock:
        _voice = _voice or PiperVoice.load(str(VOICE))
        with wave.open(str(path), "wb") as f:
            _voice.synthesize_wav(text, f)


def _probe(path):
    import av
    with av.open(str(path)) as c:
        return float(c.duration / 1e6), bool(c.streams.audio)


def render(p, out):
    """p: nen, ti_le, chu, giong, tang_am (dB), logo, mo."""
    w, h = SIZES[p["ti_le"]]
    bg = HERE / "nen" / f"{p['nen']}.mp4"
    seconds, has_sound = _probe(bg)
    with tempfile.TemporaryDirectory() as tmp:
        layer = Path(tmp) / "chu.png"
        text_layer(p["chu"], w, h, p.get("logo")).save(layer)
        args = ["-i", bg, "-loop", "1", "-i", layer]
        blur = f",gblur=sigma={p['mo']}" if p.get("mo") else ""
        graph = f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}{blur},setsar=1[b];[1:v]format=rgba,fade=in:st=0.2:d=0.4:alpha=1[t];"
        sound = []
        if p["giong"].strip():
            wav = Path(tmp) / "giong.wav"
            speak(p["giong"], wav)
            need = _probe(wav)[0] + 0.5
            args += ["-i", wav]
            if need > seconds:  # lời dài hơn cảnh thì giữ khung cuối
                graph = graph.replace("setsar=1[b]", f"setsar=1,tpad=stop_mode=clone:stop_duration={need - seconds:.2f}[b]")
                seconds = need
            graph += "[2:a]aresample=48000,adelay=200:all=1,loudnorm=I=-16:TP=-2,aresample=48000,apad[g];"
            sound.append("[g]")
        src = 0
        if p.get("tieng_nen"):  # lấy tiếng nền của cảnh khác khi tiếng gốc không khớp hình
            other = HERE / "nen" / f"{p['tieng_nen']}.mp4"
            src, has_sound = sum(1 for a in args if a == "-i"), _probe(other)[1]
            args += ["-i", other]
        if has_sound:
            graph += f"[{src}:a]aresample=48000,volume={0.15 if sound else 1},apad[n];"
            sound.append("[n]")
        maps = ["-map", "[v]"]
        if sound:
            mix = f"{''.join(sound)}amix={len(sound)}:normalize=0," if len(sound) > 1 else sound[0]
            graph += f"{mix}volume={p.get('tang_am', 0)}dB,aformat=sample_fmts=s16:sample_rates=48000[a];"
            maps += ["-map", "[a]"]
        graph += "[b][t]overlay=shortest=0,format=yuv420p[v]"
        _ffmpeg(*args, "-filter_complex", graph, *maps, "-t", f"{seconds:.2f}", "-r", "30", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
                "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out)
