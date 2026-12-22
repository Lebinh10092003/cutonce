"""Trộn tiếng: tiếng gốc của cảnh, giọng đọc, nhạc và âm thanh trên các lớp. Tách hẳn khỏi phần hình, nên chỉnh to nhỏ không phải dựng lại hình."""
from __future__ import annotations

import hashlib
import json
import os
import wave
from pathlib import Path

import numpy as np

from .ban import FPS, dai, moc, tong
from .chung import FFMPEG, Loi, chay

HZ = 48000
NHUONG = .35        # nhạc hạ còn chừng này khi có người nói (cùng mức với VideoStudio)
DOC = 8 / FPS       # hạ và lên lại trong chừng này giây


def _nhanh(toc: float) -> str:
    """atempo chỉ nhận từ 0,5: chậm hơn thì nối nhiều nấc."""
    out = []
    while toc < .5:
        out.append("atempo=0.5")
        toc /= .5
    return "".join(f",{x}" for x in [*out, f"atempo={toc:.5f}"]) if out or abs(toc - 1) > 1e-6 else ""


def lay(tep: str, ma: str, tu: float, secs: float, toc: float, folder: Path, can: bool = False) -> np.ndarray:
    """Tiếng nổi hai kênh của một khúc nguồn, đã đổi tốc độ (giữ cao độ). `can`: cân lời nói về mức chuẩn. Nhớ theo nội dung."""
    key = hashlib.sha1(json.dumps([1, ma, round(tu, 3), round(secs, 3), round(toc, 4), can]).encode()).hexdigest()[:16]
    out = folder / f"am-{key}.pcm"
    if not out.exists():
        done = chay([FFMPEG, "-v", "error", "-nostdin", "-y", "-ss", f"{tu:.3f}", "-t", f"{secs * toc:.3f}", "-i", tep, "-map", "0:a:0", "-af",
                     f"aresample={HZ},aformat=channel_layouts=stereo{_nhanh(toc)}" + (f",loudnorm=I=-16:TP=-1.5:LRA=11,aresample={HZ}" if can else ""), "-f", "s16le", "-ac", "2", out.with_suffix(".tam")])
        if done.returncode:
            raise Loi(f"Không đọc được tiếng của {Path(tep).name}: " + done.stderr.decode("utf-8", "replace").strip()[-160:])
        os.replace(out.with_suffix(".tam"), out)
    return np.fromfile(out, "<i2").reshape(-1, 2).astype("float32") / 32768


def _bao(n: int, vao: float, ra: float) -> np.ndarray:
    """Đường to nhỏ ở hai đầu; luôn có 10 phần nghìn giây để chỗ cắt không nổ lụp bụp."""
    env = np.ones(n, "float32")
    for secs, back in ((max(vao, .01), False), (max(ra, .01), True)):
        k = min(n, round(secs * HZ))
        ramp = np.linspace(0, 1, k, endpoint=False, dtype="float32")
        if back:
            env[n - k:] = np.minimum(env[n - k:], ramp[::-1])
        else:
            env[:k] = np.minimum(env[:k], ramp)
    return env


def ha(n: int, noi: list[tuple[float, float]]) -> np.ndarray:
    """Hệ số của nhạc: 1 khi yên, NHUONG khi có người nói, dốc đều ở hai bên."""
    env, k = np.ones(n, "float32"), round(DOC * HZ)
    for a, b in noi:
        i, j = max(0, round(a * HZ)), min(n, round(b * HZ))
        env[i:j] = NHUONG
        lo, hi = max(0, i - k), min(n, j + k)
        env[lo:i] = np.minimum(env[lo:i], np.linspace(1, NHUONG, k, dtype="float32")[k - (i - lo):])
        env[j:hi] = np.minimum(env[j:hi], np.linspace(NHUONG, 1, k, dtype="float32")[:hi - j])
    return env


def tron_het(lock: dict, rows: list[dict], folder: Path, out: Path, them: list[tuple[Path, float, bool]] = ()) -> bool:
    """Trộn cả phim ra một tệp WAV. Trả False nếu không có tiếng nào. `them`: tệp ngoài (đường dẫn, độ to, lặp)."""
    total = tong(lock)
    n = round(total * HZ)
    mix, heard, speak = np.zeros((n, 2), "float32"), False, [(r["tu"], r["den"]) for r in rows]

    def dat(x, at, vol, vao=0.0, ra=0.0, duck=None):
        nonlocal heard
        a = round(at * HZ)
        x = x[:max(0, n - a)]
        if not len(x) or vol <= 0:
            return
        env = _bao(len(x), vao, ra) * vol
        if duck is not None:
            env = env * duck[a:a + len(x)]
        mix[a:a + len(x)] += x * env[:, None]
        heard = True
    for d, f0 in zip(lock["doan"], moc(lock)):
        if d["loai"] == "loi" and d.get("co_tieng", True) and d.get("to", 1) > 0:
            dat(lay(d["tep"], d["video"], d["tu"], dai(d), d.get("toc", 1), folder, can=True), f0 / FPS, d.get("to", 1), max(.06, d.get("vao", 0)), max(.1, d.get("ra", 0)))
            speak.append((f0 / FPS, f0 / FPS + dai(d)))
    for r in rows:
        dat(np.repeat(r["tieng"][:, None], 2, 1), r["tu"], 1.0)
    duck = None
    for t in lock.get("lop", []):
        if t.get("an"):
            continue
        for c in t["clip"]:
            if c["loai"] == "chu" or not c.get("tep") or (c["loai"] == "hinh" and not c.get("giu_tieng")):
                continue
            secs = total - c["bat"] if c.get("het") else min(c["dai"], total - c["bat"])
            if secs <= 0:
                continue
            x = lay(c["tep"], c["nguon"], c.get("tu", 0), 900 if c.get("lap") else secs, c.get("toc", 1), folder)
            if c.get("lap") and len(x) and len(x) < secs * HZ:
                x = np.tile(x, (int(np.ceil(secs * HZ / len(x))), 1))
            if c.get("nhuong") and duck is None:
                duck = ha(n, speak)
            dat(x[:round(secs * HZ)], c["bat"], c.get("to", 1), c.get("vao", 0), c.get("ra", 0), duck if c.get("nhuong") else None)
    for path, vol, loop in them:
        if not Path(path).exists():
            raise Loi(f"Không thấy {path}")
        x = lay(str(path), f"{path}|{Path(path).stat().st_mtime_ns}", 0, 900 if loop else total, 1, folder)
        if loop and len(x):
            x = np.tile(x, (int(np.ceil(n / len(x))), 1))
        dat(x, 0, vol, 0, 1.5 if loop else 0, ha(n, speak) if loop else None)
    peak = float(np.abs(mix).max()) if n else 0
    if peak > .98:
        mix *= .98 / peak
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(HZ)
        w.writeframes((mix * 32767).astype("<i2").tobytes())
    return heard


def song(tep: str) -> list[int]:
    """Hình sóng để vẽ trên dòng thời gian: 20 đỉnh mỗi giây, 0-100."""
    done = chay([FFMPEG, "-v", "error", "-nostdin", "-i", tep, "-map", "0:a:0", "-ac", "1", "-ar", "4000", "-f", "s16le", "-"], 600)
    x = np.abs(np.frombuffer(done.stdout[:len(done.stdout) // 2 * 2], "<i2").astype("float32"))
    k = len(x) // 200
    return (x[:k * 200].reshape(k, 200).max(1) / max(1.0, float(x.max())) * 100).astype(int).tolist() if k else []
