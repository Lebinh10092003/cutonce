"""Đọc kỹ từ BẢN GỐC, nhưng chỉ những cảnh đã lọt vòng chọn. Cả kho đọc bằng bản nhỏ cho nhanh; chất lượng để dành cho chỗ cần."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from .chung import FFMPEG, chay
from .kho import Kho
from .quet import do as do_video
from .tim import bien

NOI = 1.0  # được dời điểm vào nhiều nhất chừng này giây


def _mot_khung(path: str, t: float, edge: int):
    raw = chay([FFMPEG, "-v", "error", "-nostdin", "-ss", f"{max(0, t):.3f}", "-i", path, "-frames:v", "1", "-an",
                "-vf", f"scale={edge}:{edge}:force_original_aspect_ratio=decrease:flags=area", "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "3", "-"], 120).stdout
    return cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR) if raw else None


def ba_khung(cands: list[dict], edge: int = 512, luong: int = 3) -> list[list]:
    """Đầu, giữa, cuối của mỗi đoạn, lấy từ tệp gốc. AI thấy được diễn biến chứ không chỉ một khoảnh khắc."""
    jobs = [(c["tep"], c["tu"] + f * (c["den"] - c["tu"])) for c in cands for f in (.08, .5, .92)]
    with ThreadPoolExecutor(luong) as pool:
        got = list(pool.map(lambda j: _mot_khung(*j, edge), jobs))
    return [got[i:i + 3] for i in range(0, len(got), 3)]


def chinh_diem_cat(kho: Kho, c: dict) -> dict:
    """Đọc đủ khung quanh một cảnh đã chọn rồi dời điểm vào (tối đa 1 giây, vẫn trong cùng cú máy) để tránh khung nhoè và chỗ cắt lọt.
    Chỉ dời khi thấy rõ lợi; không thì giữ nguyên lựa chọn của người duyệt."""
    row = kho.canh([c["canh"]]).get(c["canh"])
    if row is None or not Path(c["tep"]).exists():
        return c
    lo, hi = bien(kho, row)
    a, b = max(lo, c["tu"] - NOI), min(hi, c["den"] + NOI)
    info = do_video(Path(c["tep"]))
    w, h = 320, max(2, round(320 * info["h"] / info["w"] / 2) * 2)
    raw = chay([FFMPEG, "-v", "error", "-nostdin", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", c["tep"], "-an", "-vf", f"fps=30,scale={w}:{h}:flags=area,format=gray",
                "-f", "rawvideo", "-"], 300).stdout
    n = len(raw) // (w * h)
    need = round((c["den"] - c["tu"]) * 30)
    if n < need + 2 or need < 6:
        return c
    frames = np.frombuffer(raw[:n * w * h], np.uint8).reshape(n, h, w)
    sharp = np.array([cv2.Laplacian(f, cv2.CV_32F).var() for f in frames])
    jump = np.array([0.0] + [float(cv2.absdiff(x, y).mean()) for x, y in zip(frames, frames[1:])])
    cut = jump > max(18.0, 6 * float(np.median(jump)))

    def cham(s: int) -> float:
        if cut[s + 1:s + need].any():
            return -1.0
        part = sharp[s:s + need]
        return float(np.median(part) + part[:6].mean() * .5 + part[-6:].mean() * .5)
    now = min(max(0, round((c["tu"] - a) * 30)), n - need)
    score = {s: cham(s) for s in {now, *range(0, n - need + 1, 2)}}
    if c["tu"] < lo - .02 or c["den"] > hi + .05:
        score[now] = -1.0  # đoạn đang chọn lấn ra ngoài cú máy
    best = max(score, key=lambda s: (score[s], -abs(s - now)))
    if score[best] <= max(0.0, score[now]) * 1.10:
        return c
    start = round(a + best / 30, 3)
    return {**c, "tu": start, "den": round(start + c["den"] - c["tu"], 3), "doi_diem_vao": round(start - c["tu"], 2)}
