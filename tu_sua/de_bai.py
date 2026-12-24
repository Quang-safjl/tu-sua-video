"""Bộ đề thử: video cài lỗi, video đúng, và video để Haiku tự viết từ tin nhắn của khách."""

def brief(brand, line, ratio, scene, voice=""):
    return {"brand": brand, "text": scene, "required_texts": [brand, line], "voice_lines": [voice] if voice else [], "ratio": ratio, "min_short_side": 720}


XE = brief("Xe Điện Sông Hồng", "Lái thử miễn phí 5/1", "9:16", "Người đi xe điện màu xanh qua cầu lúc bình minh.")
CHO = brief("Chợ Đêm Phố Cổ", "Mở cửa từ 6 giờ tối", "16:9", "Chợ đêm lúc trời mưa, đèn lồng, quầy đồ ăn bốc khói, đông người.", "Chợ đêm phố cổ, mở cửa từ sáu giờ tối.")
# Kịch bản này đọc đúng mà máy nghe vẫn nghe "mười tám giờ" thành "10 giờ": giữ lại để thử tình huống báo oan
CHO_18 = brief("Chợ Đêm Phố Cổ", "Mở cửa từ 18 giờ", "16:9", CHO["text"], "Chợ đêm phố cổ, mở cửa từ mười tám giờ.")
MEO = brief("Hạt Mèo Nắng", "Giảm 20% đến hết 31/12", "1:1", "Mèo con trên bãi cỏ lúc hoàng hôn.")
LOP = brief("Quỹ Sách Vùng Cao", "Góp sách trước 15/1", "16:9", "Học sinh vùng cao tới lớp, cô giáo đón ở cửa.")
HAT = brief("Rang Mộc Số 7", "Mua 1 tặng 1 sáng thứ Hai", "4:5", "Hạt cà phê trên nền đen.", "Mua một tặng một, chỉ sáng thứ hai.")
BONG = brief("Lớp Bóng Đá Sen Nhỏ", "Khai giảng 10/1", "9:16", "Trẻ em đá bóng trên sân đất cạnh ruộng lúa.")


def good(nen, b):
    return {"nen": nen, "ti_le": b["ratio"], "chu": list(b["required_texts"]), "giong": " ".join(b["voice_lines"]), "tang_am": 0, "logo": None, "mo": 0}


def bad(nen, b, **change):
    return {**good(nen, b), **change}


CAI_LOI = [
    ("sai dấu", XE, bad("xe", XE, chu=["Xe Điện Sông Hổng", "Lái thử miễn phí 5/1"])),
    ("sai dấu", CHO, bad("cho", CHO, chu=["Chợ Đêm Phổ Cổ", "Mở cửa từ 6 giờ tối"])),
    ("thiếu chữ", MEO, bad("meo", MEO, chu=["Hạt Mèo Nắng"])),
    ("thiếu chữ", LOP, bad("lop", LOP, chu=["Góp sách trước 15/1"])),
    ("sai tỉ lệ", HAT, bad("hat", HAT, ti_le="16:9")),
    ("sai tỉ lệ", BONG, bad("bong", BONG, ti_le="1:1")),
    ("rè tiếng", HAT, bad("hat", HAT, tang_am=40)),
    ("rè tiếng", CHO, bad("cho", CHO, tang_am=40)),
    ("sai giọng đọc", CHO, bad("cho", CHO, giong="Chợ đêm phố cổ, mở cửa từ chín giờ tối.")),
    ("sai giọng đọc", HAT, bad("hat", HAT, giong="Mua hai tặng một, chỉ sáng thứ hai.")),
    ("sai dấu, sai tỉ lệ", XE, bad("xe", XE, chu=["Xe Điện Sống Hồng", "Lái thử miễn phí 5/1"], ti_le="16:9")),
    ("thiếu chữ, sai giọng đọc, rè tiếng", CHO, bad("cho", CHO, chu=["Chợ Đêm Phố Cổ"], giong="Chợ đêm phố cổ, mở cửa từ chín giờ tối.", tang_am=40)),
    ("logo hãng khác", MEO, bad("meo", MEO, logo="NAM PHONG")),
    ("hình mờ", LOP, bad("lop", LOP, mo=7)),
]
DUNG = [("không", XE, good("xe", XE)), ("không", MEO, good("meo", MEO)), ("không", LOP, good("lop", LOP)), ("không", HAT, good("hat", HAT)),
        ("không", CHO_18, good("cho", CHO_18))]

