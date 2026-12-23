# Kết quả đo

Đo ngày 22/12/2026 trên máy Linux 2 lõi, không card đồ hoạ. PC có card NVIDIA sẽ nhanh hơn; con số cụ thể phải đo lại.

## Tìm cảnh theo hình

Bộ UCF101-subset: 405 clip thật, 10 loại hành động, mỗi loại một câu tả. Số là tỷ lệ cảnh đúng loại trong 5 và 10 cảnh đầu, trung bình 10 loại (`scripts/do_tim.py`).

| Mô hình | Câu tiếng Việt | Câu tiếng Anh |
|---|---|---|
| **SigLIP 2 base, phần chữ fp16 (repo dùng)** | **98% / 95%** | 90% / 90% |
| SigLIP 2 base, phần chữ int8 | 74% / 75% | 90% / 90% |
| SigLIP 2 base, phần hình int8 | 80% / 78% | 76% / 76% |
| OpenCLIP ViT-B/32 laion2b (để so sánh) | 10% / 11% | 84% / 87% |

Phải đo trên kho **chỉ có** bộ này: thêm video ghép không nhãn vào cùng kho thì chúng bị tính là sai dù hình đúng (đã gặp: 98% tụt còn 70%).

Bộ có 10 loại nên chọn bừa cũng được khoảng 10%.

Điểm yếu: câu "a basketball player dunking" ra 0% đúng, toàn ném rổ thường. Bản đầu của tài liệu này đoán là do mỗi cảnh chỉ được nhìn một khung. **Đoán đó sai**: đo với 3 và 5 khung mỗi cảnh, câu này vẫn chỉ đúng 0–10%, trung bình cả bộ không đổi, mà phần tính vector tốn gấp 3–5 lần.

Cách có tác dụng là nói rõ cảnh dễ nhầm (`de_nham`) rồi trừ nửa điểm của nó. Câu phủ định dùng ở đây là chính câu tả của một loại khác trong bộ, không viết riêng cho kết quả đẹp:

| | Việt, 5 / 10 cảnh đầu | Anh, 5 / 10 cảnh đầu | Riêng "úp rổ" tiếng Anh |
|---|---|---|---|
| Không dùng | 98% / 95% | 90% / 90% | 0% / 0% |
| Trừ 0,5 (đang dùng) | 100% / 100% | 94% / 96% | 40% / 60% |
| Trừ 1,0 | 90% / 88% | 90% / 90% | 100% / 100% |

Hệ số được chọn trên chính bộ này nên con số có thể hơi lạc quan. Đây là bộ dễ (mỗi clip một việc), kho thật sẽ khó hơn.

## Tách cảnh

6 video nối từ 120 clip, 114 chỗ cắt biết trước (`scripts/do_tach_canh.py`): thấy 113, sót 1, báo thừa 1. Chỉ có cắt thẳng; chuyển cảnh mờ dần chưa thử. Bộ lọc `scene` của ffmpeg cũng cho kết quả tương đương (116 chỗ), nên phần này không phải là chỗ cải tiến.

## Đọc một video 1080p dài 6 phút

| Cách | Giây |
|---|---|
| Chỉ giải mã, không làm gì | 70 |
| `cutonce`: giải mã + tách cảnh + đo + ảnh đại diện | 72 |
| `cutonce`: tính vector 120 cảnh | 43 |
| Quy trình nhiều lượt để so sánh (tách cảnh 74, tiếng 1,5, 96 khung 29, đo chuyển động 77), chưa gồm vector và chép lời | 181 |

Nạp 405 clip ngắn (0,6 giờ) lần đầu: 203 giây. Chạy lại khi không có gì mới: 0,2 giây.

Video dài 40 phút: 73 giây, bộ nhớ cao nhất 83 MB (trước khi chuyển khung sang đĩa tạm: 435 MB). Giờ không tăng theo độ dài video.

## Kho lớn (giả lập)

2.000 video, 90.000 cảnh, 60.000 câu (`scripts/do_kho_lon.py`): tệp kho 1,2 GB; nạp vector 0,4 giây; mỗi nhịp tìm 66 ms; tìm theo lời 37 ms. Đây là vector ngẫu nhiên: chỉ đo tốc độ.

## Chép lời tiếng Việt

3 video ghép 24 câu của bộ FLEURS, mô hình `small` trên CPU: 258 giây tiếng mất 64 giây (gồm tải mô hình). 6/6 câu tìm ra đúng chỗ, dù máy nghe sai nhiều chữ ("vụ nổ gắt lớn"). Nên dùng `turbo` khi có card.

## Một việc trọn vẹn

6 nhịp, 36 ứng viên, 2 tấm ảnh ghép. Dựng 13 giây 1080×1920 lần đầu 8,9 giây; đổi một cảnh 2,0 giây; không đổi gì 0,5 giây. AI (ở đây là Claude trong phiên chat) từ chối cả 6 ứng viên của nhịp "úp rổ" vì không có cú úp rổ nào: quy trình báo thiếu cảnh thay vì lấy bừa.

