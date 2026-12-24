"""Tạo lại 3 video mẫu. Cần Pillow, một font có dấu tiếng Việt; có ffmpeg thì đổi sang H.264 để trình duyệt phát được.
"""
import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONTS = ["C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]
FONT = next(f for f in FONTS if Path(f).exists())
OUT = Path(__file__).resolve().parent.parent / "samples"


def make(name, title, size=(720, 1280), extra=None):
    w, h = size
    out = cv2.VideoWriter(str(OUT / name), cv2.VideoWriter_fourcc(*"mp4v"), 24, size)
    big, small = ImageFont.truetype(FONT, w // 12), ImageFont.truetype(FONT, w // 20)
    for i in range(24 * 6):
        im = Image.new("RGB", size, (243, 226, 201))
        d = ImageDraw.Draw(im)
        cx, cy = w // 2 + int(24 * np.sin(i / 20)), int(h * .58)
        d.rounded_rectangle((cx - w // 5, cy - w // 5, cx + w // 5, cy + w // 5), 30, fill=(122, 74, 40))
        d.ellipse((cx + w // 6, cy - w // 10, cx + w // 3, cy + w // 10), outline=(122, 74, 40), width=18)
        for k in range(3):
            y = cy - w // 4 - (i * 3 + k * 40) % 120
            d.ellipse((cx - 70 + k * 60, y, cx - 40 + k * 60, y + 40), fill=(255, 250, 240))
        d.text((w // 2, int(h * .16)), title, font=big, fill=(80, 40, 20), anchor="mm")
        d.text((w // 2, int(h * .24)), "Khai trương 1/1", font=small, fill=(80, 40, 20), anchor="mm")
        if extra:
            d.text((cx, cy), extra, font=small, fill="white", anchor="mm")
        out.write(cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR))
    out.release()


OUT.mkdir(exist_ok=True)
make("dung_dau.mp4", "Cà Phê Đông Anh")
make("sai_dau.mp4", "Câ Phê Đông Anh")
make("sai_ti_le.mp4", "Cà Phê Đông Anh", (960, 540))
if shutil.which("ffmpeg"):
    for p in OUT.glob("*.mp4"):
        tmp = p.with_name("_" + p.name)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", p, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", tmp], check=True)
        tmp.replace(p)
