"""Dựng từ bản đã duyệt: hình theo từng mảnh được nhớ lại (hinh.py), tiếng trộn riêng (am.py), rồi ghép và tự kiểm."""
from __future__ import annotations

import hashlib
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from .am import tron_het
from .ban import cho_logo, FPS, KHO, moc, nang_cap, so_khung, tong
from .chung import FFMPEG, Loi, chay, doc_json, ghi_json
from .giong import lich, phu_de, phu_de_goc, viet_srt
from .hinh import chia, dung_manh, loc_hinh, mau, nvenc
from .quet import do as do_video
from .tam import ghep

__all__ = ["KHO", "FPS", "dung", "kiem", "loc_hinh", "mau"]


def ma_nguon(d: dict) -> str:
    """Mã ngắn của tệp nguồn; bản khoá viết từ dòng lệnh chưa có thì suy ra."""
    return d.get("nguon") or (f"c{d['canh']}" if d.get("canh") is not None else "h" + d["video"].rpartition("#")[0])


_DA_DO: dict[tuple, dict] = {}


def _do_nho(path: Path) -> dict:
    """Đo một tệp, nhớ tới khi tệp đổi: phim 200 cảnh mà lần sửa nào cũng hỏi lại 200 tệp thì mất hơn 10 giây."""
    at = path.stat()
    key = (str(path), at.st_mtime_ns, at.st_size)
    if key not in _DA_DO:
        _DA_DO[key] = do_anh(path) if path.suffix.lower() in (".png", ".jpg") else do_video(path)
    return _DA_DO[key]


def _do_nguon(lock: dict, goc: Path) -> dict:
    """Đo mỗi tệp nguồn một lần. Tệp trong thư mục việc được ghi bằng đường dẫn tương đối."""
    need, lost = {}, []
    for c in [*lock["doan"], *(c for t in lock["lop"] for c in t["clip"])]:
        if c["loai"] in ("html", "chu", "the") or str(c.get("nguon", ""))[:1] == "m" or not c.get("tep"):
            continue
        path = Path(c["tep"]) if Path(c["tep"]).is_absolute() else goc / c["tep"]
        c["tep"] = str(path)
        if not path.exists():
            lost.append(path.name)
        elif c["loai"] != "am":
            need[c["nguon"]] = path
    if lost:
        raise Loi("Không thấy tệp nguồn (đã chuyển chỗ? chạy lại cutonce nap): " + "; ".join(sorted(set(lost))[:5]))
    with ThreadPoolExecutor(8) as pool:
        infos = dict(zip(need, pool.map(_do_nho, need.values())))
    for d in lock["doan"]:
        if d["loai"] == "loi" and d["nguon"] in infos:
            d["co_tieng"] = infos[d["nguon"]]["audio"]
    return infos


def don(folder: Path, giu: int = 3_000_000_000) -> None:
    """Bộ nhớ các mảnh quá 3 GB thì bỏ những mảnh lâu không dùng nhất; cần lại thì tự dựng lại."""
    files = sorted(((f.stat().st_mtime, f.stat().st_size, f) for f in folder.iterdir() if f.is_file()), key=lambda x: x[0])
    over = sum(size for _, size, _ in files) - giu
    for at, size, f in files:
        if over <= 0 or at > time.time() - 900:
            break
        try:
            f.unlink()
            over -= size
        except OSError:
            pass


def do_anh(path: Path) -> dict:
    from PIL import Image
    with Image.open(path) as img:
        return {"w": img.width, "h": img.height, "dur": 3600.0, "fps": 30.0, "audio": False, "hdr": "", "anh": True}


def moi_phu_de(viec, lock: dict, rows: list[dict]) -> list[tuple[float, float, str]]:
    """Phụ đề của giọng đọc và của tiếng nói thật trong những cảnh giữ tiếng gốc. Hai bên không chồng lên nhau: có giọng đọc thì theo giọng đọc."""
    if not lock.get("phu_de", True):
        return []
    subs = phu_de(rows)
    if lock.get("phu_goc", True):
        for d, f0 in zip(lock["doan"], moc(lock)):
            if d["loai"] != "loi" or (d.get("doc") or "").strip():
                continue
            at, toc, end = f0 / FPS, d.get("toc", 1), f0 / FPS + so_khung(d) / FPS
            for a, b, s in phu_de_goc(viec.tu_loi(d)):
                a, b = max(at, at + (a - d["tu"]) / toc), min(end, at + (b - d["tu"]) / toc)
                if b - a > .08 and not any(r["tu"] < b and r["den"] > a for r in rows):
                    subs.append((round(a, 3), round(b, 3), s))
    return sorted(subs)