Token cho một video 6 nhịp, **ước tính** theo cỡ ảnh và độ dài chữ, chưa đo bằng tài khoản thật: khoảng 6.000–8.000 khi mọi cảnh đều mới, khoảng 2.000 khi các cảnh đã có thẻ, chưa kể phần mở đầu cố định của mỗi lần gọi CLI.


# Bản 0.2: đọc hai tầng, dựng xem thử, HTML

Đo ngày 22/12/2026, cùng máy.

## Cắt theo nội dung

5 video ghép từ 50 clip thật, chuyển cảnh mờ dần 1 giây (`scripts/do_chuyen_mo.py`):

| | Bản 0.1, chia đều 6 giây | Bản 0.2, theo nội dung |
|---|---|---|
| Đoạn trộn hai nội dung | 25/26 | 3/45 |
| Nội dung có ảnh đại diện sạch | 25/50 | 45/50 |

Cắt thẳng gần như không đổi: thấy 113/114, báo thừa 2 (trước là 1). Kho 405 clip còn 481 cảnh thay vì 574. Tìm tiếng Việt 94% / 95% trong 5 / 10 cảnh đầu (trước 98% / 95%), tiếng Anh 90% / 91%. Đọc video 1080p 6 phút: 77 giây (trước 72).

## Báo kho không có cảnh

40 câu tả cảnh có trong kho và 14 câu tả cảnh không có. Điểm thô cao nhất dưới 0,10 thì báo thiếu: bắt được 13/14 câu không có, không báo nhầm câu nào trong 40 câu có. Ngưỡng chọn trên chính bộ này, kho khác có thể lệch.

**Đã thử và bỏ:** để máy tự chọn khi điểm cao hoặc cách xa cảnh thứ hai. Điểm chuẩn hoá cao nhất lại rơi vào những câu kho **không có**, nên tự chọn sẽ sai đúng lúc cần cẩn thận.

## Dựng

Video 15 giây, 7 đoạn, có chữ đè và một thẻ HTML:

| | Lần đầu | Đổi một cảnh |
|---|---|---|
| Xem thử nửa cỡ (gồm dựng thẻ HTML) | 5,7 giây | 0,8 giây |
| Bản chính (dùng lại thẻ HTML đã dựng) | 8,5 giây | 1,9 giây |

Nguồn thử nhỏ (320×240). Với nguồn 1080p, 20 giây video: bản chính 17,8 giây, xem thử 9,3 giây.

## Cái giá

Ảnh cho AI to và nhiều hơn: 21 ứng viên thành 6 tấm. Ước tính theo cỡ ảnh, một video 7 nhịp toàn cảnh mới tốn khoảng 15.000–20.000 token, gấp hai đến ba lần bản 0.1. Cảnh đã có thẻ thì không phải xem lại.


# Bản 0.3: khung khoá trước, và vì sao không viết lại bằng Rust

Đo ngày 22/12/2026, cùng máy (2 lõi Intel Xeon 2,3 GHz, không card).

## Thời gian nằm ở đâu

Video đã dựng, 1080p, 6 phút, bản 0.2: giải mã bằng FFmpeg (C và hợp ngữ) khoảng 74 giây, tính vector bằng onnxruntime (C++) khoảng 49 giây, phần Python (tách cảnh, đo nét, nén ảnh) **2,4 giây**. Viết lại phần Python bằng Rust nhanh đến đâu cũng chỉ bớt được khoảng 2%. Nên thứ cần giảm là số khung phải giải mã.

## Đọc khung khoá trước

10 cảnh quay liền thật (xe chạy, cầm tay, máy đứng yên), phóng lên 1080p, nén lại với khung khoá mỗi giây, tổng 393 giây. "Nạp cả video" gồm cả nạp mô hình và tính vector.

| | Giải mã đủ | Khung khoá trước |
|---|---|---|
| Đọc hình | 44,6 giây | 14,7 giây |
| Số đoạn | 66 | 77 |
| Chỗ cắt thẳng tìm thấy / báo thừa | 113/114, thừa 2 | 113/114, thừa 2 |
| Chỗ cắt lọt vào trong một cảnh | 1 | 2 |
| Nội dung có ảnh sạch khi chuyển mờ | 45/50 | 43/50 |
| Tìm tiếng Việt, 5 / 10 cảnh đầu | 90% / 93% | 92% / 93% |
| Tìm tiếng Anh, 5 / 10 cảnh đầu | 90% / 90% | 90% / 90% |

Chênh lệch 1–2 điểm nằm trong mức ngẫu nhiên. Cái giá: máy đang lia thì chia nhiều đoạn hơn, và cảnh chèn ngắn dưới 1 giây nằm lọt giữa hai khung khoá giống nhau sẽ bị bỏ qua (dùng `--ky`). Video khung khoá cách nhau quá 1,1 giây hoặc cắt cảnh dày thì tự giải mã đủ, không nhanh hơn ở phần này.

