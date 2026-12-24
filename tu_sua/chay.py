"""python -m tu_sua.chay thu   : thử bộ chấm trên 20 video đã có người chấm
python -m tu_sua.chay chay  : chạy dây chuyền tự sửa trên bộ đề
Chạy lại thì bỏ qua video đã xong."""
import json
import random
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app import config, llm as llm_mod, pipeline, store
from app.schema import Brief

from . import de_bai, dung, sua

OUT = Path(__file__).parent / "ket_qua_2"  # lần 1 nằm ở ket_qua, giữ lại để so
KEEP = ("id", "status", "errors", "findings", "rights", "usage", "model", "prompt_version", "video", "sound", "heard")


def inspect(path, brief, title):
    """Chấm một video bằng đúng bộ chấm của app. Bộ chấm hỏng giữa chừng thì chấm lại một lần."""
    for _ in range(2):
        run = store.create(Brief(**{**brief, "title": title}), "fix")
        shutil.copy(path, store.run_dir(run["id"]) / "video.mp4")
        pipeline.tier1(run["id"])
        res = store.load(run["id"])
        if res["status"] not in ("ERROR", "INCOMPLETE"):
            break
    return {k: res.get(k) for k in KEEP}


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def calibrate():
    base = config.ROOT / "bo_thu"
    out = base / f"ket_qua_{config.MODEL}.json"
    done = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}

    def one(x):
        if x["id"] in done:
            return
        done[x["id"]] = inspect(base / "video" / f"{x['id']}.mp4", x["brief"], x["id"])
        save(out, dict(sorted(done.items())))
        print(" ", x["id"], done[x["id"]]["status"], flush=True)
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(one, json.loads((base / "bo_thu.json").read_text(encoding="utf-8"))))


def tasks():
    jobs = [{"loai": "cài lỗi", "loi": l, "brief": b, "project": p} for l, b, p in de_bai.CAI_LOI]
    jobs += [{"loai": "đúng sẵn", "loi": "", "brief": b, "project": p} for _, b, p in de_bai.DUNG]
    jobs += [{"loai": "Haiku viết", "loi": "", "brief": b, "tin": t} for t, b in de_bai.TIN_NHAN]
    order = list(range(len(jobs)))
    random.Random(2412).shuffle(order)  # xáo trộn để tên file không lộ loại
    # Bộ mới chỉ thêm sau khi sửa code, để biết bản sửa có dùng được cho video chưa từng thấy không
    new = [{"loai": "bộ mới", "loi": l, "brief": b, "project": p} for l, b, p in de_bai.BO_MOI]
    return [{"id": f"m{n:02d}", **jobs[i]} for n, i in enumerate(order, 1)] + [{"id": f"n{n:02d}", **j} for n, j in enumerate(new, 1)]


def one(job):
    d = OUT / job["id"]
    if (d / "ket_qua.json").exists():
        return
    d.mkdir(parents=True, exist_ok=True)
    extra = 0
    if "tin" in job:
        maker = llm_mod.make("fix")
        job["project"] = de_bai.write(maker, job["tin"])
        job["project"]["nen"] = job.get("canh", job["project"]["nen"])
        extra = maker.usage.dump().get("usd") or 0
    res = sua.run(job["project"], job["brief"], lambda p, k: dung.render(p, d / f"ban{k}.mp4"),
                  lambda k: inspect(d / f"ban{k}.mp4", job["brief"], f"{job['id']} bản {k}"))
    res["usd"] = round(extra + sum((t["cham"]["usage"] or {}).get("usd") or 0 for t in res["qua_trinh"]), 5)
    save(d / "ket_qua.json", {**job, **res})
    print(f"  {job['id']}: {len(res['qua_trinh']) - 1} lần sửa, {res['ket']}  {'; '.join(res['vi_sao'])}", flush=True)


# Cảnh do Vita Dream tạo lại, tải về đặt trong thư mục nen. Bước gọi Vita làm tay qua Claude, chưa nối thẳng.
CANH_VITA = {"BLUR_HEAVY": {"lop": "lop_vita"}, "third_party_logo": {"meo": "meo_vita"}}