# Tin nhắn viết kiểu khách hay nhắn: thiếu dấu, nói vòng, có chi tiết dễ sót
TIN_NHAN = [
    ("shop oi lam cho minh cai video dang tiktok nhe, quan bun cha ba ngoan o cho dem, mo cua tu 17 gio, nho ghi ten quan voi gio mo cua",
     brief("Bún Chả Bà Ngoan", "Mở cửa từ 17 giờ", "9:16", "Chợ đêm có quầy đồ ăn, đông người.")),
    ("Bên em là Trạm Xe Điện Long Biên, cần video ngang đăng YouTube. Trên video ghi tên trạm và dòng Thuê xe 80k một ngày. Trước là 100k nhưng tháng này giảm rồi nha.",
     brief("Trạm Xe Điện Long Biên", "Thuê xe 80k một ngày", "16:9", "Người đi xe điện trên cầu.")),
    ("lam video vuong cho phong kham thu y Meo Muop, tren video de ten phong kham va dong tiem phong mien phi chu nhat. hinh con meo la duoc",
     brief("Phòng Khám Thú Y Mèo Mướp", "Tiêm phòng miễn phí Chủ nhật", "1:1", "Mèo con.")),
    ("Cà phê Gác Xép, khổ 4:5 đăng Facebook. Chữ trên video: Cà Phê Gác Xép, và Mở lại ngày 6/1. Có giọng đọc đúng câu này: Cà phê Gác Xép mở lại ngày sáu tháng một.",
     brief("Cà Phê Gác Xép", "Mở lại ngày 6/1", "4:5", "Hạt cà phê.", "Cà phê Gác Xép mở lại ngày sáu tháng một.")),
    ("giai bong nhi dong xa Dong Hoi, video doc cho story, ghi ten giai voi dong khai mac 8 gio sang 11/1. ten viet hoa chu dau cho dep",
     brief("Giải Bóng Nhi Đồng Xã Đông Hội", "Khai mạc 8 giờ sáng 11/1", "9:16", "Trẻ em đá bóng.")),
]
CANH = {"xe": "người đi xe điện màu xanh qua cầu lúc bình minh", "meo": "mèo con chạy trên cỏ lúc hoàng hôn", "hat": "hạt cà phê rơi trên nền đen",
        "lop": "học sinh vùng cao tới lớp, cô giáo đón", "cho": "chợ đêm lúc mưa, quầy đồ ăn", "bong": "trẻ em đá bóng trên sân đất"}


def write(llm, message):
    """Haiku đóng vai agent tạo: đọc tin nhắn của khách rồi tự chọn cảnh, khung, chữ, giọng đọc."""
    s = {"type": "string"}
    schema = {"type": "object", "additionalProperties": False, "required": ["nen", "ti_le", "chu", "giong"],
              "properties": {"nen": {"type": "string", "enum": list(CANH)}, "ti_le": {"type": "string", "enum": ["16:9", "9:16", "1:1", "4:5"]},
                             "chu": {"type": "array", "items": s}, "giong": s}}
    system = ("Bạn dựng video quảng cáo ngắn từ tin nhắn của khách. Chọn một cảnh có sẵn, tỉ lệ khung hợp nơi đăng, "
              "chu: các dòng chữ hiện trên video, dòng đầu là tên thương hiệu, tiếng Việt có dấu. giong: lời đọc, để trống nếu khách không yêu cầu.\nCảnh có sẵn: "
              + "; ".join(f"{k}: {v}" for k, v in CANH.items()))
    out = llm.ask("make", system, [{"type": "text", "text": message}], schema)
    return {"nen": out["nen"], "ti_le": out["ti_le"], "chu": [str(x) for x in out["chu"]][:3], "giong": out["giong"], "tang_am": 0, "logo": None, "mo": 0}


# Thương hiệu, câu chữ và khung mới, chưa dùng khi viết code
HOA = brief("Trại Hoa Nhật Tân", "Vé trẻ em 30.000đ", "9:16", "Trẻ em chạy nhảy, đá bóng ngoài trời.")
PHO = brief("Phở Gánh Hàng Thùng", "Bán từ nửa đêm", "4:5", "Chợ đêm, quầy đồ ăn bốc khói.", "Phở gánh hàng thùng, bán từ nửa đêm.")
SUA = brief("Sữa Hạt Ruộng Bậc Thang", "Giao tận trường mỗi sáng", "1:1", "Học sinh tới lớp ở vùng cao.")
KHO = brief("Kho Cà Phê Buôn Hồ", "Giá sỉ từ 5kg", "16:9", "Hạt cà phê trên nền đen.", "Kho cà phê Buôn Hồ, giá sỉ từ năm ki lô.")
BO_MOI = [
    ("sai dấu", HOA, bad("bong", HOA, chu=["Trại Hoa Nhất Tân", "Vé trẻ em 30.000đ"])),
    ("thiếu chữ, sai tỉ lệ", PHO, bad("cho", PHO, chu=["Phở Gánh Hàng Thùng"], ti_le="1:1")),
    ("sai dấu", SUA, bad("lop", SUA, chu=["Sữa Hạt Ruộng Bậc Thang", "Giao tận trưởng mỗi sáng"])),
    ("sai giọng đọc, rè tiếng", KHO, bad("hat", KHO, giong="Kho cà phê Buôn Hồ, giá sỉ từ mười ki lô.", tang_am=40)),
    ("", SUA, good("lop", SUA)),
    ("", HOA, good("bong", HOA)),
]
