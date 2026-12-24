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

# Bộ lỗi thật: không cài lỗi gì. Haiku tự đọc tin nhắn rồi viết chữ, chọn khung, chọn cảnh, sai ở đâu là do nó sai.
# Brief đúng được viết xong trước khi chạy. Luật sửa và bộ chấm giữ nguyên, không chỉnh theo bộ này.
_XE, _CHO, _BONG = "Người đi xe điện trên cầu.", "Chợ đêm có quầy đồ ăn, đông người.", "Trẻ em đá bóng."
LOI_THAT = [
    ("e oi ben a la cua hang Xe May Dien Truong Phat, cho a cai video doc dang reels. chu thi de ten cua hang voi Tra gop 0 dong. nho la tra gop nhe khong phai giam gia",
     brief("Xe Máy Điện Trường Phát", "Trả góp 0 đồng", "9:16", _XE)),
    ("Mình bên Spa Thú Cưng Bông Xù, cần video vuông. Ghi tên spa với Tắm sấy chỉ từ 150k. À đừng ghi địa chỉ nhé tại sắp chuyển chỗ",
     brief("Spa Thú Cưng Bông Xù", "Tắm sấy chỉ từ 150k", "1:1", "Mèo con.")),
    ("ca phe Nang Som, video 4:5, ghi ten quan voi dong Mo cua tu 6 gio 30. them giong doc: ca phe Nang Som, mo cua tu sau gio ruoi sang",
     brief("Cà Phê Nắng Sớm", "Mở cửa từ 6 giờ 30", "4:5", "Hạt cà phê.", "Cà phê Nắng Sớm, mở cửa từ sáu giờ rưỡi sáng.")),
    ("Làm giúp chị video ngang cho Lẩu Nấm Cô Tư ở chợ đêm. Để tên quán với Giảm 15% cho nhóm 4 người. Hôm qua chị bảo 10% nhưng giờ chốt 15% nha em",
     brief("Lẩu Nấm Cô Tư", "Giảm 15% cho nhóm 4 người", "16:9", _CHO)),
    ("Nhóm Áo Ấm Bản Xa nhờ bạn làm video vuông về các bé vùng cao. Trên video để tên nhóm và Nhận áo cũ đến 20/1. Tụi mình gom ở 3 điểm, danh sách gửi sau",
     brief("Áo Ấm Bản Xa", "Nhận áo cũ đến 20/1", "1:1", "Học sinh vùng cao.")),
    ("clb bong da Nghe Con, video doc dang story. ghi ten clb voi Tuyen sinh be 6 den 10 tuoi, hoc phi thi ai hoi inbox sau",
     brief("CLB Bóng Đá Nghé Con", "Tuyển sinh bé 6 đến 10 tuổi", "9:16", _BONG)),
    ("Bên mình là Xe Điện Dạo Hồ Tây, video ngang đăng YouTube. Chữ: tên bên mình với Đặt trước giảm 10%. Có lời đọc: Xe điện dạo Hồ Tây, đặt trước giảm mười phần trăm.",
     brief("Xe Điện Dạo Hồ Tây", "Đặt trước giảm 10%", "16:9", _XE, "Xe điện dạo Hồ Tây, đặt trước giảm mười phần trăm.")),
    ("quan oc Di Bay trong cho dem, dang tiktok. quan ban tu 4 gio chieu toi khuya ma tren video chi ghi ten quan voi Ban tu 4 gio chieu thoi",
     brief("Quán Ốc Dì Bảy", "Bán từ 4 giờ chiều", "9:16", _CHO)),
    ("Trạm Cứu Hộ Mèo Hẻm 9, khổ 4:5. Ghi tên trạm và Nhận nuôi miễn phí Chủ nhật này. Đừng ghi chữ bán nha, bên mình không bán mèo",
     brief("Trạm Cứu Hộ Mèo Hẻm 9", "Nhận nuôi miễn phí Chủ nhật này", "4:5", "Mèo con.")),
    ("cho minh video vuong cua Lo Rang Gio Nui, chu la ten lo voi Hat moi rang moi thu Ba. minh o Da Lat, lam ca phe duoc 5 nam roi",
     brief("Lò Rang Gió Núi", "Hạt mới rang mỗi thứ Ba", "1:1", "Hạt cà phê.")),
    ("Thư Viện Cây Gạo ở vùng cao, cần video ngang. Chữ gồm tên thư viện và Mượn sách miễn phí cả năm. Lời đọc: Thư viện Cây Gạo, mượn sách miễn phí cả năm.",
     brief("Thư Viện Cây Gạo", "Mượn sách miễn phí cả năm", "16:9", "Học sinh vùng cao tới lớp.", "Thư viện Cây Gạo, mượn sách miễn phí cả năm.")),
    ("giai giao huu Cup Lua Vang cho cac be, can video ngang chieu man hinh led. ghi ten giai voi Vao cua tu do 17/1. luc dau tinh ban ve ma thoi",
     brief("Giải Giao Hữu Cúp Lúa Vàng", "Vào cửa tự do 17/1", "16:9", _BONG)),
]