def swap_scene():
    """Video nào còn lỗi nằm trong cảnh thì thay nền bằng cảnh Vita tạo lại, giữ nguyên chữ và tiếng, rồi chấm lại."""
    for f in sorted(OUT.glob("m*/ket_qua.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        last = r["qua_trinh"][r["giu_ban"]]
        codes = sua.must(last["cham"]) | {x["kind"] for x in last["cham"]["rights"] if x["status"] == "block"}
        old = last["project"]
        new_bg = next((m[old["nen"]] for c, m in CANH_VITA.items() if c in codes and old["nen"] in m), None)
        if not new_bg or (f.parent / "canh.json").exists():
            continue
        if not (dung.HERE / "nen" / f"{new_bg}.mp4").exists():
            print(f"  {r['id']}: chưa có cảnh {new_bg}.mp4 trong tu_sua/nen nên bỏ qua")
            continue
        project = {**old, "nen": new_bg, "logo": None, "mo": 0}  # logo và độ mờ thuộc về cảnh cũ
        dung.render(project, f.parent / "ban_canh.mp4")
        res = inspect(f.parent / "ban_canh.mp4", r["brief"], f"{r['id']} cảnh Vita")
        save(f.parent / "canh.json", {"id": r["id"], "loi_canh": sorted(codes), "project": project, "cham": res})
        print(f"  {r['id']}: đổi cảnh, bộ chấm nói {res['status']}", flush=True)


def extra_round():
    """Sửa hai chỗ người chấm chê ở lần 2: một video thừa chữ, một cảnh Vita có tiếng mèo kêu không khớp miệng."""
    global OUT
    old, OUT = OUT, Path(__file__).parent / "ket_qua_3"
    r = json.loads((old / "m08" / "ket_qua.json").read_text(encoding="utf-8"))
    one({"id": "m08", "loai": r["loai"], "loi": r["loi"], "brief": r["brief"], "tin_goc": r["tin"], "project": r["qua_trinh"][0]["project"]})
    c, d = json.loads((old / "m20" / "canh.json").read_text(encoding="utf-8")), OUT / "m20"
    if not (d / "canh.json").exists():
        d.mkdir(parents=True, exist_ok=True)
        brief = json.loads((old / "m20" / "ket_qua.json").read_text(encoding="utf-8"))["brief"]
        project = {**c["project"], "tieng_nen": "meo"}
        dung.render(project, d / "ban_canh.mp4")
        res = inspect(d / "ban_canh.mp4", brief, "m20 cảnh Vita, đổi tiếng nền")
        save(d / "canh.json", {**c, "project": project, "cham": res})
        print("  m20: đổi tiếng nền, bộ chấm nói", res["status"], flush=True)


def real_errors():
    """12 video không cài lỗi, để Haiku tự viết. Xem dây chuyền có sửa được lỗi do chính nó tạo ra không."""
    global OUT
    OUT = Path(__file__).parent / "ket_qua_4"
    return [{"id": f"t{n:02d}", "loai": "lỗi thật", "loi": "", "brief": b, "tin": t} for n, (t, b) in enumerate(de_bai.LOI_THAT, 1)]


def new_scenes():
    """Vẫn 12 video đó, giữ nguyên chữ Haiku viết lần đầu, nhưng mỗi video dùng một cảnh mới do Vita tạo."""
    global OUT
    old, OUT = OUT.parent / "ket_qua_4", OUT.parent / "ket_qua_5"
    jobs = []
    for n, scene in enumerate(de_bai.CANH_MOI, 1):
        i = f"t{n:02d}"
        if not (dung.HERE / "nen" / f"{i}.mp4").exists():
            sys.exit(f"Thiếu cảnh {i}.mp4 trong tu_sua/nen")
        r = json.loads((old / i / "ket_qua.json").read_text(encoding="utf-8"))
        jobs.append({"id": i, "loai": "cảnh mới", "loi": "", "brief": {**r["brief"], "text": scene}, "tin_goc": r["tin"], "project": {**r["qua_trinh"][0]["project"], "nen": i}})
    return jobs


def after_patch():
    """Sau khi vá luật chữ: chạy lại hai video từng để lọt, cộng sáu tin nhắn và sáu cảnh chưa từng thấy."""
    global OUT
    old, OUT = OUT.parent / "ket_qua_5", OUT.parent / "ket_qua_6"
    jobs = []
    for i in ("t05", "t08"):
        r = json.loads((old / i / "ket_qua.json").read_text(encoding="utf-8"))
        jobs.append({"id": i, "loai": "từng để lọt", "loi": "", "brief": r["brief"], "tin_goc": r["tin_goc"], "project": r["qua_trinh"][0]["project"]})
    for n, (t, b) in enumerate(de_bai.SAU_KHI_VA, 1):
        i = f"p{n:02d}"
        if not (dung.HERE / "nen" / f"{i}.mp4").exists():
            sys.exit(f"Thiếu cảnh {i}.mp4 trong tu_sua/nen")
        jobs.append({"id": i, "loai": "sau khi vá", "loi": "", "brief": b, "tin": t, "tin_goc": t, "canh": i})
    return jobs


def main(mode):
    sys.stdout.reconfigure(encoding="utf-8")
    if config.MOCK:
        sys.exit("Đang chạy giả lập (thiếu key hoặc MOCK=1) nên dừng, kết quả sẽ không có nghĩa.")
    print("Bộ chấm:", config.MODEL)
    if mode == "thu":
        return calibrate()
    if not dung.VOICE.exists():
        sys.exit("Chưa có giọng đọc. Chạy bằng tu_sua.ps1 để nó tự tải.")

    if mode == "them":
        return extra_round()

    def safe(job):
        try:
            one(job)
        except Exception as e:  # một video hỏng không được làm dừng cả bộ
            print(f"  {job['id']}: HỎNG {type(e).__name__}: {e}", flush=True)
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(safe, {"that": real_errors, "canh": new_scenes, "va": after_patch}.get(mode, tasks)()))
    if mode not in ("that", "canh", "va"):
        swap_scene()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "chay")
    print("Tổng chi phí từ trước tới giờ (ước tính):", round(store.total_spend(), 2), "USD")
