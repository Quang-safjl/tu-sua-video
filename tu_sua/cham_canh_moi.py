"""Làm trang chấm mù cho bộ 12 cảnh mới (thêm "va" thì làm cho bộ sau khi vá). Chấm hết 12 video, kể cả video máy đã chuyển cho người."""
import json
import random
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).parent
SO, TEN = ("6", "sau_khi_va") if "va" in sys.argv[1:] else ("5", "canh_moi")
OUT, CHAM = HERE / f"ket_qua_{SO}", HERE / f"cham_{SO}"


def main():
    CHAM.mkdir(exist_ok=True)
    rng, cards, page, key = random.Random(2512), [], [], []
    for f in sorted(OUT.glob("*/ket_qua.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        items = [("truoc", 0), ("sau", r["giu_ban"])] if r["giu_ban"] else [("mot", 0)]
        rng.shuffle(items)
        cards.append((r, items))
    rng.shuffle(cards)
    for n, (r, items) in enumerate(cards, 1):
        names = {}
        for letter, (kind, k) in zip("AB", items):
            shutil.copyfile(OUT / r["id"] / f"ban{k}.mp4", CHAM / f"c{n:02d}{letter}.mp4")
            names[letter] = kind
        page.append({"n": f"c{n:02d}", "clips": list(names), "brief": r["brief"], "tin": r["tin_goc"]})
        key.append({"n": f"c{n:02d}", "id": r["id"], **names})
    (HERE / f"DAP_AN_{TEN}_dung_mo.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")
    html = (HERE / "khung_cham.html").read_text(encoding="utf-8")
    for a, b in [("nhan_tu_sua_v1", f"nhan_{TEN}_v1"), ("nhan_tu_sua.json", f"nhan_{TEN}.json"), ('src:"cham/"', f'src:"cham_{SO}/"'),
                 ('$("b").replaceChildren(', '$("b").replaceChildren(E("p",{},E("strong",{textContent:"Khách nhắn: "}),x.tin),'),
                 ("__B__", json.dumps(page, ensure_ascii=False).replace("</", "<\\/"))]:
        assert a in html, a
        html = html.replace(a, b)
    (HERE / f"cham_{TEN}.html").write_text(html, encoding="utf-8")
    print(len(page), "video,", sum(len(p["clips"]) for p in page), "clip cần chấm")


if __name__ == "__main__":
    main()
