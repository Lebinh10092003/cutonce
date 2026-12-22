"""Đọc một video: từ một dòng khung hình nhỏ mà tách cảnh, đo nét/sáng/chuyển động, lấy ảnh đại diện và ảnh cho phần
tìm theo nghĩa. Giải mã là phần đắt nhất nên video có khung khoá dày (điện thoại, máy quay) chỉ giải mã khung khoá,
và chỉ giải mã đủ ở những quãng mà hai khung khoá liền nhau khác nhau."""
from __future__ import annotations

import json
import os
import re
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
KHOA_THUA = 1.1    # khung khoá cách nhau quá chừng này giây thì không đủ dày để chỉ đọc khung khoá
KHOA_LECH = 0.28   # hai khung khoá khác nhau quá mức này, và hơn hẳn nhịp đổi quanh đó, thì giải mã đủ quãng giữa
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


def _doc_ong(path: Path, w: int, h: int, truoc: list, loc: str, err):
    """Chạy ffmpeg, lần lượt trả từng khung BGR nhỏ. stderr ra tệp tạm: một video lỗi nhiều có thể in đầy ống và làm ffmpeg đứng mãi."""
    size = w * h * 3
    cmd = [FFMPEG, "-hide_banner", "-nostdin", *truoc, "-i", str(path), "-map", "0:v:0", "-an", "-sn", "-dn",
           "-vf", f"{loc}scale={w}:{h}:flags=area,setsar=1", "-fps_mode", "passthrough", "-pix_fmt", "bgr24", "-f", "rawvideo", "-"]
    child = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, bufsize=size * 2, creationflags=NO_WINDOW)
    done = False
    try:
        while len(raw := child.stdout.read(size)) == size:
            yield np.frombuffer(raw, np.uint8).reshape(h, w, 3)
        done = True
    finally:
        child.stdout.close()
        if not done:
            child.kill()
        child.wait()


def khung(path: Path, info: dict):
    """Giải mã đủ: lần lượt (giây, khung BGR nhỏ), 5 khung mỗi giây. Bộ nhớ không tăng theo độ dài video."""
    yield from _du(path, info)


def _du(path: Path, info: dict, tu: float = 0.0, dai: float | None = None):
    w, h = _co_nho(info["w"], info["h"])
    cut = [*(["-ss", f"{tu:.6f}"] if tu else []), *(["-t", f"{dai:.6f}"] if dai else [])]
    ways = [["-hwaccel", "cuda"], []] if co_card() and dai is None else [[]]
    for i, accel in enumerate(ways):
        with tempfile.TemporaryFile() as err:
            n = 0
            for frame in _doc_ong(path, w, h, ["-v", "error", *accel, *cut], f"fps={FPS}:round=near,", err):
                yield tu + n / FPS, frame
                n += 1
            if n or dai is not None:
                return
            if i == len(ways) - 1:
                err.seek(0)
                raise Loi("không giải mã được: " + err.read().decode("utf-8", "replace").strip()[-160:])


