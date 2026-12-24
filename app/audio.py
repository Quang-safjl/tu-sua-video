"""Phần nghe: đo âm thanh bằng code, và đổi giọng nói thành chữ bằng Whisper chạy ngay trên máy."""
import threading

import av
import numpy as np

from . import config

RATE = 16000
_lock, _model = threading.Lock(), None


class HearError(RuntimeError):
    pass


def load_sound(path):
    """Trả về mảng âm thanh mono 16 kHz, hoặc None khi video không có đường tiếng."""
    try:
        with av.open(str(path)) as box:
            if not box.streams.audio:
                return None
            conv, parts = av.AudioResampler(format="flt", layout="mono", rate=RATE), []
            for frame in box.decode(audio=0):
                parts += [f.to_ndarray().reshape(-1) for f in conv.resample(frame)]
            parts += [f.to_ndarray().reshape(-1) for f in conv.resample(None)]
    except av.FFmpegError as e:
        raise HearError(f"không đọc được đường tiếng ({type(e).__name__})") from e
    return np.concatenate(parts) if parts else None


def measure(sound):
    """Độ to, vỡ tiếng, và đoạn im lặng dài nhất. Đo theo từng khúc 0,1 giây."""
    if sound is None or not len(sound):
        return {"has_sound": False}
    step = RATE // 10
    pad = np.pad(sound, (0, -len(sound) % step)).reshape(-1, step)
    db = 20 * np.log10(np.sqrt((pad ** 2).mean(axis=1)) + 1e-9)
    loud = db > -50
    best, start, run = 0, 0, 0
    for i, on in enumerate(loud):
        run = 0 if on else run + 1
        if run > best:
            best, start = run, i - run + 1
    return {"has_sound": bool(loud.any()), "loudness_db": round(float(np.percentile(db[loud], 70)), 1) if loud.any() else None,
            "clipped_share": round(float((np.abs(sound) >= 0.999).mean()), 5), "silence": round(best / 10, 1), "silence_at": round(start / 10, 1)}


def has_music(sound):
    """Có nhạc nền không, tính trên máy, không tốn token. Dựa vào hai dấu hiệu:
    lúc không ai nói mà vẫn còn tiếng, hoặc trong lúc nói không hề có khoảng lặng giữa các âm."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    step = RATE // 50
    if len(sound) < step * 25:
        return False
    pad = np.pad(sound, (0, -len(sound) % step)).reshape(-1, step)
    db = 20 * np.log10(np.sqrt((pad ** 2).mean(axis=1)) + 1e-9)
    talk = np.zeros(len(db), bool)
    for s in get_speech_timestamps(sound.astype(np.float32), VadOptions(speech_pad_ms=200)):
        talk[s["start"] // step:s["end"] // step + 1] = True
    rest, said = db[~talk], db[talk]
    if len(rest) >= 25 and np.median(rest) > -45:
        return True
    return len(said) >= 25 and float((said < np.percentile(db, 95) - 30).mean()) < 0.04


def _whisper():
    global _model
    with _lock:
        if _model is None:
            try:
                from faster_whisper import WhisperModel
                _model = WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8")
            except Exception as e:
                raise HearError(f"chưa tải được model Whisper ({type(e).__name__}). Lần đầu cần có mạng.") from e
        return _model


def _join(words):
    """Whisper tách "29.000" thành "29" và ".000". Mảnh không có dấu cách ở đầu thì thuộc về từ trước."""
    out = []
    for w in words:
        if out and not w.word.startswith(" "):
            out[-1][1] += w.word
        else:
            out.append([round(w.start, 1), w.word.strip()])
    return out


def transcribe(sound):
    """Chép lời. Không đưa trước lời đúng cho Whisper, để nó khỏi nghe theo ý mình."""
    model = _whisper()
    try:
        with _lock:
            parts, _ = model.transcribe(sound.astype(np.float32), language=config.WHISPER_LANG, vad_filter=True, word_timestamps=True,
                                        condition_on_previous_text=False, beam_size=5)
            parts = list(parts)
    except Exception as e:
        raise HearError(f"Whisper chép lời bị lỗi ({type(e).__name__})") from e
    # Bỏ đoạn máy không chắc: Whisper hay bịa ra câu khi chỉ có nhạc
    keep = [p for p in parts if p.no_speech_prob < 0.6 and p.avg_logprob > -1.0 and p.compression_ratio < 2.4]
    return [{"second": round(p.start, 1), "text": p.text.strip(), "words": _join(p.words or [])} for p in keep]
