"""Dựng phần hình. Dòng thời gian được chia thành mảnh ngắn, mỗi mảnh gộp mọi lớp nằm trên nó rồi nhớ theo nội dung:
sửa một chữ trong phim dài chỉ phải dựng lại vài giây hình quanh chữ đó."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path

from .ban import CHUYEN, FPS, chinh, kieu_chu, moc, so_khung
from .chu import ve_chu, ve_lop_chu, ve_phu_de, vi_tri_phu_de
from .chung import FFMPEG, Loi, chay
from .quet import do as do_video
from .the import chuan, dung_the
from .web import dau_van, dung_trang

BAN = 4      # đổi cách dựng thì tăng số này để các mảnh cũ được làm lại
MANH = 90    # cảnh dài hơn 4 giây được chia thành mảnh 3 giây
_NVENC: bool | None = None
RGB = "scale=out_color_matrix=bt709:out_range=tv,"  # ảnh, chữ, nền màu là RGB: đổi đúng chuẩn màu của video, không thì lệch sắc


def nvenc() -> bool:
    global _NVENC
    if _NVENC is None:
        _NVENC = os.environ.get("CUTONCE_CPU") != "1" and chay(
            [FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=s=256x256:d=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"], 60).returncode == 0
    return _NVENC


def mau(hdr: str) -> str:
    """HDR (iPhone, DJI, máy ảnh) đổi về màu thường; bỏ qua bước này thì hình bạc hoặc lệch màu."""
    return f"zscale=tin={hdr}:min=bt2020nc:pin=bt2020:t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p," if hdr else ""


def loc_hinh(w: int, h: int, W: int, H: int, vua: str, truoc: str = "", vao: str = "[0:v]", ma: str = "") -> str:
    """phu = phủ kín, cắt mép; mo = giữ trọn hình trên nền mờ của chính nó; tu-dong = chỉ phủ kín khi mất dưới 30% hình."""
    keep = min((W / H) / (w / h), (w / h) / (W / H))
    if vua == "phu" or (vua != "mo" and keep >= 0.7):
        return f"{vao}{truoc}scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},setsar=1"
    # nền mờ làm ở 1/8 cỡ: nhìn như nhau mà nhanh hơn nhiều lần
    sw, sh = max(2, W // 8 // 2 * 2), max(2, H // 8 // 2 * 2)
    return (f"{vao}{truoc}split[a{ma}][b{ma}];[a{ma}]scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},boxblur=6:2,eq=brightness=-0.08,scale={W}:{H}[n{ma}];"
            f"[b{ma}]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos[t{ma}];[n{ma}][t{ma}]overlay=(W-w)/2:(H-h)/2,setsar=1")


def _trang_html(d: dict, size, frames: int, folder: Path) -> tuple[str, dict]:
    """Đoạn HTML: seek2mp4 dựng ra một tệp thô được nhớ lại, rồi đi tiếp như một clip thường."""
    page = Path(d["tep"])
    raw = folder / f"html-{dau_van(page)}-{size[0]}x{size[1]}-{frames}.mp4"
    if not raw.exists():
        part = raw.with_suffix(".tam.mp4")
        dung_trang(page, size, FPS, frames / FPS, part)
        os.replace(part, raw)
    return str(raw), do_video(raw)


class _Lenh:
    """Gom các đầu vào và các bước lọc của một mảnh. `dau` là dấu vết nội dung để nhớ kết quả."""

    def __init__(self, size, folder: Path, infos: dict):
        self.size, self.folder, self.infos = size, folder, infos
        self.vao: list = []
        self.buoc: list[str] = []
        self.dau: list = [BAN, *size]
        self.n = 0

    def tep(self, args: list, path, ident) -> str:
        self.vao += [*args, "-i", str(path)]
        self.dau.append([args, ident])
        self.n += 1
        return f"[{self.n - 1}:v]"

    def nguon(self, c: dict, giay: float, frames: int) -> tuple[str, str, dict]:
        """(nhãn, bước đưa về 30 hình/giây bắt đầu từ 0, cỡ hình). `giay` tính trong video nguồn."""
        secs = frames / FPS
        if c["nguon"][:1] == "m":
            self.vao += ["-f", "lavfi", "-i", f"color=c=0x{c['nguon'][2:8]}:s=64x64:r={FPS}:d={secs:.4f}"]
            self.dau.append(c["nguon"])
            self.n += 1
            return f"[{self.n - 1}:v]", RGB + "format=yuv420p,", {"w": self.size[0], "h": self.size[1]}
        info = self.infos[c["nguon"]]
        if info.get("anh"):
            return self.tep([], c["tep"], c["nguon"]), RGB + ("format=yuva420p," if str(c["tep"]).lower().endswith(".png") else "format=yuv420p,"), info
        toc = c.get("toc", 1)
        giay = min(giay, max(0.0, info["dur"] - .12))
        dau = min(.25, giay)  # đọc lùi một chút rồi bỏ: khung đầu mảnh đúng là khung đang hiện, không phải khung kế
        name = self.tep(["-ss", f"{giay - dau:.4f}", "-t", f"{secs * toc + dau + .6:.4f}"], c["tep"], c.get("video") or c["nguon"])
        return name, f"setpts=(PTS-{dau:.4f}/TB)/{toc:g},fps={FPS}:start_time=0,", info

    def xong(self, x: str, frames: int) -> str:
        """Đủ số khung dù nguồn hết sớm, hay chỉ có một ảnh."""
        return f"{x},tpad=stop=-1:stop_mode=clone,trim=end_frame={frames},setpts=N/{FPS}/TB,settb=1/{FPS}"


def _sac(c: dict) -> str:
    return f",eq=brightness={c.get('sang', 0):g}:contrast={c.get('tuong', 1):g}:saturation={c.get('bao', 1):g}" if {"sang", "tuong", "bao"} & c.keys() else ""


def _mo_dan(c: dict, off: int, total: int, alpha: bool) -> str:
    """Mờ vào, mờ ra tính theo cả clip dù mảnh này bắt đầu ở giữa clip."""
    a = ":alpha=1" if alpha else ""
    steps = [f"fade=t=in:st=0:d={c['vao']:g}{a}"] if c.get("vao") else []
    if c.get("ra"):
        steps.append(f"fade=t=out:st={max(0, total / FPS - c['ra']):.3f}:d={c['ra']:g}{a}")
    return f",setpts=PTS+{off / FPS:.5f}/TB,{','.join(steps)},setpts=PTS-{off / FPS:.5f}/TB" if steps else ""


def _canh(L: _Lenh, d: dict, off: int, frames: int, vua: str, ma: str) -> str:
    """Hình của một cảnh trên mạch chính, từ khung thứ `off` của nó. Trả nhãn đầu ra."""
    W, H = L.size
    total = so_khung(d)
    if d["loai"] == "html":
        raw, info = _trang_html(d, L.html, total, L.folder)
        L.infos["h:" + raw] = info
        d = {**d, "nguon": "h:" + raw, "tep": raw, "video": Path(raw).name, "tu": 0, "toc": 1}
    name, head, info = L.nguon(d, d["tu"] + off / FPS * d.get("toc", 1), frames)
    co = d.get("co", 1)
    w, h = round(W * co / 2) * 2, round(H * co / 2) * 2
    moved = co != 1 or d.get("x") or d.get("y") or d.get("xoay") or d.get("mo", 1) < 1
    x = L.xong(loc_hinh(info["w"], info["h"], w, h, d.get("vua") or vua, head + mau(info.get("hdr", "")), name, ma), frames) + _sac(d) + (",hflip" if d.get("lat") else "")
    if d.get("zoom"):
        p = f"(on+{off})/{total}" if d["zoom"] == "vao" else f"(1-(on+{off})/{total})"
        m = f"(1-1/(1+0.14*{p}))/2"
        x += f",perspective=x0='W*{m}':y0='H*{m}':x1='W-W*{m}':y1='H*{m}':x2='W*{m}':y2='H-H*{m}':x3='W-W*{m}':y3='H-H*{m}':interpolation=linear:sense=source:eval=frame"
    if moved:
        x += ",format=yuva420p" + (f",lutyuv=a=val*{d['mo']:g}" if d.get("mo", 1) < 1 else "")
        if d.get("xoay"):
            a = math.radians(d["xoay"])
            x += f",rotate={a:.5f}:ow=rotw({a:.5f}):oh=roth({a:.5f}):c=none"
        x += f"[lt{ma}];color=c=black:s={W}x{H}:r={FPS}:d={frames / FPS:.4f}[ld{ma}];[ld{ma}][lt{ma}]overlay=(W-w)/2+{d.get('x', 0) * W:.1f}:(H-h)/2+{d.get('y', 0) * H:.1f}:shortest=1"
    L.buoc.append(f"{x}{_mo_dan(d, off, total, False)},format=yuv420p,setsar=1,settb=1/{FPS}[{ma}]")
    return f"[{ma}]"


def _phu(L: _Lenh, nen: str, c: dict, off: int, tu: int, frames: int, total: int, ma: str) -> str:
    """Đè một lớp hình hay chữ lên `nen`: lớp bắt đầu ở khung `tu` của mảnh, đang ở khung thứ `off` của chính nó."""
    W, H = L.size
    if c["loai"] == "chu":
        style, words = kieu_chu(c), c["chu"].split()

        def anh(k):
            png = L.folder / f"lop-{hashlib.sha1(json.dumps([style, W, H, k]).encode()).hexdigest()[:16]}.png"
            if not png.exists():
                ve_lop_chu(style, L.size, png, k)
            return png
        if c.get("hieu") == "go" and len(words) > 1:
            step = min(.12, total / FPS * .6 / len(words))
            rows = [(anh(k), step) for k in range(1, len(words))] + [(anh(None), total / FPS)]
            body = "".join(f"file '{p.name}'\nduration {t:.3f}\n" for p, t in rows) + f"file '{rows[-1][0].name}'\n"
            txt = L.folder / f"lop-{hashlib.sha1(body.encode()).hexdigest()[:16]}.txt"
            txt.write_text(body, encoding="utf-8")
            name = L.tep(["-f", "concat", "-safe", "0"], txt, txt.name)
            x = f"{name}setpts=PTS-{off / FPS:.5f}/TB,fps={FPS}:start_time=0,{RGB}format=yuva420p"
        else:
            png = anh(None)
            x = L.tep([], png, png.name) + RGB + "format=yuva420p"
        if c.get("co", 1) != 1:
            x += f",scale=trunc(iw*{c['co']:g}/2)*2:-2:flags=lanczos"
    elif c["loai"] == "the":
        film, n = dung_the(chuan(c), L.size, c.get("co", 1), total, L.folder)
        x = f"{L.tep(['-ss', f'{min(off, n - 1) / FPS:.5f}'], film, film.name)}fps={FPS}:start_time=0,{RGB}format=yuva420p"
    else:
        name, head, info = L.nguon(c, c.get("tu", 0) + off / FPS * c.get("toc", 1), frames)
        x = f"{name}{head}{mau(info.get('hdr', ''))}"
        clear = str(c.get("tep", "")).lower().endswith(".png")
        if c["nguon"][:1] == "m":
            x += f"scale={round(W * c.get('co', 1) / 2) * 2}:{round(H * c.get('co', 1) / 2) * 2}"
        else:
            x += f"scale={round(W * c.get('co', 1) / 2) * 2}:{round(H * c.get('co', 1) / 2) * 2}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos"
        x += "" if clear else _sac(c)
    x = L.xong(x, frames) + ",format=yuva420p" + (",hflip" if c.get("lat") else "")
    if c.get("mo", 1) < 1:
        x += f",lutyuv=a=val*{c['mo']:g}"
    if c.get("xoay"):
        a = math.radians(c["xoay"])
        x += f",rotate={a:.5f}:ow=rotw({a:.5f}):oh=roth({a:.5f}):c=none"
    t = f"((t-{tu / FPS:.5f})+{off / FPS:.5f})"  # giây tính từ đầu lớp
    lift, fades = "", dict(c)
    if c.get("hieu") in ("mo", "truot", "phong"):
        fades["vao"] = max(c.get("vao", 0), .3)
    if c.get("hieu") == "truot":
        lift = f"+{.07 * H:.1f}*pow(max(0\\,1-{t}/0.4)\\,3)"
    if c.get("hieu") == "phong" and off < 12:
        p = f"max(0\\,1-(t+{off / FPS:.5f})/0.35)"
        x += f",scale=w='max(2\\,iw*(1-0.45*pow({p}\\,3)))':h='max(2\\,ih*(1-0.45*pow({p}\\,3)))':eval=frame"
    x += _mo_dan(fades, off, total, True) + f",setpts=PTS+{tu / FPS:.5f}/TB"
    L.buoc.append(f"{x}[p{ma}];{nen}[p{ma}]overlay=x='(W-w)/2+{c.get('x', 0) * W:.1f}':y='(H-h)/2+{c.get('y', 0) * H:.1f}{lift}':eof_action=pass:enable='gte(t,{(tu - .4) / FPS:.5f})*lt(t,{(tu + frames - .4) / FPS:.5f})',format=yuv420p[o{ma}]")
    return f"[o{ma}]"


def _dai_phu_de(phu: list, secs: float, size, folder: Path, kieu: dict) -> Path:
    """Phụ đề của một mảnh thành một dải ảnh nối nhau: chỉ thêm một lớp phủ dù có bao nhiêu cụm chữ."""
    def anh(line):
        png = folder / f"phu-{hashlib.sha1(json.dumps([line, *size, kieu]).encode()).hexdigest()[:16]}.png"
        if not png.exists():
            ve_phu_de(line, size, png, kieu)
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


def chia(lock: dict) -> list[tuple[int, int, int]]:
    """(cảnh thứ mấy, từ khung, số khung) của từng mảnh. Mảnh đầu luôn chứa trọn đoạn chuyển cảnh."""
    out = []
    for i, d in enumerate(lock["doan"]):
        n, at = so_khung(d), 0
        while at < n:
            k = n - at if n - at <= MANH * 4 // 3 else MANH
            out.append((i, at, k))
            at += k
    return out


def ma_hoa(thu: bool, cao: bool) -> list:
    if thu:
        return ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "24"]
    if nvenc():
        return ["-c:v", "h264_nvenc", "-preset", "p7" if cao else "p5", "-cq", "17" if cao else "20", "-b:v", "0"]
    return ["-c:v", "libx264", "-preset", "medium" if cao else "veryfast", "-crf", "16" if cao else "19"]


def dung_manh(lock: dict, starts: list[int], manh: tuple[int, int, int], subs: list, size, folder: Path, infos: dict, thu: bool, cao: bool) -> tuple[Path, bool]:
    i, off, frames = manh
    d, at = lock["doan"][i], starts[i] + off
    L = _Lenh(size, folder, dict(infos))
    L.html = (size[0] * 2, size[1] * 2) if thu else size  # xem thử vẫn dùng lại bản thô cỡ đủ, trang không phải viết hai cỡ
    vua = lock.get("vua", "tu-dong")
    nen = _canh(L, d, off, frames, vua, "c")
    c = d.get("chuyen")
    if c and i and off == 0:
        # cảnh trước chạy tiếp quá điểm cắt của nó trong lúc chuyển: độ dài phim không đổi, các lớp không phải dời
        prev = lock["doan"][i - 1]
        k = max(1, min(round(c["dai"] * FPS), frames - 1))
        old = _canh(L, prev if prev["loai"] != "html" else {**prev}, so_khung(prev) if prev["loai"] != "html" else so_khung(prev) - 1, k, vua, "q")
        L.buoc.append(f"{old}{nen}xfade=transition={CHUYEN[c['kieu']]}:duration={k / FPS:.5f}:offset=0,format=yuv420p,trim=end_frame={frames}[x]")
        nen = "[x]"
    here = [[round(max(a - at / FPS, 0), 3), round(min(b - at / FPS, frames / FPS), 3), s] for a, b, s in subs if a < (at + frames) / FPS - .02 and b > at / FPS + .02]
    ca_phim = starts[-1] + so_khung(lock["doan"][-1])
    over = [(x, max(a, at), min(a + n, at + frames), a, n) for t in reversed(lock.get("lop", [])) if not t.get("an") and t.get("loai") != "am" for x in t["clip"]
            for a, n in [(round(x["bat"] * FPS), max(1, ca_phim - round(x["bat"] * FPS) if x.get("het") else round(x["dai"] * FPS)))] if min(a + n, at + frames) > max(a, at) and (x["loai"] != "chu" or x["chu"].strip())]
    if thu and (over or here or d.get("chu")):
        # xem thử: hình nền nhớ riêng, nên sửa chữ hay lớp không phải mở lại video gốc
        base = _chay(L, nen, frames, i, d, folder, ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "18"], thu)[0]
        L = _Lenh(size, folder, L.infos)
        nen = L.tep([], base, base.name)
    if d.get("chu"):
        png = folder / f"chu-{hashlib.sha1(json.dumps([d['chu'], *size]).encode()).hexdigest()[:16]}.png"
        if not png.exists():
            ve_chu(d["chu"], size, png)
        L.buoc.append(f"{nen}{L.tep([], png, png.name)}overlay=0:0,format=yuv420p[k]")
        nen = "[k]"
    z = 0
    for x, lo, hi, a, n in over:
        nen = _phu(L, nen, x, lo - a, lo - at, hi - lo, n, str(z))
        z += 1
    if here:
        kieu = lock.get("kieu_phu") or {}
        txt = _dai_phu_de(here, frames / FPS, size, folder, kieu)
        L.buoc.append(f"{nen}{L.tep(['-f', 'concat', '-safe', '0'], txt, txt.name)}overlay=0:{vi_tri_phu_de(size, kieu)[0]},format=yuv420p[s]")
        nen = "[s]"
    return _chay(L, nen, frames, i, d, folder, ma_hoa(thu, cao), thu)


def _chay(L: _Lenh, nen: str, frames: int, i: int, d: dict, folder: Path, codec: list, thu: bool) -> tuple[Path, bool]:
    L.buoc.append(f"{nen}setsar=1,format=yuv420p[v]")
    graph = ";".join(L.buoc)
    if thu:
        graph = graph.replace("flags=lanczos", "flags=bilinear")
    key = hashlib.sha1(json.dumps([L.dau, graph, codec, frames]).encode()).hexdigest()[:16]
    out = folder / f"{key}.mp4"
    if out.exists():
        os.utime(out)  # vừa dùng: đừng dọn
        return out, False
    part = folder / f"{key}.tam.mp4"
    done = chay([FFMPEG, "-v", "error", "-y", "-nostdin", *L.vao, "-filter_complex", graph, "-map", "[v]", "-an", "-frames:v", frames, *codec, "-g", FPS, "-bf", "0" if thu else "2",
                 "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-video_track_timescale", 15360, part])
    if done.returncode or not part.exists():
        part.unlink(missing_ok=True)
        raise Loi(f"Cảnh {i + 1} ({Path(d.get('tep') or 'nền màu').name}) không dựng được: {done.stderr.decode('utf-8', 'replace').strip()[-240:]}")
    os.replace(part, out)
    return out, True


__all__ = ["chia", "chinh", "dung_manh", "loc_hinh", "mau", "moc", "nvenc"]