def moc_khoa(path: Path) -> list[float]:
    """Giây của từng khung khoá, chỉ đọc gói dữ liệu chứ không giải mã. Rỗng nếu tệp không cho biết."""
    done = chay([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,flags:format=start_time", "-of", "csv", path], 900)
    marks, start = [], 0.0
    for line in done.stdout.decode("utf-8", "replace").splitlines():
        part = line.strip().split(",")
        try:
            if part[0] == "packet" and len(part) > 2 and "K" in part[2]:
                marks.append(float(part[1]))
            elif part[0] == "format":
                start = float(part[1])
        except ValueError:
            return []
    return sorted(m - start for m in marks)


def khoa_day(marks: list[float], dur: float) -> bool:
    return len(marks) >= 3 and marks[0] < 0.5 and max(np.diff([*marks, dur])) <= KHOA_THUA


def khung_thua(path: Path, info: dict, marks: list[float]):
    """Như khung(), nhưng chỉ giải mã khung khoá; trả (giây, khung, giây thật của khung, độ đổi hoặc None).
    Giữa hai khung khoá, nửa đầu mượn khung trước, nửa sau mượn khung sau (đúng đối tượng cũ, nơi gọi khỏi tính lại), độ đổi chia
    đều: máy lia, tay run, xe chạy đều không cần xem kỹ. Chỗ đổi đột ngột so với xung quanh thì giải mã đủ để tìm đúng điểm cắt.
    Video cắt cảnh dày thì chuyển hẳn sang giải mã đủ phần còn lại."""
    w, h = _co_nho(info["w"], info["h"])
    wait: list = []    # (khung khoá, độ đổi tới khung khoá sau), giữ vài cái để biết nhịp đổi ở cả hai phía
    past: list[float] = []
    dense = got = i = 0
    last = None

    def quang(gaps_after):
        nonlocal dense, i
        a, b, (frame, gap) = marks[i], marks[i + 1], wait.pop(0)
        around = past[-2:] + gaps_after[:2]
        i += 1
        past.append(gap)
        if gap > KHOA_LECH and gap > 1.3 * (float(np.median(around)) if around else 0.0) + 0.05:
            dense += 1
            if dense >= 8 and dense > 0.4 * i:
                return True, _du(path, info, a)
            return False, ((t, f) for t, f in _du(path, info, a, b - a) if t < b - 0.5 / FPS)
        return False, _muon(a, b, frame, wait[0][0], gap)

    with tempfile.TemporaryFile() as err:
        keys = _doc_ong(path, w, h, ["-v", "error", "-skip_frame", "nokey"], "", err)
        try:
            for frame in keys:
                if got >= len(marks):
                    break
                got += 1
                now = _dau(cv2.resize(frame, (96, 54), interpolation=cv2.INTER_AREA))
                if wait:
                    wait[-1][1] = _lech(last, now)
                wait.append([frame, None])
                last = now
                if len(wait) >= 5:
                    het, rows = quang([x[1] for x in wait[1:-1]])
                    if het:
                        keys.close()
                        yield from ((t, f, t, None) for t, f in rows)
                        return
                    yield from (r if len(r) == 4 else (r[0], r[1], r[0], None) for r in rows)
        finally:
            keys.close()
    if got < len(marks) - 1 or not wait:
        raise Loi("khung khoá đọc được không khớp với tệp")
    while len(wait) > 1:
        yield from (r if len(r) == 4 else (r[0], r[1], r[0], None) for r in quang([x[1] for x in wait[1:-1]])[1])
    yield from _muon(marks[i], info["dur"], wait[0][0], wait[0][0], 0.0)


def _muon(a: float, b: float, truoc, sau, gap: float):
    n = max(1, round((b - a) * FPS))
    for k in range(n):
        first = k <= n / 2
        yield a + k / FPS, (truoc if first else sau), (a if first or sau is truoc else b), (gap / n if k else None)


def _lech(x, y) -> float:
    return float(0.3 * np.abs(x[0] - y[0]).sum() + 1.9 * cv2.absdiff(x[1], y[1]).mean() / 255)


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
        # khung mượn lặp lại chỉ là một lần nhìn: bền thì phải thấy ở đủ ba khung thật
        if run >= 3 and i - start >= FPS and len({id(f) for f in feats[i - run + 1:i + 1]}) >= 3:
            cut = i - 2 if feats[i] is not feats[i - 1] and feats[i - 1] is not feats[i - 2] else max(start + 1, i - run + 1)
            out.append((start, cut, start > a))
            start, run = cut, 0
            hist, tiny, n = feats[start][0].astype("float64"), feats[start][1].astype("float64"), 1
    out.append((start, b, start > a))
    # đoạn dưới 0,8 giây kẹp giữa hai chỗ nối chính là lúc hình đang hoà vào nhau: bỏ
    return [s for k, s in enumerate(out) if not (0 < k < len(out) - 1 and (s[1] - s[0]) / FPS < 0.8)] or [(a, b, False)]


def doc(path: Path, ky: bool = False) -> tuple[dict, list[dict]]:
    """Trả (thông tin video, các cảnh). Mỗi cảnh có ảnh đại diện nhỏ ('thumb') và ảnh JPEG cho phần tìm theo nghĩa ('jpg').
    `ky`: luôn giải mã đủ, không dùng lối đọc khung khoá."""
    info = do(path)
    source = ban_nhe(path)
    probe = do(source) if source != path else info
    marks = [] if ky or os.environ.get("CUTONCE_KY") == "1" else moc_khoa(source)
    if khoa_day(marks, probe["dur"]):
        try:
            return info, _doc(info, khung_thua(source, probe, marks))
        except Loi:
            pass  # tệp ghi mốc khung khoá sai: đọc lại theo lối đủ
    return info, _doc(info, khung(source, probe))


def _doc(info: dict, frames) -> list[dict]:
    # khung nằm trên đĩa tạm, không nằm trong bộ nhớ: video vài giờ cũng chỉ tốn RAM như video ngắn
    with tempfile.TemporaryFile() as store:
        return _tach(info, frames, store)


def _tach(info, frames, store):
    times, real, scores, sharp, bright, places, feats = [], [], [], [], [], [], []
    last = same = None
    for t, frame, *more in frames:
        that, doi = more or (t, None)  # khung mượn thì giây thật của nó khác giây đang đứng
        times.append(t)
        real.append(that)
        if frame is same:
            for row in (sharp, bright, places, feats):
                row.append(row[-1])
            scores.append(doi or 0.0)
            continue
        same = frame
        small = cv2.resize(frame, (96, 54), interpolation=cv2.INTER_AREA)
        now = _dau(small)
        scores.append(doi if doi is not None else 0.0 if last is None else _lech(now, last))
        last = now
        feats.append((now[0], cv2.resize(small, (16, 9), interpolation=cv2.INTER_AREA).astype("float32")))
        full = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        sharp.append(float(cv2.Laplacian(full, cv2.CV_32F).var()))
        bright.append(float(full.mean()))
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
            inside = [i for i in range(a, b) if s0 <= times[i] <= s1] or [min(b - 1, max(a, int(np.searchsorted(times, (s0 + s1) / 2))))]
            core = inside[len(inside) // 5: max(len(inside) // 5 + 1, len(inside) - len(inside) // 5)]
            k = max([i for i in core if s0 <= real[i] <= s1] or core, key=lambda i: sharp[i])
            store.seek(places[k][0])
            jpg = store.read(places[k][1])
            img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
            shots.append({
                "t0": round(s0, 3), "t1": round(s1, 3), "key_t": round(min(max(real[k], s0), s1), 3), "sharp": round(float(np.median([sharp[i] for i in inside])), 1),
                "bright": round(float(np.median([bright[i] for i in inside])), 1),
                "motion": round(float(np.mean([scores[i] for i in inside if i > a] or [0])), 4),
                "dhash": dhash(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)), "jpg": jpg,
                "thumb": cv2.imencode(".jpg", _vua(img, 320), [cv2.IMWRITE_JPEG_QUALITY, 78])[1].tobytes()})
    return shots


def _vua(img, edge: int):
    h, w = img.shape[:2]
    scale = min(1.0, edge / max(h, w))
    return cv2.resize(img, (max(1, round(w * scale)), max(1, round(h * scale))), interpolation=cv2.INTER_AREA) if scale < 1 else img
