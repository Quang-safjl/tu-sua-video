"""Khuôn dữ liệu và danh mục lỗi. Mức nặng do bảng này quyết, không phải do AI."""
from typing import Literal

from pydantic import BaseModel, Field

Confidence = Literal["high", "medium", "low"]


class Code(BaseModel):
    label: str
    level: Literal["must", "should"]
    component: str
    fix: str


# must = bắt buộc sửa mới được đăng; should = nên sửa
CODES: dict[str, Code] = {
    "SPEC_RATIO": Code(label="Sai tỉ lệ khung hình", level="must", component="Tham số render", fix="Xuất lại đúng tỉ lệ trong brief."),
    "SPEC_DURATION": Code(label="Sai thời lượng", level="must", component="Tham số render", fix="Cắt hoặc tạo lại cho đúng thời lượng trong brief."),
    "SPEC_RESOLUTION": Code(label="Độ phân giải thấp", level="must", component="Tham số render", fix="Xuất lại ở độ phân giải cao hơn."),
    "TEXT_DIACRITIC": Code(label="Sai dấu tiếng Việt", level="must", component="Vòng tự kiểm tra chữ", fix="Chèn lại dòng chữ bằng lớp chữ riêng, đừng để model video tự vẽ chữ."),
    "TEXT_WRONG": Code(label="Sai chữ", level="must", component="Vòng tự kiểm tra chữ", fix="Chèn lại đúng chữ trong brief."),
    "TEXT_MISSING": Code(label="Thiếu chữ bắt buộc", level="must", component="Bước đọc brief", fix="Thêm dòng chữ còn thiếu."),
    "TEXT_UNREADABLE": Code(label="Chữ khó đọc", level="should", component="Bố cục", fix="Tăng cỡ chữ, tăng tương phản hoặc để chữ đứng lâu hơn."),
    "FORBIDDEN": Code(label="Có thứ brief cấm", level="must", component="Bước đọc brief", fix="Bỏ chi tiết bị cấm rồi tạo lại cảnh."),
    "PRODUCT_WRONG": Code(label="Sản phẩm sai mẫu", level="must", component="Ảnh tham chiếu sản phẩm", fix="Tạo lại cảnh với ảnh sản phẩm thật làm tham chiếu."),
    "LOGO_WRONG": Code(label="Logo của mình bị sai hoặc méo", level="must", component="Tài sản thương hiệu", fix="Chèn file logo gốc ở bước dựng, đừng để model tự vẽ logo."),
    "BRIEF_MISS": Code(label="Thiếu ý trong brief", level="must", component="Bước đọc brief", fix="Bổ sung cảnh hoặc chi tiết còn thiếu."),
    "BRAND_STYLE": Code(label="Lệch phong cách thương hiệu", level="should", component="Playbook thương hiệu", fix="Ghi rõ màu, tông và phong cách vào Playbook rồi tạo lại."),
    "ANATOMY": Code(label="Tay, mặt hoặc cơ thể dị dạng", level="must", component="Model tạo video", fix="Tạo lại cảnh này, hoặc đổi góc máy để né chỗ bị lỗi."),
    "IDENTITY": Code(label="Nhân vật hoặc sản phẩm bị đổi hình", level="must", component="Model tạo video", fix="Tạo lại với ảnh tham chiếu, rút ngắn cảnh."),
    "OBJECT_POP": Code(label="Vật tự hiện, biến mất hoặc dính nhau", level="should", component="Model tạo video", fix="Cắt bỏ đoạn lỗi hoặc tạo lại cảnh."),
    "PHYSICS": Code(label="Chuyển động vô lý", level="should", component="Model tạo video", fix="Tạo lại cảnh với mô tả chuyển động đơn giản hơn."),
    "ARTIFACT": Code(label="Hình bị vỡ, nhoè", level="should", component="Model tạo video", fix="Tạo lại cảnh ở chất lượng cao hơn."),
    "FLICKER": Code(label="Nhấp nháy", level="should", component="Model tạo video", fix="Tạo lại cảnh hoặc dùng bộ lọc khử nhấp nháy."),
    "STATIC": Code(label="Gần như đứng hình", level="should", component="Model tạo video", fix="Thêm chuyển động cho cảnh, hoặc xác nhận đây là chủ ý."),
    "BLUR": Code(label="Hình mờ", level="should", component="Tham số render", fix="Xuất lại nét hơn."),
    "BLUR_HEAVY": Code(label="Hình quá mờ", level="must", component="Tham số render", fix="Tạo lại hoặc xuất lại cảnh nét hơn."),
    "VOICE_WRONG": Code(label="Lời đọc khác kịch bản", level="must", component="Tạo giọng đọc", fix="Nghe lại đoạn này. Nếu đọc sai thật thì tạo lại riêng câu đó."),
    "VOICE_TONE": Code(label="Có thể đọc sai dấu", level="should", component="Tạo giọng đọc", fix="Nghe lại từ này. Máy hay nghe nhầm dấu nên chưa chắc là lỗi."),
    "VOICE_MISSING": Code(label="Thiếu lời đọc", level="must", component="Tạo giọng đọc", fix="Nghe lại video. Nếu thiếu thật thì thêm câu còn thiếu."),
    "AUDIO_NONE": Code(label="Video không có tiếng", level="should", component="Ghép âm thanh", fix="Thêm nhạc hoặc giọng đọc, hoặc xác nhận đây là chủ ý."),
    "AUDIO_QUIET": Code(label="Tiếng quá nhỏ", level="should", component="Ghép âm thanh", fix="Tăng âm lượng tổng."),
    "AUDIO_CLIP": Code(label="Vỡ tiếng", level="should", component="Ghép âm thanh", fix="Giảm âm lượng rồi xuất lại."),
    "AUDIO_CLIP_HEAVY": Code(label="Vỡ tiếng nặng", level="must", component="Ghép âm thanh", fix="Giảm âm lượng nguồn rồi xuất lại."),
    "AUDIO_GAP": Code(label="Im lặng dài", level="should", component="Ghép âm thanh", fix="Kiểm tra đoạn này có bị mất tiếng không."),
}
VISUAL_CODES = ["ANATOMY", "IDENTITY", "OBJECT_POP", "PHYSICS", "ARTIFACT"]
BRAND_CODES = ["PRODUCT_WRONG", "LOGO_WRONG", "BRIEF_MISS", "BRAND_STYLE", "FORBIDDEN"]
IP_KINDS = {
    "character": "Nhân vật giống nhân vật có chủ",
    "third_party_logo": "Logo, nhãn hiệu của bên khác",
    "artwork": "Chi tiết giống tác phẩm có chủ",
    "person": "Có mặt người",
}


class Brief(BaseModel):
    title: str = "Video chưa đặt tên"
    brand: str = ""
    text: str = ""
    required_texts: list[str] = Field(default_factory=list)
    voice_lines: list[str] = Field(default_factory=list)
    forbidden: list[str] = Field(default_factory=list)
    ratio: str = "9:16"
    min_seconds: float = 0
    max_seconds: float = 0
    min_short_side: int = 720
    playbook: str = ""


class Finding(BaseModel):
    id: str
    code: str
    label: str
    level: Literal["must", "should"]
    second: float | None = None
    detail: str
    confidence: Confidence = "high"
    source: Literal["code", "ai"] = "code"
    component: str = ""
    fix: str = ""


class RightsIssue(BaseModel):
    id: str
    kind: str
    label: str
    status: Literal["block", "note"]
    second: float | None = None
    detail: str
    action: str
    link: str = ""
