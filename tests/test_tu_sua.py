import copy

import pytest

from app import rules
from app.schema import CODES
from tu_sua import de_bai, dung, sua


def res(*codes, status=None, conf="high"):
    f = [{"code": c, "level": CODES[c].level, "confidence": conf, "label": CODES[c].label} for c in codes]
    return {"status": status or ("NEEDS_FIX" if any(x["level"] == "must" for x in f) else "READY"), "findings": f, "errors": []}


def oracle(p, b):
    """Bộ chấm giả nhìn thẳng vào bản dựng, dùng để thử vòng lặp."""
    if p["logo"]:
        return res(status="BLOCKED")
    out = []
    if p["ti_le"] != b["ratio"]:
        out.append("SPEC_RATIO")
    if p["chu"] != b["required_texts"]:
        out.append("TEXT_MISSING" if len(p["chu"]) < 2 else "TEXT_DIACRITIC")
    if p["tang_am"] > 20:
        out.append("AUDIO_CLIP_HEAVY")
    if p["giong"] != " ".join(b["voice_lines"]):
        out.append("VOICE_WRONG")
    if p["mo"]:
        out.append("BLUR_HEAVY")
    return res(*out)


def go(project, brief, check):
    made = {}
    out = sua.run(project, brief, lambda p, k: made.__setitem__(k, copy.deepcopy(p)), lambda k: check(made[k], k))
    return out, made


@pytest.mark.parametrize("loi,b,p", de_bai.CAI_LOI)
def test_seeded(loi, b, p):
    start = copy.deepcopy(p)
    out, made = go(p, b, lambda x, k: oracle(x, b))
    assert p == start  # không sửa đè bản gốc
    if loi in ("logo hãng khác", "hình mờ"):
        assert out["ket"] == "CHUYEN_NGUOI" and len(made) == 1
    else:
        assert out["ket"] == "TU_TRA" and out["giu_ban"] == 1 and made[1] == de_bai.good(p["nen"], b)


@pytest.mark.parametrize("_,b,p", de_bai.DUNG)
def test_good_untouched(_, b, p):
    out, made = go(p, b, lambda x, k: oracle(x, b))
    assert out["ket"] == "TU_TRA" and len(made) == 1


def test_false_alarm_does_not_loop():
    p = de_bai.good("xe", de_bai.XE)
    out, made = go(p, de_bai.XE, lambda x, k: res("TEXT_DIACRITIC"))
    assert len(made) == 1 and out["ket"] == "CHUYEN_NGUOI" and "nhầm" in out["vi_sao"][0]


def test_worse_fix_is_rejected():
    _, b, p = de_bai.CAI_LOI[0]
    out, _ = go(p, b, lambda x, k: res("TEXT_DIACRITIC") if k == 0 else res("TEXT_DIACRITIC", "VOICE_WRONG"))
    assert out["giu_ban"] == 0 and out["qua_trinh"][1]["nhan"] is False and out["ket"] == "CHUYEN_NGUOI"


def test_text_fix_kept_when_scene_still_needs_a_person():
    _, b, p = de_bai.CAI_LOI[0]
    out, _ = go(p, b, lambda x, k: res("TEXT_DIACRITIC", "IDENTITY") if k == 0 else res("IDENTITY"))
    assert out["giu_ban"] == 1 and out["ket"] == "CHUYEN_NGUOI" and "người xem" in out["vi_sao"][0]


def test_unverified_fix_goes_to_a_person_with_the_new_version():
    _, b, p = de_bai.CAI_LOI[0]
    out, _ = go(p, b, lambda x, k: res("TEXT_DIACRITIC") if k == 0 else res(status="INCOMPLETE"))
    assert out["giu_ban"] == 1 and out["ket"] == "CHUYEN_NGUOI" and "chưa kiểm lại" in out["vi_sao"][0]


def test_unverified_fix_with_the_error_still_there_is_rejected():
    _, b, p = de_bai.CAI_LOI[6]
    out, _ = go(p, b, lambda x, k: res("AUDIO_CLIP_HEAVY", status="INCOMPLETE" if k else None))
    assert out["giu_ban"] == 0


