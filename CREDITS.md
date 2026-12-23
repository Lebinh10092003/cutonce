# Nguồn và ghi công / Credits

CutOnce do Lê Văn Bình sở hữu, viết cùng Claude (Anthropic). Giấy phép của CutOnce không thay đổi giấy phép của những thứ dưới đây.
CutOnce is owned by Lê Văn Bình and was written with Claude (Anthropic). Everything below keeps its own license.

## Công cụ được gọi khi chạy (không chép mã vào repo này)

| Thứ | Tác giả | Giấy phép | Dùng để |
|---|---|---|---|
| [seek2mp4](https://github.com/TongDucThanhNam/seek2mp4) 0.2.9 | Tong Duc Thanh Nam | Apache-2.0 | Dựng đoạn đồ hoạ HTML (`cutonce/web.py`), tải qua npm khi cần |
| [FFmpeg](https://ffmpeg.org/legal.html) | FFmpeg developers | LGPL/GPL tuỳ bản cài; bản tự tải trên Windows là [gyan.dev essentials](https://www.gyan.dev/ffmpeg/builds/), GPLv3 | Giải mã, cắt, ghép, đổi màu, trộn tiếng |
| [uv](https://github.com/astral-sh/uv) | Astral | Apache-2.0 / MIT | Bộ cài Windows dùng để tải Python riêng và cài thư viện |
| [Claude Code](https://code.claude.com/docs) | Anthropic | Điều khoản của Anthropic | AI lập dàn ý và chọn cảnh |
| [Antigravity CLI](https://antigravity.google/terms) | Google | Điều khoản của Google | AI nhìn ảnh ghép |

## Mô hình (tải về ở lần chạy đầu)

| Mô hình | Tác giả | Giấy phép |
|---|---|---|
| [SigLIP 2 base patch16 224](https://huggingface.co/google/siglip2-base-patch16-224), bản [ONNX](https://huggingface.co/onnx-community/siglip2-base-patch16-224-ONNX) của onnx-community | Google | Apache-2.0 |
| [Whisper](https://github.com/openai/whisper), chạy bằng [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (SYSTRAN) | OpenAI | MIT |

## Thư viện Python

NumPy (BSD-3-Clause và kèm theo), OpenCV (Apache-2.0), Pillow (MIT-CMU), ONNX Runtime (MIT), tokenizers và huggingface_hub (Apache-2.0), faster-whisper (MIT).

## Ý tưởng học từ dự án khác

- [video-use](https://github.com/browser-use/video-use) (Browser Use, MIT): danh sách cắt có lý do cho từng đoạn, người duyệt trước khi cắt, tách đoạn rồi nối không nén lại, làm nhỏ dần tiếng ở mép cắt. Viết lại từ đầu, không chép mã.
- VideoStudio (Lê Văn Bình): cách nhận ra một tệp bằng nội dung, và định dạng `cat-nhanh.json`.

## Nghiên cứu được dẫn

- TIMELINE-BENCH: Evaluating Agents on Realistic Video-Editing Tasks, from Raw Footage to Final Cut. G. Gupta, N. Arora, P. K. Tankala. [arXiv:2609.35143](https://arxiv.org/abs/2609.35143)
- AgenticVBench Pro. [arXiv:2612.14340](https://arxiv.org/abs/2612.14340)
- SigLIP 2. [arXiv:2502.14786](https://arxiv.org/abs/2502.14786)

## Dữ liệu dùng để đo (không kèm trong repo; đọc điều khoản ở trang nguồn trước khi dùng)

- UCF101, K. Soomro, A. R. Zamir, M. Shah, bản rút gọn [sayakpaul/ucf101-subset](https://huggingface.co/datasets/sayakpaul/ucf101-subset)
- [FLEURS](https://huggingface.co/datasets/google/fleurs), Google, phần tiếng Việt

## Giấy phép của CutOnce

Văn bản [PolyForm Noncommercial 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0) do The PolyForm Project soạn.

## Xưởng và giọng đọc (bản 0.4)

- **[VideoStudio](https://github.com/Lebinh10092003/VideoStudio)** (Lê Văn Bình): ý tưởng xưởng chỉnh sửa, giọng đọc và cách gọi VieNeu theo lô; luật xoá dồn, đánh dấu I/O, mức hạ nhạc khi có người nói. Trang xưởng của CutOnce viết mới, không chép mã của Motion Workbench hay video-shotcraft.
- **[VieNeu-TTS](https://pypi.org/project/vieneu/)** (gói `vieneu`, Apache-2.0): giọng đọc tiếng Việt. Người dùng tự cài bằng `cutonce giong-cai`, không đóng kèm trong repo này. Mô hình và các giọng có sẵn theo điều khoản riêng trên trang của chúng.