def dung(viec, giong: Path | None = None, nhac: Path | None = None, lufs: float = -12, luong: int = 0, thu: bool = False, ra: Path | None = None, cao: bool = False, khung: str | None = None) -> dict:
    if not viec.tep("duyet.json").exists():
        raise Loi(f"Chưa duyệt. Mở {viec.tep('bang-chon.html')} rồi chạy: cutonce duyet \"{viec.folder}\"")
    lock = nang_cap(doc_json(viec.tep("duyet.json")))
    khung_goc, lock["khung"] = KHO.get(lock["khung"]), khung or lock["khung"]
    size = KHO.get(lock["khung"])
    if not size or not lock["doan"]:
        raise Loi(f"khung phải là một trong {', '.join(KHO)}" if not size else "Không còn nhịp nào để dựng.")
    if thu:
        size = (size[0] // 2, size[1] // 2)
    for d in lock["doan"]:
        d["nguon"] = ma_nguon(d)
    infos = _do_nguon(lock, viec.folder)
    if khung and khung_goc:
        for c in (c for t in lock["lop"] if t["id"] == "nd-logo" for c in t["clip"]):   # khung khác thì logo phải về đúng góc của khung đó
            n, x, y = infos[c["nguon"]], c.get("x", 0), c.get("y", 0)
            cu = cho_logo(n["w"], n["h"], khung_goc, c.get("co", 1), x < 0, y < 0)
            if abs(cu[0] - x) < .02 and abs(cu[1] - y) < .02:
                c["x"], c["y"] = cho_logo(n["w"], n["h"], KHO[khung], c.get("co", 1), x < 0, y < 0)
    begun = time.time()
    folder = viec.tep("doan")
    folder.mkdir(exist_ok=True)
    total, starts = tong(lock), moc(lock)
    rows, silent = lich(viec.folder, lock) if not giong else ([], [])
    if silent and not thu:
        raise Loi(f"Nhịp {', '.join(map(str, silent))} có lời đọc nhưng chưa đọc thành tiếng. Chạy: cutonce doc \"{viec.folder}\"")
    subs = moi_phu_de(viec, lock, rows)
    wav = folder / f"tieng-{'thu' if thu else 'chinh'}.wav"
    # x264 tự dùng nhiều lõi: quá 2-4 mảnh một lúc chỉ tranh nhau
    with ThreadPoolExecutor(luong or (3 if nvenc() else min(4, max(2, (os.cpu_count() or 2) // 4)))) as pool:
        sound = pool.submit(tron_het, lock, rows, folder, wav, [*([(giong, 1.0, False)] if giong else []), *([(nhac, .12, True)] if nhac else [])])
        made = list(pool.map(lambda m: dung_manh(lock, starts, m, subs, size, folder, infos, thu, cao), chia(lock)))
        noisy = sound.result()
    # đường dẫn tương đối: không vướng dấu nháy hay chữ có dấu trong tên thư mục
    listing = folder / ("noi-thu.txt" if thu else "noi.txt")
    listing.write_text("".join(f"file '{p.name}'\n" for p, _ in made), encoding="utf-8")
    level = ["-af", f"loudnorm=I={lufs}:TP=-1.5:LRA=11,aresample=48000"] if noisy and not thu else []  # xem thử: bỏ bước cân tiếng cho nhanh
    sound_in, sound_out = [wav], [*level, "-c:a", "aac", "-b:a", "192k"]
    if thu:
        # tiếng không đổi thì dùng lại bản đã nén: phim dài đỡ vài giây mỗi lần sửa hình
        with open(wav, "rb") as f:
            aac = folder / f"tieng-{hashlib.file_digest(f, 'sha1').hexdigest()[:16] if hasattr(hashlib, 'file_digest') else hashlib.sha1(f.read()).hexdigest()[:16]}.m4a"
        if not aac.exists():
            done = chay([FFMPEG, "-v", "error", "-y", "-nostdin", "-i", wav, "-c:a", "aac", "-b:a", "128k", aac.with_suffix(".tam.m4a")])
            if done.returncode:
                raise Loi("Nén tiếng không được: " + done.stderr.decode("utf-8", "replace")[-200:])
            os.replace(aac.with_suffix(".tam.m4a"), aac)
        os.utime(aac)
        sound_in, sound_out = [aac], ["-c:a", "copy"]
    out = ra or viec.tep("ban-thu.mp4" if thu else "ban-dung.mp4")
    part = out.with_suffix(".tam.mp4")
    done = chay([FFMPEG, "-v", "error", "-y", "-nostdin", "-f", "concat", "-safe", "0", "-i", listing, "-i", *sound_in, "-map", "0:v", "-map", "1:a", "-c:v", "copy", *sound_out, "-t", f"{total:.4f}", "-movflags", "+faststart", part])
    if done.returncode:
        raise Loi("Ghép không được: " + done.stderr.decode("utf-8", "replace")[-300:])
    try:
        os.replace(part, out)
    except PermissionError as error:
        raise Loi(f"{out.name} đang mở ở chương trình khác. Đóng nó rồi dựng lại.") from error
    don(folder)
    if not thu:
        out.with_suffix(".srt").write_text(viet_srt(subs), encoding="utf-8") if subs else out.with_suffix(".srt").unlink(missing_ok=True)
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
    starts, at = [f / FPS for f in moc(lock)], total
    canh = lambda t: lock["doan"][max(i for i, s in enumerate(starts) if s <= t + 1e-3)]
    beat = lambda t: canh(t)["nhip"]
    co_y = lambda d: d["loai"] == "html" or d["nguon"][:1] == "m" or str(d.get("tep", "")).lower().endswith((".png", ".jpg"))  # nền màu, ảnh, thẻ chữ đứng yên là cố ý
    for m in re.finditer(r"black_start:([\d.]+) black_end:([\d.]+)", log):
        mid = canh((float(m[1]) + float(m[2])) / 2)
        if co_y(mid) or any((d.get("chuyen") or {}).get("kieu") == "den" or d.get("vao") or d.get("ra") for d in (canh(float(m[1])), canh(float(m[2])))):
            continue
        wrong.append(f"nhịp {beat(float(m[1]))}: màn đen {m[1]}-{m[2]} giây")
    for m in re.finditer(r"freeze_start: ([\d.]+)", log):
        if co_y(canh(float(m[1]))):
            continue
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
