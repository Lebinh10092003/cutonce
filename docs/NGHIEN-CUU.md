# Vì sao AI dựng video từ kho lớn hay chậm, và repo này gỡ thế nào

Ngày 22/12/2026. Số đo của repo nằm ở `KET-QUA-DO.md`.

## 1. Nghẽn ở đâu, vì sao, gỡ thế nào

| Chỗ nghẽn | Bằng chứng | Lý do | Cách gỡ trong repo |
|---|---|---|---|
| Đọc video nguồn | Đo clip 1080p 6 phút: quy trình nhiều lượt mất 181 giây, một lượt mất 72 giây | Mỗi lần xem lại mở và giải mã lại cùng một tệp; các lời gọi xếp hàng sau một làn | Giải mã mỗi video đúng một lần, lấy hết mọi thứ cần trong lần đó, lưu vào kho. Nhận tệp bằng nội dung nên đổi tên, chuyển chỗ không phải đọc lại |
| AI nhìn hình | video-use ước tính nạp mọi khung là khoảng 45 triệu token | Gửi video hoặc hàng trăm khung cho AI | Máy lọc trước; AI chỉ xem 3 ứng viên đầu mỗi nhịp bằng ảnh nét từ tệp gốc, và mỗi cảnh chỉ một lần trong đời kho |
| AI chọn cảnh | AgenticVBench Pro: 0,79 điểm khi được chỉ rõ cần cắt gì, 0,33 khi tự chọn | Chưa có tiêu chí mà đã phải chọn | Dàn ý ghi tiêu chí trước (`phai_co`, `loai_tru`); luật cứng do code giữ |
| AI tự chấm nhiều vòng | Timeline-Bench: 93% lượt báo thành công, bản tốt nhất đạt 15/56. | Người làm và người chấm là một | Một lần chọn, tối đa một lần sửa khuôn, rồi **người** duyệt một bảng |
| Dựng lại | Đo video 13 giây: dựng cả 8,9 giây, đổi một cảnh 2,0 giây | Đổi một cảnh phải dựng cả video | Mỗi đoạn là một tệp nhớ theo nội dung; đổi một cảnh chỉ mã hoá một đoạn |

## 2. Công nghệ đã cân nhắc

| Việc | Chọn | Không chọn, vì sao |
|---|---|---|
| Tìm theo hình | SigLIP 2 base 224 (Apache-2.0, đa ngữ), ONNX | OpenCLIP ViT-B/32: chỉ hiểu tiếng Anh. Qwen3-VL-Embedding: cần GPU 8 GB trở lên. TwelveLabs, Gemini Embedding: trả phí |
| Tách cảnh | Tự viết trên dòng khung 5 hình/giây | PySceneDetect: tốt nhưng phải giải mã thêm một lượt |
| Lưu và tìm | SQLite + FTS5 + numpy | ChromaDB, Postgres: thêm một dịch vụ phải nuôi mà kho 90.000 cảnh vẫn chỉ mất dưới 0,1 giây |
| Chép lời | faster-whisper trên máy | ElevenLabs Scribe (video-use dùng): trả phí |
| AI | Claude Code và Antigravity bằng gói đang có | API trả phí |
| Dựng đồ hoạ HTML | seek2mp4 (Tong Duc Thanh Nam, Apache-2.0) | Chụp màn hình từng khung: chậm hơn khoảng 2,8 lần khi thử |
| Dựng | ffmpeg, NVENC khi có | Remotion: hợp với chữ và đồ hoạ, chậm hơn cho việc chỉ cắt ghép |

Từ video-use, repo học ý tưởng: danh sách cắt có lý do, duyệt trước khi cắt, tách đoạn rồi nối không nén lại, nhỏ dần tiếng ở mép cắt. Không chép mã.

## 3. Điều khoản của hai gói (đọc ngày 22/12/2026)

- Claude: đăng nhập bằng gói thì `claude -p` trừ vào hạn mức gói (support.claude.com, bài 15036540). Chế độ `--bare` không dùng đăng nhập gói, nên repo không dùng cờ đó.
- Antigravity: mục 6 của điều khoản cho chạy `agy` nền và cho công cụ khác gọi bản gốc; cấm lấy token đăng nhập dùng ở phần mềm khác. Repo chỉ gọi lệnh `agy`, không đọc token.
- Google không công bố con số hạn mức. Nên đặt "AI Credit Overages" là Never.

## 4. Có đạt yêu cầu không

| Yêu cầu | Kết quả |
|---|---|
| Đọc hàng nghìn video | Đạt về thiết kế và tốc độ tìm (thử giả lập 2.000 video). Chưa nạp thật một kho hàng nghìn video dài |
| Logic rõ ràng | Đạt: mỗi bước một tệp JSON, mỗi cảnh có lý do, bản khoá trước khi dựng |
| Không đánh giá đi đánh giá lại | Đạt: số lần gọi AI bị chặn trong code và có kiểm thử |
| Ít token | Đạt theo ước tính, chưa đo bằng tài khoản thật |
| Dựng nhanh | Đạt với cắt ghép; chưa đo trên Windows có card |
| Miễn phí hoặc dùng gói có sẵn | Đạt |
| Chọn cảnh hay như người dựng | **Chưa đạt**, và chưa công cụ nào đạt. Vì vậy có bước duyệt |

## Nguồn

Danh sách đầy đủ kèm giấy phép: `../CREDITS.md`.

- video-use: https://github.com/browser-use/video-use
- Timeline-Bench: https://arxiv.org/abs/2609.35143
- AgenticVBench Pro: https://arxiv.org/abs/2612.14340
- SigLIP 2: https://arxiv.org/abs/2502.14786
- Antigravity CLI: https://antigravity.google/docs/cli/headless/ và https://antigravity.google/terms
- Claude Code: https://code.claude.com/docs/en/headless.md
