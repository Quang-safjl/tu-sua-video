"""Chuẩn hoá chữ, dùng chung cho phần đo và phần luật."""
import re
import unicodedata

MARKS = {"huyền": "\u0300", "sắc": "\u0301", "mũ": "\u0302", "ngã": "\u0303", "trăng": "\u0306", "hỏi": "\u0309", "móc": "\u031b", "nặng": "\u0323"}


def norm(s):
    s = unicodedata.normalize("NFC", s).casefold()
    return re.sub(r"\s+", " ", re.sub(r"[“”\"'’‘.,!?:;…|•]", " ", s)).strip()


def strip_marks(s):
    s = unicodedata.normalize("NFD", norm(s).replace("đ", "d"))
    return "".join(c for c in s if not unicodedata.combining(c))


def same_word(seen, want):
    """Tiếng cắt rời có thể mất một phụ âm ở mép: "trướ" vẫn là "trước". Mất nguyên âm thì không tính, vì dấu nằm ở đó."""
    s = strip_marks(seen)
    if s == want:
        return True
    return len(s) >= 3 and len(s) == len(want) - 1 and ((want.startswith(s) and want[-1] not in "aeiouy") or (want.endswith(s) and want[0] not in "aeiouy"))


def marks_of(word):
    """Tập dấu của một tiếng: Đồng -> {mũ, huyền}."""
    have = set(unicodedata.normalize("NFD", norm(word)))
    return frozenset(name for name, c in MARKS.items() if c in have)
