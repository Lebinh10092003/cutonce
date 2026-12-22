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
from .chu import ve_chu, ve_phu_de, vi_tri_phu_de
from .giong import lich, phu_de, tron
from .tam import ghep
from .web import dau_van, dung_trang

KHO = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350)}
FPS = 30
BAN = 2  # đổi cách dựng thì tăng số này để các đoạn cũ được làm lại
_NVENC: bool | None = None


def nvenc() -> bool:
    global _NVENC
    if _NVENC is None:
        _NVENC = os.environ.get("CUTONCE_CPU") != "1" and chay(
            [FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=s=256x256:d=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"], 60).returncode == 0
    return _NVENC


def mau(hdr: str) -> str:
    """HDR (iPhone, DJI, máy ảnh) đổi về màu thường; bỏ qua bước này thì hình bạc hoặc lệch màu."""
    return f"zscale=tin={hdr}:min=bt2020nc:pin=bt2020:t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p," if hdr else ""


def loc_hinh(w: int, h: int, W: int, H: int, vua: str, truoc: str = "") -> str:
    """phu = phủ kín, cắt mép; mo = giữ trọn hình trên nền mờ của chính nó; tu-dong = chỉ phủ kín khi mất dưới 30% hình."""
    keep = min((W / H) / (w / h), (w / h) / (W / H))
    if vua == "phu" or (vua != "mo" and keep >= 0.7):
        return f"[0:v]{truoc}scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},setsar=1"
    # nền mờ làm ở 1/8 cỡ: nhìn như nhau mà nhanh hơn nhiều lần
    sw, sh = W // 8 // 2 * 2, H // 8 // 2 * 2
    return (f"[0:v]{truoc}split[a][b];[a]scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},boxblur=6:2,eq=brightness=-0.08,scale={W}:{H}[n];"
            f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos[t];[n][t]overlay=(W-w)/2:(H-h)/2,setsar=1")


def _trang_html(d: dict, size, frames: int, folder: Path) -> tuple[str, dict]:
    """Đoạn HTML: seek2mp4 dựng ra một tệp thô được nhớ lại, rồi đi tiếp như một clip thường."""
    page = Path(d["tep"])
    raw = folder / f"html-{dau_van(page)}-{size[0]}x{size[1]}-{frames}.mp4"
    if not raw.exists():
        part = raw.with_suffix(".tam.mp4")
        dung_trang(page, size, FPS, frames / FPS, part)
        os.replace(part, raw)
    return str(raw), do_video(raw)


def _doan(d: dict, info: dict | None, size, vua: str, folder: Path, thu: bool = False, phu: list | None = None) -> tuple[Path, bool]:
    W, H = size
    frames = max(1, round((d["den"] - d["tu"]) * FPS))
    secs = frames / FPS
    tep = d["tep"]
    if d["loai"] == "html":
        full = (size[0] * 2, size[1] * 2) if thu else size  # xem thử vẫn dùng lại bản thô cỡ đủ, trang không phải viết hai cỡ
        tep, info = _trang_html(d, full, frames, folder)
    sound = d["loai"] == "loi" and info["audio"]
    graph = loc_hinh(info["w"], info["h"], W, H, vua, mau(info.get("hdr", ""))) + f",fps={FPS},tpad=stop_mode=clone:stop_duration=1,format=yuv420p"
    text = []
    if d.get("chu"):
        png = folder / f"chu-{hashlib.sha1(json.dumps([d['chu'], W, H]).encode()).hexdigest()[:16]}.png"
        if not png.exists():
            ve_chu(d["chu"], (W, H), png)
        text = ["-i", png]
        graph += "[nen];[nen][1:v]overlay=0:0,format=yuv420p"
    if phu:
        text += ["-f", "concat", "-safe", "0", "-i", _dai_phu_de(phu, secs, size, folder)]
        graph += f"[nen2];[nen2][{2 if d.get('chu') else 1}:v]overlay=0:{vi_tri_phu_de(size)[0]},format=yuv420p"
    graph += "[v];"
    graph += (f"[0:a]aresample=48000,aformat=channel_layouts=stereo,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,apad,atrim=0:{secs:.5f},"
              f"afade=t=in:d=0.06,afade=t=out:st={max(0, secs - .1):.3f}:d=0.1[a]" if sound else f"anullsrc=r=48000:cl=stereo,atrim=0:{secs:.5f}[a]")
    codec = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "26"] if thu else (["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "20", "-b:v", "0"] if nvenc() else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19"])
    key = hashlib.sha1(json.dumps([BAN, d["video"], tep if d["loai"] == "html" else "", d["tu"], frames, graph, codec, d.get("chu", ""), phu or []]).encode()).hexdigest()[:16]
    out = folder / f"{key}.mov"
    if out.exists():
        return out, False
    part = folder / f"{key}.tam.mov"
    done = chay([FFMPEG, "-v", "error", "-y", "-nostdin", "-ss", f"{d['tu']:.3f}", "-t", f"{secs + 1:.3f}", "-i", tep, *text, "-filter_complex", graph,
                 "-map", "[v]", "-map", "[a]", "-frames:v", frames, *codec, "-g", FPS, "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-video_track_timescale", 15360, "-c:a", "pcm_s16le", part])
    if done.returncode or not part.exists():
        part.unlink(missing_ok=True)
        raise Loi(f"Nhịp {d['nhip']} ({Path(d['tep']).name}) không dựng được: {done.stderr.decode('utf-8', 'replace').strip()[-200:]}")
    os.replace(part, out)
    return out, True


def _dai_phu_de(phu: list, secs: float, size, folder: Path) -> Path:
    """Phụ đề của một đoạn thành một dải ảnh nối nhau: chỉ thêm một lớp phủ dù có bao nhiêu cụm chữ."""
    def anh(line):
        png = folder / f"phu-{hashlib.sha1(json.dumps([line, *size]).encode()).hexdigest()[:16]}.png"
        if not png.exists():
            ve_phu_de(line, size, png)
        return png.name
    rows, at = [], 0.0
    for a, b, line in phu:
        if a > at + .02:
            rows.append((anh(""), a - at))
        rows.append((anh(line), b - max(a, at)))
        at = b
    if at < secs:
        rows.append((anh(""), secs - at))
    body = "".join(f"file '{n}'\nduration {t:.3f}\n" for n, t in rows) + f"file '{rows[-1][0]}'\n"
    out = folder / f"phu-{hashlib.sha1(body.encode()).hexdigest()[:16]}.txt"
    out.write_text(body, encoding="utf-8")
    return out


def _chia_phu_de(lock: dict, subs: list) -> list[list]:
    """Phụ đề của cả video chia về từng đoạn, theo giây trong đoạn."""
    out, at = [], 0.0
    for d in lock["doan"]:
        secs = max(1, round((d["den"] - d["tu"]) * FPS)) / FPS
        out.append([[round(max(a - at, 0), 3), round(min(b - at, secs), 3), s] for a, b, s in subs if a < at + secs - .02 and b > at + .02])
        at += secs
    return out


def dung(viec, giong: Path | None = None, nhac: Path | None = None, lufs: float = -12, luong: int = 0, thu: bool = False, ra: Path | None = None) -> dict:
    if not viec.tep("duyet.json").exists():
        raise Loi(f"Chưa duyệt. Mở {viec.tep('bang-chon.html')} rồi chạy: cutonce duyet \"{viec.folder}\"")
    lock = doc_json(viec.tep("duyet.json"))
    size = KHO.get(lock["khung"])
    if not size or not lock["doan"]:
        raise Loi(f"khung phải là một trong {', '.join(KHO)}" if not size else "Không còn nhịp nào để dựng.")
    if thu:
        size = (size[0] // 2, size[1] // 2)
    lost = [d["tep"] for d in lock["doan"] if not Path(d["tep"]).exists()]
    if lost:
        raise Loi("Không thấy video nguồn (đã chuyển chỗ? chạy lại cutonce nap): " + "; ".join(lost[:5]))
    begun = time.time()
    folder = viec.tep("doan")
    folder.mkdir(exist_ok=True)
    total = sum(max(1, round((d["den"] - d["tu"]) * FPS)) for d in lock["doan"]) / FPS
    rows, silent = lich(viec.folder, lock) if not giong else ([], [])
    if silent and not thu:
        raise Loi(f"Nhịp {', '.join(map(str, silent))} có lời đọc nhưng chưa đọc thành tiếng. Chạy: cutonce doc \"{viec.folder}\"")
    if rows:
        giong = tron(rows, total, folder / f"loi-{'thu' if thu else 'chinh'}.wav")
    subs = _chia_phu_de(lock, phu_de(rows)) if rows and lock.get("phu_de", True) else [None] * len(lock["doan"])
    music = lock.get("nhac") or {}
    if not nhac and music.get("tep"):
        nhac = viec.tep(music["tep"])
    infos = {d["tep"]: None if d["loai"] == "html" else do_video(Path(d["tep"])) for d in lock["doan"]}
    # x264 tự dùng nhiều lõi: quá 2-4 đoạn một lúc chỉ tranh nhau
    with ThreadPoolExecutor(luong or (3 if nvenc() else min(4, max(2, (os.cpu_count() or 2) // 4)))) as pool:
        made = list(pool.map(lambda x: _doan(x[0], infos[x[0]["tep"]], size, lock["vua"], folder, thu, x[1]), zip(lock["doan"], subs)))
    # đường dẫn tương đối: không vướng dấu nháy hay chữ có dấu trong tên thư mục
    listing = folder / ("noi-thu.txt" if thu else "noi.txt")
    listing.write_text("".join(f"file '{p.name}'\n" for p, _ in made), encoding="utf-8")
    inputs, mix = ["-f", "concat", "-safe", "0", "-i", str(listing)], ["[0:a]anull[g]"]
    names = ["[g]"]
    for i, (file, vol, loop) in enumerate(((giong, 1.0, False), (nhac, float(music.get("to", 0.12)), True))):
        if file:
            if not Path(file).exists():
                raise Loi(f"Không thấy {file}")
            inputs += [*(["-stream_loop", "-1"] if loop else []), "-i", str(file)]
            n = len(names)
            fade = f",afade=t=out:st={max(0, total - 1.5):.2f}:d=1.5" if loop else ""
            mix.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,volume={vol},apad,atrim=0:{total:.4f}{fade}[m{i}]")
            names.append(f"[m{i}]")
    noisy = giong or nhac or any(d["loai"] == "loi" and infos[d["tep"]]["audio"] for d in lock["doan"])
    level = f",loudnorm=I={lufs}:TP=-1.5:LRA=11,aresample=48000" if noisy and not thu else ""  # xem thử: bỏ bước cân tiếng cho nhanh
    graph = ";".join(mix) + f";{''.join(names)}amix=inputs={len(names)}:normalize=0{level}[a]"
    out = ra or viec.tep("ban-thu.mp4" if thu else "ban-dung.mp4")
    part = out.with_suffix(".tam.mp4")
    done = chay([FFMPEG, "-v", "error", "-y", "-nostdin", *inputs, "-filter_complex", graph, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                 "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.4f}", "-movflags", "+faststart", part])
    if done.returncode:
        raise Loi("Ghép không được: " + done.stderr.decode("utf-8", "replace")[-300:])
    try:
        os.replace(part, out)
    except PermissionError as error:
        raise Loi(f"{out.name} đang mở ở chương trình khác. Đóng nó rồi dựng lại.") from error
    return {"tep": str(out), "lam_moi": sum(new for _, new in made), "dung_lai": sum(not new for _, new in made), "giay_video": round(total, 3),
            "giay_lam": round(time.time() - begun, 1), "loi": [] if ra else kiem(viec, out, lock, size, total, bool(noisy))}


def kiem(viec, out: Path, lock: dict, size, total: float, noisy: bool) -> list[str]:
    """Kiểm bằng code những thứ đo được. Ra danh sách lỗi có chỗ sửa, và một tấm ảnh ghép giữa mỗi đoạn để người nhìn một lần."""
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
        if lock["doan"][[d["nhip"] for d in lock["doan"]].index(beat(float(m[1])))]["loai"] == "html":
            continue  # thẻ chữ đứng yên là cố ý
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
