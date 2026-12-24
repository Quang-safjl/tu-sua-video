"""Làm trang chấm mù: bản trước và bản sau xếp ngẫu nhiên thành A và B. Đáp án nằm riêng."""
import json
import random
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tu_sua import sua

HERE = Path(__file__).parent
OUT, CHAM = HERE / "ket_qua_2", HERE / "cham"


def replay(r):
    """Áp luật nhận bản sửa mới nhất lên điểm đã chấm, không gọi AI lại."""
    t = {x["ban"]: x for x in r["qua_trinh"]}
    if any(k not in t for k in range(len(t))):
        return r
    try:
        new = sua.run(r["qua_trinh"][0]["project"], r["brief"], lambda p, k: None, lambda k: t[k]["cham"])
    except KeyError:  # luật mới cần thêm một lần chấm chưa có
        return r
    return {**r, **{k: new[k] for k in ("ket", "giu_ban", "vi_sao")}, "qua_trinh": new["qua_trinh"]}


def main():
    CHAM.mkdir(exist_ok=True)
    rng, cards, key, final = random.Random(77), [], [], []
    for f in sorted(OUT.glob("*/ket_qua.json")):
        r = replay(json.loads(f.read_text(encoding="utf-8")))
        canh = f.parent / "canh.json"
        after = f.parent / "ban_canh.mp4" if canh.exists() else f.parent / f"ban{r['giu_ban']}.mp4"
        final.append({k: r[k] for k in ("id", "loai", "loi", "ket", "giu_ban", "vi_sao")} | {"doi_canh": canh.exists()})
        pair = canh.exists() or r["giu_ban"] > 0
        if not pair and r["ket"] != "TU_TRA":
            continue  # chuyển người mà không có bản sửa thì không có gì để so
        items = [("truoc", f.parent / "ban0.mp4"), ("sau", after)] if pair else [("mot", f.parent / "ban0.mp4")]
        rng.shuffle(items)
        cards.append((r, items))
    rng.shuffle(cards)
    page = []
    for n, (r, items) in enumerate(cards, 1):
        names = {}
        for letter, (kind, path) in zip("AB", items):
            name = f"c{n:02d}{letter}.mp4"
            shutil.copyfile(path, CHAM / name)
            names[letter] = kind
        page.append({"n": f"c{n:02d}", "clips": list(names), "brief": r["brief"]})
        key.append({"n": f"c{n:02d}", "id": r["id"], **names})
    (HERE / "DAP_AN_dung_mo.json").write_text(json.dumps({"the": key, "ket_cuc": final}, ensure_ascii=False, indent=1), encoding="utf-8")
    html = (HERE / "khung_cham.html").read_text(encoding="utf-8").replace("__B__", json.dumps(page, ensure_ascii=False).replace("</", "<\\/"))
    (HERE / "cham_tay.html").write_text(html, encoding="utf-8")
    print(len(page), "thẻ,", sum(len(p["clips"]) for p in page), "clip")


if __name__ == "__main__":
    main()