## Ghim phiên bản

- onnxruntime trên máy đo: 1.24–1.27 khoảng 190–210 ms mỗi ảnh, 1.28 là 278, 1.29–1.32 khoảng 350–420. Ghim `<1.28`. CPU khác có thể khác.
- onnxruntime dưới 1.28 lỗi khi mở phần chữ fp16; đã tắt đúng phép gộp gây lỗi.
- tokenizers 1.0 đổi cách gọi, làm hỏng bản cài không kèm `[loi]`. Ghim `<1`.

## Nạp cả video, đầu đến cuối

| | Bản 0.2, onnxruntime 1.32 | Bản 0.3 |
|---|---|---|
| Cảnh quay liền 393 giây | 67 giây | 33–34 giây |


# Bản 0.4: xưởng, giọng đọc, phụ đề

Đo ngày 23/12/2026, cùng máy (2 lõi, không card). Thử bằng Chrome thật: tìm, thêm, cắt mép, đổi chỗ, cắt đôi, hoàn tác, đọc lời, thêm nhạc, phát, xuất.

| | |
|---|---|
| Mở xưởng | 0,2 giây, 63 MB RAM (chưa nạp mô hình tìm cảnh) |
| Tìm cảnh | 0,3 giây; lần đầu 3,7 giây vì phải nạp mô hình |
| Video 20 cảnh, 40 giây: xem thử lần đầu | 7,3 giây |
| Sửa một cảnh, tới khi có bản xem thử mới | 1,6 giây |
| Đổi chỗ hai cảnh | 1,2 giây |
| Xuất bản chính 1080×1920, 40 giây | 39 giây |
| Đọc 6,4 giây lời | 7,9 giây |
| Phụ đề lệch so với mốc từng từ của Whisper | trung vị 0,04 giây, lớn nhất 0,29 (mới đo 8 cụm) |


# Bản 0.5: nhiều lớp, sửa trên hình

Đo ngày 23/12/2026, cùng máy (2 lõi, không card). Phim 20 cảnh, 40 giây, 10 lớp chữ, 3 chuyển cảnh, 1080×1920.

| Việc | Tới khi có bản xem thử mới |
|---|---|
| Sửa chữ, dời chữ | 1,4–1,5 giây |
| Chỉnh màu một cảnh | 1,8 giây |
| Chỉnh âm lượng (phim 16 giây) | 0,5 giây, không dựng lại hình |
| Xem thử lần đầu | 10,0 giây |
| Xuất thường / chất lượng cao | 37 / 38 giây (23 / 46 MB) |

Chỗ nối giữa các mảnh: so từng khung với bản dựng liền một mạch, nguồn 25, 29,97, 30 và 60 hình/giây ở tốc độ 0,5×, 1×, 1,7×: 0 khung lệch.

Chưa so trực tiếp thời gian với VideoStudio trên cùng một phim.


# Bản 0.6: thẻ đồ hoạ, chat, phim dài

Cùng máy, ngày 23/12/2026.

| Việc | 0.5 | 0.6 |
|---|---|---|
| Sửa hoặc dời chữ, phim 40 giây | 1,4–1,5 giây | 0,5 giây |
| Chỉnh màu một cảnh | 1,8 giây | 0,7 giây |
| Sửa một cảnh, phim 10 phút, 200 cảnh | 18,7 giây | 1,8 giây |

Nhờ hai việc: nhớ thông số tệp nguồn (trước đây lần nào cũng hỏi lại từng tệp) và dùng lại phần tiếng đã nén khi tiếng không đổi. Vẽ một khung thẻ ở nửa cỡ: 2–39 ms.


# Bản 0.7: trang chủ, cắt bằng chữ, mẫu, riêng tư

Cùng máy, ngày 23/12/2026. Đi hết đường của người mới trong trình duyệt thật, không gõ lệnh: nạp thư mục, tạo video, cắt, áp nhận diện, xuất.

- Nạp 7 video (48 giây) và chép lời 1 video 12,8 giây: 9 giây, mô hình đã tải sẵn.
- Clip nói 12,8 giây có một câu nói nhầm: chọn chữ, cắt, rồi bỏ khoảng lặng còn 6,1 giây. Cho máy nghe lại phim đã xuất: câu nhầm mất hẳn, các câu còn lại đủ chữ. Mới thử với một clip ghép giọng máy, chưa thử với người thật nói ngoài hiện trường.
- Máy nghe (mô hình small) nhầm 3 trong 33 chữ của clip đó.
- Xuất cùng lúc 9:16 và 16:9 cho phim 9 giây: 24,6–30,3 giây.
- 66 bài kiểm thử đạt trên Linux. Bộ cài Windows chưa chạy lần nào.
