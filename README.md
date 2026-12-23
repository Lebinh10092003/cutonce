# CutOnce

*Read once. Pick once. Cut once.*

Turn thousands of source videos into one edited video, using local search and the AI plans you already have. The commands and docs are in Vietnamese for now.

**Credits:** HTML segments are rendered with [seek2mp4](https://github.com/TongDucThanhNam/seek2mp4) by Tong Duc Thanh Nam (Apache-2.0). Full list of tools, models, papers and data: [CREDITS.md](CREDITS.md).

**License:** source-available. Free for noncommercial use ([PolyForm Noncommercial 1.0.0](LICENSE.md)); [commercial use needs a paid license](COMMERCIAL.md).

Đọc kho hàng nghìn video **một lần**, tìm cảnh bằng câu tiếng Việt, để AI chọn **một lượt**, bạn duyệt một bảng, máy dựng và chỉ làm lại đoạn bị đổi.

Không có API trả phí nào. Phần đọc, tìm và dựng chạy trên máy. Phần cần AI dùng gói Claude và Antigravity đã đăng nhập; mọi khoá API bị gỡ khỏi các lần gọi AI.

## Cài (Windows, không gõ lệnh)

1. Bấm **Code → Download ZIP** ở đầu trang này, giải nén.
2. Bấm đúp `cai-dat.bat`. Nó tự tải Python riêng và FFmpeg, không cần quyền quản trị, không đụng tới Python đang có. Windows có thể hỏi lại vì tệp tải từ mạng.
3. Bấm đúp biểu tượng **CutOnce** trên màn hình.

Trang chủ mở trong trình duyệt. Vào **Kho nguồn**, chọn thư mục video, bấm **Bắt đầu nạp**. Lần nạp đầu tải thêm mô hình khoảng 970 MB. Gỡ: xoá `%LOCALAPPDATA%\CutOnce` và biểu tượng; video đã làm nằm ở `Videos\CutOnce`, không bị xoá theo.

## Trang chủ

- **Video của tôi:** tạo, nhân bản, đổi tên, xoá (vào `_da-xoa`, lấy lại được), xuất nhiều video một lượt.
- **Kho nguồn:** thêm thư mục, chép lời nói, bỏ thư mục khỏi kho. Vẫn dựng được trong lúc nạp.
- **Mẫu và làm hàng loạt:** giữ một video làm mẫu, viết `{{gia}}` ở chữ, lời đọc hay thẻ, rồi dán bảng từ Excel. Mỗi hàng thành một video; cột `canh1`, `canh2`… thay cảnh theo câu tả.
- **Bộ nhận diện:** màu, phông, logo, màn kết, áp vào video bằng một nút.
- **Riêng tư:** tắt hẳn AI bên ngoài, đánh dấu thư mục kín để AI không thấy, xem nhật ký đã gửi gì.

## Cài bằng lệnh

Cần Python 3.10 trở lên và FFmpeg trong PATH (Windows: `cutonce ffmpeg` tải giúp). `cutonce` không kèm gì sẽ mở trang chủ.

```powershell
git clone <địa chỉ repo này> cutonce
cd cutonce
py -m venv .venv
.venv\Scripts\activate
pip install -e ".[loi]"
```

Có card NVIDIA thì tính vector bằng card, nhanh hơn nhiều:

```powershell
pip uninstall -y onnxruntime
pip install onnxruntime-gpu
```

Card khác trên Windows: thay `onnxruntime-gpu` bằng `onnxruntime-directml`. Lần chạy đầu tải mô hình (khoảng 970 MB), sau đó không cần mạng.

Video từ điện thoại, máy quay thường có khung khoá mỗi giây: máy chỉ giải mã khung khoá, và chỉ giải mã đủ ở chỗ hình đổi đột ngột, nên đọc nhanh hơn khoảng 3 lần. Video khung khoá thưa thì tự giải mã đủ. Muốn luôn giải mã đủ: `cutonce nap ... --ky`.

## Dùng

```powershell
cutonce nap "D:\Video nguon"          # đọc kho; bị ngắt thì chạy lại là làm tiếp
cutonce loi                           # chép lời (chỉ cần khi clip có người nói)
cutonce tim "em bé đang bò trên sàn"  # tìm thử, 0 token

cutonce dan-y viec\tet "Video 30 giây về không khí Tết ở chợ hoa" --giay 30
cutonce chon viec\tet                 # tìm, AI xem ảnh ghép, chọn một lượt
#   mở viec\tet\bang-chon.html, bấm đổi cảnh nếu muốn, chép lệnh ở cuối trang
cutonce duyet viec\tet --doi 3=3c
cutonce dung viec\tet --thu            # bản xem thử nửa cỡ, dùng cho mọi lần sửa
cutonce dung viec\tet --giong giong.wav --nhac nhac.mp3   # bản chính, khi đã ưng
cutonce so                            # kho có gì, mỗi việc tốn bao nhiêu token
```

Hết hạn mức gói giữa chừng: `cutonce chon viec\tet --khong-ai` chọn bằng điểm của máy, không tốn token nào.

| Lệnh | AI | Ghi ra |
|---|---|---|
| `nap`, `loi`, `tim` | không | kho SQLite trong `%LOCALAPPDATA%\CutOnce` (đổi bằng `CUTONCE_DIR`) |
| `dan-y` | 1 lần gọi Claude | `dan-y.json`, sửa tay được |
| `chon` | 1 lần gọi cho mỗi 24 cảnh **chưa từng xem**, cộng 1 lần chọn | `ung-vien.json`, `chon.json`, `bang-chon.html` |
| `duyet` | không | `duyet.json` (bản khoá), `cat-nhanh.json` (cho VideoStudio) |
| `xuong` | chỉ khi bấm nút AI | `duyet.json`, `ban-dung.mp4` |
| `doc` | không | `giong/*.wav` |
| `dung` | không | `ban-thu.mp4` (với `--thu`), `ban-dung.mp4`, `kiem.json`, `kiem.jpg` |

Câu trả lời của AI sai khuôn thì được hỏi lại đúng một lần, kèm chỗ sai. Không có vòng tự chấm nào.

## Xưởng: sửa bằng mắt, không gõ lệnh

```powershell
cutonce giong-cai          # một lần, chỉ khi muốn có giọng đọc tiếng Việt (khoảng 800 MB)
cutonce xuong viec\tet     # mở trong trình duyệt; việc mới hay việc đã chọn cảnh đều được
```

- **Nguồn:** tìm cảnh trong kho, hoặc kéo ảnh, video, nhạc của bạn vào trang.
- **Mạch chính:** các cảnh nối liền nhau. Kéo để đổi chỗ, kéo mép để cắt, cắt đôi, đổi tốc độ, chuyển cảnh, phóng chậm, chỉnh màu, xoay, lật, mờ dần. Xoá một cảnh thì phần sau dồn lên và các lớp đi theo.
- **Các lớp:** chữ, ảnh, video chồng, nền màu, nhạc và tiếng động; ẩn, khoá, đổi thứ tự. Nhạc tự nhỏ lại khi có người nói.
- **Sửa ngay trên hình:** bấm vào chữ hay ảnh để chọn, kéo để dời (hút vào giữa), kéo góc để đổi cỡ, xoay, bấm đúp để sửa chữ.
- **Giọng đọc và phụ đề:** ghi lời ở từng cảnh, bấm Đọc lời; phụ đề chỉnh được cỡ, màu, phông, vị trí. Thêm phông: bỏ tệp .ttf vào thư mục `phong` trong thư mục kho.
- **Thẻ đồ hoạ động:** 16 thẻ vẽ sẵn: con số chạy, danh sách, tên và chức danh, tiêu đề, so sánh, biểu đồ, vòng phần trăm, trích dẫn, bước, nút kêu gọi, cửa sổ lệnh, đếm ngược, khoanh tròn, mũi tên, thẻ giá, màn kết. Sửa chữ, màu, phông ngay trong trang.
- **Chat với AI:** nhớ các lượt trước; sửa cảnh, chữ, lời đọc và thẻ, hoặc chỉ góp ý khi bạn hỏi. Mỗi lần gửi là một lần gọi, chỉ gửi chữ, hoàn tác được.
- **Cắt bằng chữ:** bấm Chép lời ở một clip có người nói, chọn những chữ thừa rồi cắt bỏ, hoặc bỏ hết khoảng lặng một lần. Bấm đúp để sửa chữ máy nghe nhầm.
- **Phụ đề:** từ giọng đọc và từ tiếng nói thật trong clip; nhập và xuất `.srt`.
- **Tìm cảnh:** lọc theo thư mục và ngày, rê chuột để xem thử. Tệp nguồn không còn ở chỗ cũ thì cảnh được khoanh đỏ.
- **Lịch sử:** quay về bản cũ, giữ tối đa 60 bản.
- **Phím tắt:** J K L, I O, S, Delete, Ctrl + C X V D A Z. Danh sách đầy đủ ở nút Phím tắt.
- **Xuất:** thường hoặc chất lượng cao, thêm khung dọc, ngang, vuông cùng lúc, rồi tự kiểm màn đen, hình đứng, âm lượng.

Vì sao nhanh: phim được chia thành mảnh khoảng 3 giây và nhớ theo nội dung, sửa đâu chỉ dựng lại mảnh đó; tiếng trộn riêng nên chỉnh âm lượng không dựng lại hình.

Xưởng là một máy chủ nhỏ viết bằng thư viện có sẵn của Python, chỉ nghe trên máy này, không cần Node.js. Cần đồ hoạ riêng thì thêm bằng trang HTML, xem mục "Chữ và đồ hoạ".

## Đọc hai tầng

1. **Cả kho, một lần, bằng bản nhỏ.** Cắt theo nội dung: hình đổi hẳn và đổi bền thì mới mở đoạn mới, nên bắt được cả chuyển cảnh mờ dần.
2. **Chỉ những cảnh lọt vòng chọn, từ tệp gốc.** AI nhìn ba khung lớn (đầu, giữa, cuối) của 3 ứng viên đầu mỗi nhịp.
3. **Cảnh đã duyệt, đủ 30 khung mỗi giây.** Máy dời điểm vào tối đa 1 giây để tránh khung nhoè.

Kho không có cảnh cần tìm thì công cụ nói ra. Bản dựng luôn cắt từ tệp gốc.

## Chữ và đồ hoạ

- `chu` trong một nhịp: chữ đè lên clip, vẽ bằng phông có sẵn trên máy (đổi bằng `CUTONCE_FONT`).
- Nhịp `"loai": "html", "trang": "the/gia.html", "giay": 2`: một đoạn đồ hoạ viết bằng HTML, có `window.seek = t => ...`, dựng bằng **seek2mp4**. Cần Node.js 20 trở lên và chạy một lần `npx -y seek2mp4@0.2.9 setup` (tải khoảng 160 MB).
- seek2mp4 chạy trang **không có lớp bảo vệ của trình duyệt**: chỉ dùng trang do bạn viết. CutOnce không nhận địa chỉ web hay tệp ngoài thư mục việc.

## Dùng cùng VideoStudio

Chép `skills/cutonce` vào thư mục skill của Studio. Claude trong ô chat tự chạy `cutonce chon ... --chi-tim`, xem ảnh ghép, ghi bản chọn, rồi chờ bạn duyệt, nên không phải mở thêm phiên Claude nào. Sau khi duyệt, `cat-nhanh.json` đúng định dạng của `cat-nhanh.py`.

## Tự viết dàn ý

Xem `vi-du/dan-y.json`. Mỗi nhịp có `giay`, `loai` (`hinh` hoặc `loi`), `y`, và `tim` (với `hinh`) hoặc `loi` (từ cần nghe). Thêm được `de_nham`, `phai_co`, `loai_tru`, `thu_muc`. Ở mức cả video có `khung` (`9:16`, `16:9`, `1:1`, `4:5`) và `vua` (`tu-dong`, `phu`, `mo`).

## Giới hạn

- Hai loại cảnh trông gần giống nhau (úp rổ và ném rổ) dễ bị lẫn. Ghi cảnh dễ nhầm vào `de_nham` thì đỡ hẳn. Xem `docs/KET-QUA-DO.md`.
- Lệnh gọi `claude` và `agy` viết theo tài liệu chính thức và đã thử với lệnh giả. **Chưa chạy với tài khoản thật.**
- Kiểm thử tự động đạt trên Windows và Linux (không card đồ hoạ; phần gọi AI giả lập chỉ thử trên Linux). Bộ cài `cai-dat.bat` chưa chạy trên máy Windows của người dùng nào. Chưa thử với card NVIDIA, với seek2mp4 trên Windows, hay với một kho lớn thật.
- Video HDR (HLG, PQ) được đổi về màu thường, mới thử với hình mẫu, chưa thử với clip iPhone thật. D-Log của DJI chưa được chỉnh màu.
- Ảnh của các cảnh ứng viên được gửi cho Claude hoặc Antigravity để chọn. Kho có hình không được phép gửi đi thì đánh dấu thư mục kín, bật chế độ riêng tư, hoặc dùng `--khong-ai`.
- Phụ đề của giọng đọc ước theo độ dài chữ, không dò từng từ: lệch vài phần trăm giây, có chỗ tới khoảng 0,3 giây.
- Máy nghe tiếng Việt vẫn nhầm chữ; đọc lại phụ đề trước khi xuất. Video chép lời từ bản 0.6 trở về trước chỉ có mốc từng câu: muốn cắt sát từng chữ thì bỏ thư mục khỏi kho rồi nạp lại.
- Xuất thêm khung khác chỉ tự dời logo của bộ nhận diện; chữ và lớp khác giữ vị trí theo tỉ lệ, nên phải xem lại.
- Chưa xuất được dự án sang CapCut hay Premiere, chưa có giao diện tiếng Anh, chống rung, LUT.
- Tốc độ dưới 1× lặp lại khung hình, không nội suy thêm khung. Chưa có chuyển động theo điểm mốc (keyframe), xoá phông xanh, phát ngược khi xuất.
- Công cụ không biết bản quyền. Video của người khác thì bạn phải tự kiểm quyền dùng.

## Giấy phép

Miễn phí cho cá nhân và mục đích phi thương mại ([LICENSE.md](LICENSE.md)). Dùng thương mại phải mua giấy phép ([COMMERCIAL.md](COMMERCIAL.md)). Đây là mã nguồn xem được, không phải "mã nguồn mở" theo định nghĩa của OSI. Thư viện, mô hình và FFmpeg giữ giấy phép riêng của chúng.

## Kiểm thử

```
pip install -e ".[test]" && pytest
```