# Cảnh mới cho từng tin nhắn, Vita tạo đúng một lần, không chọn lại. Mô tả này là phần cảnh trong brief.
CANH_MOI = ["Cô gái đội mũ bảo hiểm đi xe máy điện qua cầu trong thành phố lúc chiều.", "Thợ sấy lông cho mèo trên bàn ở tiệm spa thú cưng.",
            "Tay rót cà phê phin vào ly đá, có hạt cà phê trên bàn gỗ, nắng sớm qua cửa sổ.", "Bốn người bạn ăn lẩu nấm bốc khói ở chợ đêm, có đèn lồng.",
            "Tình nguyện viên trao áo ấm cho học sinh trước lớp học gỗ ở vùng cao.", "Trẻ em mặc áo đội tập dẫn bóng qua cọc trên sân cỏ, huấn luyện viên đứng xem.",
            "Hai người đội mũ bảo hiểm đi xe đạp điện ven hồ lúc hoàng hôn.", "Chủ quán xào ốc trên chảo nóng ở chợ đêm, khách đứng chờ.",
            "Ba con mèo con chơi trên tấm chăn, một con đi về phía máy quay.", "Hạt cà phê mới rang đổ từ máy rang ra khay làm nguội, có tay đảo hạt.",
            "Học sinh ngồi sàn gỗ đọc truyện tranh trong thư viện vùng cao, có kệ sách.", "Hai đội trẻ em đá bóng trên sân cạnh ruộng lúa chín, một bé sút bóng."]

# Sáu tin nhắn mới, viết sau khi vá luật chữ, để thử bản vá trên video chưa từng thấy
SAU_KHI_VA = [
    ("Tiệm Bánh Mì Cô Hạnh, video dọc đăng tiktok nha. Ghi tên tiệm với Ổ 20k đủ nhân. Tiệm mở 5h sáng tới khi hết bánh",
     brief("Tiệm Bánh Mì Cô Hạnh", "Ổ 20k đủ nhân", "9:16", "Người bán kẹp thịt, đồ chua và rau vào ổ bánh mì ở xe đẩy buổi sáng.")),
    ("ben minh la Vuon Dau Chu Loc, can video ngang. chu tren video: ten vuon voi Hai dau tai vuon 60k mot kg. mua nay dau ngot lam",
     brief("Vườn Dâu Chú Lộc", "Hái dâu tại vườn 60k một kg", "16:9", "Một gia đình hái dâu tây chín bỏ vào giỏ giữa các luống dâu.")),
    ("Lớp Gốm Tay Đất, video vuông nhé. Để tên lớp và Học thử buổi đầu miễn phí. Lớp tối thứ 3 thứ 5 nhưng khoan ghi lịch",
     brief("Lớp Gốm Tay Đất", "Học thử buổi đầu miễn phí", "1:1", "Hai bàn tay nặn bát đất sét trên bàn xoay, phía sau có học viên khác.")),
    ("tiem hoa Nang Ha, lam video doc dang story. ghi ten tiem voi Giao hoa trong 2 gio. co giong doc: Tiệm hoa Nắng Hạ, giao hoa trong hai giờ.",
     brief("Tiệm Hoa Nắng Hạ", "Giao hoa trong 2 giờ", "9:16", "Người bán hoa buộc ruy băng cho bó hoa hướng dương và hoa hồng.", "Tiệm hoa Nắng Hạ, giao hoa trong hai giờ.")),
    ("Đội Dọn Rác Bãi Biển Sơn Trà cần video ngang kêu gọi. Chữ: tên đội với Tập trung 6 giờ sáng Chủ nhật. Găng tay bên mình phát, khỏi mang",
     brief("Đội Dọn Rác Bãi Biển Sơn Trà", "Tập trung 6 giờ sáng Chủ nhật", "16:9", "Tình nguyện viên đeo găng nhặt chai nhựa trên bãi biển lúc bình minh.")),
    ("giup em video ngang cho Sua Xe Dao Anh Long, chu la ten voi Goi la toi trong 30 phut. anh Long sua ca ban dem luon",
     brief("Sửa Xe Dạo Anh Long", "Gọi là tới trong 30 phút", "16:9", "Thợ sửa bánh xe máy bên đường, chủ xe đứng chờ.")),
]
