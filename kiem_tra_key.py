"""Kiểm tra key, địa chỉ, model và khả năng nhìn ảnh. Không in key ra màn hình."""
import cv2
import numpy as np

from app import config, llm
from app.video import to_image_block

print("Key:", f"có, dài {len(config.API_KEY)} ký tự" if config.API_KEY else "CHƯA CÓ")
print("Địa chỉ:", config.BASE_URL or "CHƯA CÓ")
print("Model:", config.MODEL)
if config.MOCK:
    raise SystemExit("Đang ở chế độ giả lập: điền BLUE_API_KEY và để MOCK=0 trong file .env")

img = np.full((200, 400, 3), 255, np.uint8)
cv2.putText(img, "4827", (60, 130), cv2.FONT_HERSHEY_SIMPLEX, 3, (0, 0, 0), 8)
schema = {"type": "object", "properties": {"number": {"type": "string"}}, "required": ["number"], "additionalProperties": False}
ai = llm.Haiku()
try:
    seen = ai.ask("kiểm tra", "Đọc con số trong ảnh.", [to_image_block(img, 400)], schema)["number"]
except llm.JudgeError as e:
    raise SystemExit(f"CHƯA ĐƯỢC. {e}")
style, _, strict = next(iter(ai.known.values()))
print(f"Kiểu API: {style}, {'có' if strict else 'không'} ép khuôn JSON")
print("ĐƯỢC RỒI: gọi được và nhìn được ảnh." if seen.strip() == "4827" else f"Gọi được nhưng đọc ảnh sai ({seen!r}, đúng là 4827). Cổng này có thể không gửi ảnh cho model.")
