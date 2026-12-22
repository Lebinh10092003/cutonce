"""Dựng từ bản đã duyệt. Mỗi đoạn là một tệp riêng được nhớ theo nội dung, nên đổi một cảnh chỉ phải mã hoá lại một đoạn."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from .chung import FFMPEG, Loi, chay, doc_json, ghi_json
from .quet import do as do_video
from .tam import ghep

KHO = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350)}
FPS = 30
BAN = 1  # đổi cách dựng thì tăng số này để các đoạn cũ được làm lại
_NVENC: bool | None = None


def nvenc() -> bool:
    global _NVENC
    if _NVENC is None:
        _NVENC = os.environ.get("CUTONCE_CPU") != "1" and chay(
            [FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=s=256x256:d=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"], 60).returncode == 0
    return _NVENC


def loc_hinh(w: int, h: int, W: int, H: int, vua: str) -> str:
    """phu = phủ kín, cắt mép; mo = giữ trọn hình trên nền mờ của chính nó; tu-dong = chỉ phủ kín khi mất dưới 30% hình."""
    keep = min((W / H) / (w / h), (w / h) / (W / H))
    if vua == "phu" or (vua != "mo" and keep >= 0.7):
        return f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},setsar=1"
    # nền mờ làm ở 1/8 cỡ: nhìn như nhau mà nhanh hơn nhiều lần
    sw, sh = W // 8 // 2 * 2, H // 8 // 2 * 2
    return (f"[0:v]split[a][b];[a]scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},boxblur=6:2,eq=brightness=-0.08,scale={W}:{H}[n];"
            f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos[t];[n][t]overlay=(W-w)/2:(H-h)/2,setsar=1")


def _doan(d: dict, info: dict, size, vua: str, folder: Path) -> tuple[Path, bool]:
    W, H = size
    frames = max(1, round((d["den"] - d["tu"]) * FPS))
    secs = frames / FPS
    sound = d["loai"] == "loi" and info["audio"]
    graph = loc_hinh(info["w"], info["h"], W, H, vua) + f",fps={FPS},tpad=stop_mode=clone:stop_duration=1,format=yuv420p[v];"
    graph += (f"[0:a]aresample=48000,aformat=channel_layouts=stereo,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,apad,atrim=0:{secs:.5f},"
              f"afade=t=in:d=0.06,afade=t=out:st={max(0, secs - .1):.3f}:d=0.1[a]" if sound else f"anullsrc=r=48000:cl=stereo,atrim=0:{secs:.5f}[a]")
    codec = (["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "20", "-b:v", "0"] if nvenc() else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19"])
    key = hashlib.sha1(json.dumps([BAN, d["video"], d["tu"], frames, graph, codec]).encode()).hexdigest()[:16]
    out = folder / f"{key}.mov"
    if out.exists():
        return out, False
    part = folder / f"{key}.tam.mov"
    done = chay([FFMPEG, "-v", "error", "-y", "-nostdin", "-ss", f"{d['tu']:.3f}", "-t", f"{secs + 1:.3f}", "-i", d["tep"], "-filter_complex", graph,
                 "-map", "[v]", "-map", "[a]", "-frames:v", frames, *codec, "-g", FPS, "-video_track_timescale", 15360, "-c:a", "pcm_s16le", part])
    if done.returncode or not part.exists():
        part.unlink(missing_ok=True)
        raise Loi(f"Nhịp {d['nhip']} ({Path(d['tep']).name}) không dựng được: {done.stderr.decode('utf-8', 'replace').strip()[-200:]}")
    os.replace(part, out)
    return out, True


def dung(viec, giong: Path | None = None, nhac: Path | None = None, lufs: float = -12, luong: int = 3) -> dict:
    if not viec.tep("duyet.json").exists():
        raise Loi(f"Chưa duyệt. Mở {viec.tep('bang-chon.html')} rồi chạy: cutonce duyet \"{viec.folder}\"")
    lock = doc_json(viec.tep("duyet.json"))
    size = KHO.get(lock["khung"])
    if not size or not lock["doan"]:
        raise Loi(f"khung phải là một trong {', '.join(KHO)}" if not size else "Không còn nhịp nào để dựng.")
    lost = [d["tep"] for d in lock["doan"] if not Path(d["tep"]).exists()]
    if lost:
        raise Loi("Không thấy video nguồn (đã chuyển chỗ? chạy lại cutonce nap): " + "; ".join(lost[:5]))
    begun = time.time()
    folder = viec.tep("doan")
    folder.mkdir(exist_ok=True)
    infos = {d["tep"]: do_video(Path(d["tep"])) for d in lock["doan"]}
    with ThreadPoolExecutor(luong if nvenc() else min(luong, max(1, (os.cpu_count() or 2) // 2))) as pool:
        made = list(pool.map(lambda d: _doan(d, infos[d["tep"]], size, lock["vua"], folder), lock["doan"]))
    # đường dẫn tương đối: không vướng dấu nháy hay chữ có dấu trong tên thư mục
    (folder / "noi.txt").write_text("".join(f"file '{p.name}'\n" for p, _ in made), encoding="utf-8")
    total = sum(max(1, round((d["den"] - d["tu"]) * FPS)) for d in lock["doan"]) / FPS
    inputs, mix = ["-f", "concat", "-safe", "0", "-i", str(folder / "noi.txt")], ["[0:a]anull[g]"]
    names = ["[g]"]
    for i, (file, vol, loop) in enumerate(((giong, 1.0, False), (nhac, 0.12, True))):
        if file:
            if not Path(file).exists():
                raise Loi(f"Không thấy {file}")
            inputs += [*(["-stream_loop", "-1"] if loop else []), "-i", str(file)]
            n = len(names)
            fade = f",afade=t=out:st={max(0, total - 1.5):.2f}:d=1.5" if loop else ""
            mix.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,volume={vol},apad,atrim=0:{total:.4f}{fade}[m{i}]")
            names.append(f"[m{i}]")
    noisy = giong or nhac or any(d["loai"] == "loi" and infos[d["tep"]]["audio"] for d in lock["doan"])
    level = f",loudnorm=I={lufs}:TP=-1.5:LRA=11,aresample=48000" if noisy else ""
    graph = ";".join(mix) + f";{''.join(names)}amix=inputs={len(names)}:normalize=0{level}[a]"
    out = viec.tep("ban-dung.mp4")
    part = viec.tep("ban-dung.tam.mp4")
    done = chay([FFMPEG, "-v", "error", "-y", "-nostdin", *inputs, "-filter_complex", graph, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                 "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.4f}", "-movflags", "+faststart", part])
    if done.returncode:
        raise Loi("Ghép không được: " + done.stderr.decode("utf-8", "replace")[-300:])
    os.replace(part, out)
    return {"tep": str(out), "lam_moi": sum(new for _, new in made), "dung_lai": sum(not new for _, new in made), "giay_video": round(total, 3),
            "giay_lam": round(time.time() - begun, 1), "loi": kiem(viec, lock, size, total, bool(noisy))}


def kiem(viec, lock: dict, size, total: float, noisy: bool) -> list[str]:
    """Kiểm bằng code những thứ đo được. Ra danh sách lỗi có chỗ sửa, và một tấm ảnh ghép giữa mỗi đoạn để người nhìn một lần."""
    out = viec.tep("ban-dung.mp4")
    info = do_video(out)
    wrong = []
    if (info["w"], info["h"]) != size:
        wrong.append(f"khổ {info['w']}x{info['h']}, cần {size[0]}x{size[1]}")
    if abs(info["dur"] - total) > 0.1:
        wrong.append(f"dài {info['dur']:.2f} giây, cần {total:.2f}")
    log = chay([FFMPEG, "-hide_banner", "-nostats", "-nostdin", "-i", out, "-vf", "scale=270:-2,blackdetect=d=0.15:pix_th=0.08,freezedetect=n=-60dB:d=1.5",
                "-af", "ebur128=peak=true", "-f", "null", "-"]).stderr.decode("utf-8", "replace")
    starts, at = [], 0.0
    for d in lock["doan"]:
        starts.append(at)
        at += max(1, round((d["den"] - d["tu"]) * FPS)) / FPS
    beat = lambda t: lock["doan"][max(i for i, s in enumerate(starts) if s <= t + 1e-3)]["nhip"]
    for m in re.finditer(r"black_start:([\d.]+) black_end:([\d.]+)", log):
        wrong.append(f"nhịp {beat(float(m[1]))}: màn đen {m[1]}-{m[2]} giây")
    for m in re.finditer(r"freeze_start: ([\d.]+)", log):
        wrong.append(f"nhịp {beat(float(m[1]))}: hình đứng từ giây {float(m[1]):.1f}")
    loud = re.findall(r"I:\s+(-?[\d.]+) LUFS", log)
    if noisy and loud and float(loud[-1]) < -30:
        wrong.append(f"tiếng quá nhỏ ({loud[-1]} LUFS)")
    cells = []
    for d, s, e in zip(lock["doan"], starts, [*starts[1:], at]):
        raw = chay([FFMPEG, "-v", "error", "-nostdin", "-ss", f"{(s + e) / 2:.3f}", "-i", out, "-frames:v", "1", "-vf", "scale=-2:480", "-f", "image2pipe", "-c:v", "mjpeg", "-"]).stdout
        cells.append((f"{d['nhip']}  {s:.1f}s", raw if raw else np.zeros((9, 16, 3), np.uint8)))
    ghep(cells, viec.tep("kiem.jpg"), cot=min(6, max(1, len(cells))))
    ghi_json(viec.tep("kiem.json"), {"loi": wrong, "giay": round(info["dur"], 3), "lufs": float(loud[-1]) if noisy and loud else None})
    return wrong
