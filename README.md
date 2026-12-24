# Dây chuyền video tự sửa lỗi

Trang bài nộp: https://quang-safjl.github.io/tu-sua-video/

Dây chuyền dựng video thương hiệu, tự chấm, tự sửa rồi chấm lại. Mỗi video được giữ thành các lớp rời: cảnh nền, chữ, giọng đọc, âm lượng. Hỏng lớp nào thì code dựng lại đúng lớp đó theo brief. AI chỉ dùng để chấm, không dùng để sửa.

Bộ chấm trong `app/` lấy từ bài hôm trước: https://github.com/Quang-safjl/video-gate

## Kết quả

Lỗi thật, không cài sẵn. Haiku tự viết chữ, Vita tự tạo cảnh:

| Chấm mù | Đợt 1, 12 video | Sau khi vá luật, 6 video mới |
|---|---|---|
| AI tự làm hỏng | 7/12 | 4/6 |
| Máy sửa xong, đăng được | 3/7 | 3/4 |
| Máy không sửa, giữ lại cho người | 2/7 | 1/4 |
| Máy để lọt | 2/7 | 0/4 |
| Video tốt bị giữ lại oan | 2/5 | 1/2 |

Lỗi cài sẵn:

| Chấm mù | Trước khi sửa | Sau khi sửa |
|---|---|---|
| Máy tự sửa, bộ đầu | 0/13 đăng được | 13/13 |
| Máy tự sửa, bộ mới | 0/4 | 4/4 |
| Đổi cảnh bằng Vita (gọi tay) | 0/2 | 1/2 |

## Chạy thử

Cần Windows, Python và API key Claude. Tạo file `.env` có `BLUE_API_KEY=...` rồi chạy:

```powershell
powershell -ExecutionPolicy Bypass -File tu_sua.ps1
```

## Các file chính

- `tu_sua/dung.py`: dựng video từ các lớp
- `tu_sua/sua.py`: vòng chấm, sửa, chấm lại
- `tu_sua/de_bai.py`: 30 brief và lỗi cài sẵn
- `tu_sua/DAP_AN_dung_mo.json`: đáp án của lần chấm mù
- `tu_sua/nhan_tay_lan_dau.json`: nhãn chấm mù, giữ nguyên
- `tu_sua/nhan_sau_khi_biet_loi.json`: hai video chấm lại sau khi sửa
- `tu_sua/ket_qua_5/`, `nhan_canh_moi.json`: đợt lỗi thật đầu tiên (chữ lấy từ `ket_qua_4/`, là lượt chạy trên cảnh cũ, không chấm tay)
- `tu_sua/ket_qua_6/`, `nhan_sau_khi_va.json`: đợt sau khi vá luật chữ
- `tests/`: chạy bằng `python -m pytest`

## Giới hạn

Phần lỗi thật mới có 18 video, chỉ có một người chấm. Cảnh gốc của Vita khá nặng nên không để trong repo, bản nhẹ của từng video nằm ở `docs/video`. Lỗi trong cảnh quay và bản quyền phải chuyển cho người.