@pytest.mark.parametrize("seen,want,ok", [("trướ", "truoc", True), ("trước", "truoc", True), ("gi", "gio", False), ("hồn", "hong", True), ("hồ", "hong", False), ("ong", "dong", True), ("sông", "song", True), ("sáng", "song", False)])
def test_same_word(seen, want, ok):
    from app.text import same_word
    assert same_word(seen, want) is ok


def test_seeded_words_really_differ():
    for loi, b, p in de_bai.CAI_LOI:
        if "sai dấu" in loi:
            assert p["chu"][0] != b["brand"] and rules.strip_marks(p["chu"][0]) == rules.strip_marks(b["brand"])


def test_text_fits_every_frame():
    for _, b, p in de_bai.CAI_LOI + de_bai.DUNG + de_bai.BO_MOI + [("", b, de_bai.good("xe", b)) for _, b in de_bai.TIN_NHAN]:
        w, h = dung.SIZES[b["ratio"]]
        box = dung.text_layer(b["required_texts"], w, h).getbbox()
        assert box[0] > 0 and box[2] < w and box[3] < h and box[1] > h * 0.4


def test_swap_scene(tmp_path, monkeypatch):
    import json
    from tu_sua import chay
    made = []
    monkeypatch.setattr(chay, "OUT", tmp_path)
    monkeypatch.setattr(chay.dung, "HERE", tmp_path)
    monkeypatch.setattr(chay.dung, "render", lambda p, o: made.append(p))
    monkeypatch.setattr(chay, "inspect", lambda *a: {**res(), "rights": []})
    (tmp_path / "nen").mkdir()
    (tmp_path / "nen" / "lop_vita.mp4").touch()
    (tmp_path / "nen" / "meo_vita.mp4").touch()
    for k, (i, r) in {"m01": (13, res("BLUR_HEAVY", conf="medium")), "m02": (12, res(status="BLOCKED")), "m03": (0, res())}.items():
        r["rights"] = [{"kind": "third_party_logo", "status": "block"}] if r["status"] == "BLOCKED" else []
        chay.save(tmp_path / k / "ket_qua.json", {"id": k, "brief": de_bai.CAI_LOI[i][1], "giu_ban": 0, "qua_trinh": [{"project": de_bai.CAI_LOI[i][2], "cham": r}]})
    chay.swap_scene()
    chay.swap_scene()  # chạy lại không làm hai lần
    assert [p["nen"] for p in made] == ["lop_vita", "meo_vita"] and all(p["logo"] is None and p["mo"] == 0 for p in made)
    assert json.loads((tmp_path / "m01" / "canh.json").read_text(encoding="utf-8"))["cham"]["status"] == "READY"


def test_misheard_after_a_correct_fix_keeps_the_fixed_version():
    """Đọc lại đúng rồi nhưng máy nghe nhầm tên riêng: người phải nhận bản đã sửa, không phải bản hỏng."""
    _, b, p = de_bai.BO_MOI[3]
    out, made = go(p, b, lambda x, k: res("AUDIO_CLIP_HEAVY", "VOICE_MISSING") if k == 0 else res("VOICE_WRONG", status="HUMAN_REVIEW", conf="medium"))
    assert out["giu_ban"] == 1 and out["ket"] == "CHUYEN_NGUOI" and "nhầm" in out["vi_sao"][0] and len(made) == 2


def test_extra_line_is_removed():
    b = de_bai.TIN_NHAN[1][1]
    p = {**de_bai.good("xe", b), "chu": [*b["required_texts"], "Trước 100k, tháng này giảm rồi"]}
    out, made = go(p, b, lambda x, k: res())
    assert out["ket"] == "TU_TRA" and out["giu_ban"] == 1 and made[1]["chu"] == b["required_texts"]
    assert out["qua_trinh"][0]["cham"]["findings"][0]["code"] == "TEXT_EXTRA"


def test_any_line_that_differs_from_brief_is_caught():
    b = de_bai.LOI_THAT[7][1]
    p = {**de_bai.good("cho", b), "chu": ["Quán Ốc Dì Bảy", "Bán từ 4 giờ chiều tới khuya"]}
    out, made = go(p, b, lambda x, k: res())
    assert out["ket"] == "TU_TRA" and out["giu_ban"] == 1 and made[1]["chu"] == b["required_texts"]
    same = {**p, "chu": [t.upper() for t in b["required_texts"]]}  # chỉ khác viết hoa thì không tính
    assert sua.extra_text(same, b, res())["findings"] == []
