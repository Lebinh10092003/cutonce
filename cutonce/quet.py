"""Đọc một video đúng MỘT lần giải mã: từ cùng một dòng khung hình nhỏ mà tách cảnh, đo nét/sáng/chuyển động,
lấy ảnh đại diện và ảnh cho phần tìm theo nghĩa. Giải mã là phần đắt nhất nên không làm lần thứ hai."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np

from .chung import FFMPEG, FFPROBE, NO_WINDOW, Loi, chay

DUOI = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".mts", ".m2ts", ".3gp", ".mpg", ".mpeg", ".wmv"}
FPS = 5            # khung lấy mẫu mỗi giây
CANH = 384         # cạnh dài của khung nhỏ
BAN_DOC = "2"      # đổi cách đọc thì tăng số này: kho cũ được đọc lại, lời đã chép vẫn giữ
DAI_NHAT = 10.0    # đoạn dài mà nội dung không đổi mới bị chia đều
LECH = 0.42        # hình lệch bền quá mức này so với đoạn đang mở thì là nội dung mới
NGAN_NHAT = 0.6
_CARD: bool | None = None


def liet_ke(folder: Path) -> list[Path]:
    if folder.is_file():
        return [folder]
    return sorted(p for p in folder.rglob("*") if p.suffix.lower() in DUOI and p.is_file()
                  and not any(part.startswith(".") for part in p.relative_to(folder).parts))


def ban_nhe(path: Path) -> Path:
    """Bản nhẹ máy quay tự ghi cạnh bản gốc (.LRF của DJI, .LRV của GoPro): cùng thời gian, giải mã nhanh hơn nhiều."""
    for suffix in (".LRF", ".lrf", ".LRV", ".lrv"):
        light = path.with_suffix(suffix)
        if light.is_file() and light.stat().st_size > 0:
            return light
    return path


def do(path: Path) -> dict:
    done = chay([FFPROBE, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path], 120)
    try:
        data = json.loads(done.stdout or b"{}")
    except ValueError:
        data = {}
    streams = data.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")), None)
    if not video or not video.get("width"):
        raise Loi("không đọc được hình (tệp hỏng hoặc không phải video)")
    dur = next((float(d) for d in ((data.get("format") or {}).get("duration"), video.get("duration")) if d and d != "N/A"), 0.0)
    if dur <= 0:
        raise Loi("không đo được độ dài")
    turn = next((s.get("rotation") for s in video.get("side_data_list") or [] if s.get("rotation") is not None),
                (video.get("tags") or {}).get("rotate", 0))
    w, h = int(video["width"]), int(video["height"])
    sar = (video.get("sample_aspect_ratio") or "1:1").split(":")
    if len(sar) == 2 and sar[0] not in ("0", "1") and sar[1] != "0":
        w = round(w * int(sar[0]) / int(sar[1]))
    if abs(round(float(turn or 0) / 90)) % 2:
        w, h = h, w
    num, den = (video.get("avg_frame_rate") or "30/1").split("/")
    return {"dur": dur, "w": w, "h": h, "fps": float(num) / float(den) if float(den or 0) and float(num) else 30.0,
            "audio": any(s.get("codec_type") == "audio" for s in streams),
            "hdr": video.get("color_transfer") if video.get("color_transfer") in ("smpte2084", "arib-std-b67") else ""}


def co_card() -> bool:
    """Card NVIDIA giải mã được thật hay không (có bản ffmpeg mang CUDA mà máy không có card)."""
    global _CARD
    if _CARD is None:
        if os.environ.get("CUTONCE_CPU") == "1":
            _CARD = False
        else:
            _CARD = chay([FFMPEG, "-v", "error", "-init_hw_device", "cuda", "-f", "lavfi", "-i", "nullsrc", "-frames:v", "1", "-f", "null", "-"], 60).returncode == 0
    return _CARD


def _co_nho(w: int, h: int) -> tuple[int, int]:
    scale = min(1.0, CANH / max(w, h))
    even = lambda v: max(2, round(v * scale / 2) * 2)
    return even(w), even(h)


def khung(path: Path, info: dict):
    """Lần lượt (giây, khung BGR nhỏ). Bộ nhớ không tăng theo độ dài video."""
    w, h = _co_nho(info["w"], info["h"])
    size = w * h * 3
    ways = [["-hwaccel", "cuda"], []] if co_card() else [[]]
    for i, accel in enumerate(ways):
        cmd = [FFMPEG, "-v", "error", "-nostdin", *accel, "-i", str(path), "-map", "0:v:0", "-an", "-sn", "-dn",
               "-vf", f"fps={FPS}:round=near,scale={w}:{h}:flags=area,setsar=1", "-pix_fmt", "bgr24", "-f", "rawvideo", "-"]
        # stderr ra tệp tạm: một video lỗi nhiều có thể in đầy ống và làm ffmpeg đứng mãi
        with tempfile.TemporaryFile() as err:
            child = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, bufsize=size * 2, creationflags=NO_WINDOW)
            n = 0
            try:
                while len(raw := child.stdout.read(size)) == size:
                    yield n / FPS, np.frombuffer(raw, np.uint8).reshape(h, w, 3)
                    n += 1
            finally:
                child.stdout.close()
                if child.poll() is None and n == 0:
                    child.kill()
                child.wait()
            if n:
                return
            if i == len(ways) - 1:
                err.seek(0)
                raise Loi("không giải mã được: " + err.read().decode("utf-8", "replace").strip()[-160:])


def _dau(small) -> tuple[np.ndarray, np.ndarray]:
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1, 2], None, [12, 4, 6], [0, 180, 0, 256, 0, 256]).ravel()
    return hist / max(1.0, hist.sum()), cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)


def dhash(gray) -> int:
    g = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA).astype("int16")
    value = int("".join("1" if b else "0" for b in (g[:, 1:] > g[:, :-1]).ravel()), 2)
    return value - (1 << 64) if value >= 1 << 63 else value  # SQLite giữ số 64 bit có dấu


def tach_canh(scores: np.ndarray) -> list[int]:
    """Chỗ đổi cảnh: khác hẳn khung trước VÀ khác hơn nhiều so với nhịp thay đổi quanh đó (máy lia, tay run không bị tính)."""
    cuts = []
    for i in range(1, len(scores)):
        around = np.r_[scores[max(1, i - 4):i], scores[i + 1:i + 5]]
        base = float(np.median(around)) if len(around) else 0.0
        if scores[i] > 0.28 and scores[i] > 2.2 * base + 0.08 and (not cuts or i - cuts[-1] >= 2):
            cuts.append(i)
    return cuts


def tach_noi_dung(feats: list, a: int, b: int) -> list[tuple[int, int, bool]]:
    """Trong một cú máy, mở đoạn mới khi hình lệch HẲN và BỀN (3 mẫu liền) so với trung bình của đoạn đang mở: bắt được chuyển
    cảnh mờ dần và máy lia sang chỗ khác. Trả (đầu, cuối, có phải chỗ nối do nội dung đổi không)."""
    if b - a < 2.4 * FPS:
        return [(a, b, False)]  # cú máy ngắn: chia nữa thì mảnh nào cũng quá ngắn để dùng
    out, start, run = [], a, 0
    hist, tiny, n = feats[a][0].astype("float64"), feats[a][1].astype("float64"), 1
    for i in range(a + 1, b):
        gap = 0.3 * np.abs(feats[i][0] - hist / n).sum() + 1.9 * np.abs(feats[i][1] - tiny / n).mean() / 255
        if gap <= LECH:
            run = 0
            hist, tiny, n = hist + feats[i][0], tiny + feats[i][1], n + 1
            continue
        run += 1
        if run >= 3 and i - start >= FPS:
            out.append((start, i - 2, start > a))
            start, run = i - 2, 0
            hist, tiny, n = feats[start][0].astype("float64"), feats[start][1].astype("float64"), 1
    out.append((start, b, start > a))
    # đoạn dưới 0,8 giây kẹp giữa hai chỗ nối chính là lúc hình đang hoà vào nhau: bỏ
    return [s for k, s in enumerate(out) if not (0 < k < len(out) - 1 and (s[1] - s[0]) / FPS < 0.8)] or [(a, b, False)]


def doc(path: Path) -> tuple[dict, list[dict]]:
    """Trả (thông tin video, các cảnh). Mỗi cảnh có ảnh đại diện nhỏ ('thumb') và ảnh JPEG cho phần tìm theo nghĩa ('jpg')."""
    info = do(path)
    source = ban_nhe(path)
    probe = do(source) if source != path else info
    times, scores, sharp, bright, places, feats = [], [], [], [], [], []
    last = None
    # khung nằm trên đĩa tạm, không nằm trong bộ nhớ: video vài giờ cũng chỉ tốn RAM như video ngắn
    with tempfile.TemporaryFile() as store:
        info, shots = _doc(info, source, probe, times, scores, sharp, bright, places, feats, last, store)
    return info, shots


def _doc(info, source, probe, times, scores, sharp, bright, places, feats, last, store):
    for t, frame in khung(source, probe):
        small = cv2.resize(frame, (96, 54), interpolation=cv2.INTER_AREA)
        hist, gray = _dau(small)
        if last is None:
            scores.append(0.0)
        else:
            scores.append(float(0.3 * np.abs(hist - last[0]).sum() + 1.9 * cv2.absdiff(gray, last[1]).mean() / 255))
        last = hist, gray
        feats.append((hist, cv2.resize(small, (16, 9), interpolation=cv2.INTER_AREA).astype("float32")))
        full = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        sharp.append(float(cv2.Laplacian(full, cv2.CV_32F).var()))
        bright.append(float(full.mean()))
        times.append(t)
        data = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()
        places.append((store.tell(), len(data)))
        store.write(data)
    scores = np.array(scores)
    edges = [0, *tach_canh(scores), len(times)]
    shots = []
    pieces = [p for a, b in zip(edges, edges[1:]) for p in tach_noi_dung(feats, a, b)]
    for a, b, _ in pieces:
        # khung lấy mẫu lệch khung thật tối đa nửa bước: lùi vào nửa bước ở mỗi chỗ cắt để không dính khung của cảnh bên
        half = 0.5 / FPS
        t0 = times[a] + (half if a else 0.0)
        t1 = min(times[b - 1] - half * 0.1 if b < len(times) else info["dur"], info["dur"])
        if t1 - t0 < NGAN_NHAT:
            continue
        parts = max(1, int(np.ceil((t1 - t0) / DAI_NHAT)))
        step = (t1 - t0) / parts
        for p in range(parts):
            s0, s1 = t0 + p * step, t0 + (p + 1) * step
            inside = [i for i in range(a, b) if s0 <= times[i] <= s1] or [min(b - 1, max(a, round((s0 + s1) / 2 * FPS)))]
            core = inside[len(inside) // 5: max(len(inside) // 5 + 1, len(inside) - len(inside) // 5)]
            k = max(core, key=lambda i: sharp[i])
            store.seek(places[k][0])
            jpg = store.read(places[k][1])
            img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
            shots.append({
                "t0": round(s0, 3), "t1": round(s1, 3), "key_t": round(times[k], 3), "sharp": round(float(np.median([sharp[i] for i in inside])), 1),
                "bright": round(float(np.median([bright[i] for i in inside])), 1),
                "motion": round(float(np.mean([scores[i] for i in inside if i > a] or [0])), 4),
                "dhash": dhash(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)), "jpg": jpg,
                "thumb": cv2.imencode(".jpg", _vua(img, 320), [cv2.IMWRITE_JPEG_QUALITY, 78])[1].tobytes()})
    return info, shots


def _vua(img, edge: int):
    h, w = img.shape[:2]
    scale = min(1.0, edge / max(h, w))
    return cv2.resize(img, (max(1, round(w * scale)), max(1, round(h * scale))), interpolation=cv2.INTER_AREA) if scale < 1 else img
