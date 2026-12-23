"""Cài đặt chung của máy này: thư mục video, chế độ riêng tư, bộ nhận diện, mẫu; và tải FFmpeg giúp trên Windows."""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sys
import time
import zipfile
from pathlib import Path

from .chung import Loi, doc_json, ghi_json, thu_muc_du_lieu

# bản cố định, có mã kiểm: không chạy một tệp tải về mà không biết chắc nó là gì
FF_URL = "https://github.com/GyanD/codexffmpeg/releases/download/8.0/ffmpeg-8.0-essentials_build.zip"
FF_SHA = "647e467caf82b9fa200a562769b5ff4d736aaf725804ed2c64ea9752106fa569"
GOC = ("tren-trai", "tren-phai", "duoi-trai", "duoi-phai")


def doc() -> dict:
    path = thu_muc_du_lieu() / "cai-dat.json"
    return {"rieng_tu": False, "kin": [], "thu_muc": [], "viec": "", **(doc_json(path) if path.exists() else {})}


def ghi(**moi) -> dict:
    data = {**doc(), **moi}
    ghi_json(thu_muc_du_lieu() / "cai-dat.json", data)
    return data


def thu_muc_viec() -> Path:
    named = os.environ.get("CUTONCE_VIEC") or doc()["viec"]
    if named:
        return Path(named)
    films = Path.home() / "Videos"
    return (films if films.is_dir() else Path.home()) / "CutOnce"


def _trong(path: str, folder: str) -> bool:
    norm = lambda s: os.path.normcase(os.path.normpath(s))
    a, b = norm(path), norm(folder)
    return a == b or a.startswith(b.rstrip("\\/") + os.sep)


def la_kin(path: str, kin: list[str] | None = None) -> bool:
    """Video nằm trong thư mục kín: AI bên ngoài không được thấy ảnh, tên hay lời của nó."""
    return any(_trong(path, k) for k in (doc()["kin"] if kin is None else kin))


def loc_kho(kho, thu_muc: str = "", tu: str = "", den: str = "", bo_kin: bool = False) -> set[str] | None:
    """Mã những video được phép tìm; None là cả kho. Ngày là ngày sửa cuối của tệp, thường là ngày quay."""
    kin = doc()["kin"] if bo_kin else []
    if not (thu_muc or tu or den or kin):
        return None

    def moc(s: str, them: int) -> float | None:
        if not s:
            return None
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            raise Loi("Ngày cần viết theo kiểu 2026-12-31.")
        return time.mktime((int(s[:4]), int(s[5:7]), int(s[8:]) + them, 0, 0, 0, 0, 0, -1))
    a, b = moc(tu, 0), moc(den, 1)
    return {r["id"] for r in kho.db.execute("SELECT id,path,mtime FROM video WHERE status='xong'")
            if (not thu_muc or _trong(r["path"], thu_muc)) and (a is None or r["mtime"] >= a) and (b is None or r["mtime"] < b) and not la_kin(r["path"], kin)}


# --- bộ nhận diện ---
def nhan_dien() -> dict:
    path = thu_muc_du_lieu() / "nhan-dien" / "bo.json"
    data = doc_json(path) if path.exists() else {}
    return {"co": path.exists() or tep_logo() is not None, "nen": "#14171a", "mau": "#ffffff", "nhan": "#35c878", "phong": "", "goc": "tren-phai", "co_logo": .16, "chinh": "", "duoi": "", "nut": "", "phu": {}, **data,
            "logo": tep_logo() is not None}


def tep_logo() -> Path | None:
    return next((p for p in (thu_muc_du_lieu() / "nhan-dien" / f"logo{e}" for e in (".png", ".jpg")) if p.exists()), None)


def ghi_nhan_dien(x: dict) -> dict:
    old, mau = nhan_dien(), re.compile(r"#[0-9a-fA-F]{6}")
    out = {k: x[k] if isinstance(x.get(k), str) and mau.fullmatch(x[k]) else old[k] for k in ("nen", "mau", "nhan")}
    out.update({k: str(x.get(k, old[k]))[:200] for k in ("phong", "chinh", "duoi", "nut")}, goc=x["goc"] if x.get("goc") in GOC else old["goc"],
               co_logo=min(.6, max(.04, float(x.get("co_logo", old["co_logo"])))), phu=x["phu"] if isinstance(x.get("phu"), dict) else old["phu"])
    ghi_json(thu_muc_du_lieu() / "nhan-dien" / "bo.json", out)
    return nhan_dien()


def ghi_logo(data: bytes) -> dict:
    from PIL import Image, ImageOps
    try:
        with Image.open(io.BytesIO(data)) as raw:
            img = ImageOps.exif_transpose(raw).convert("RGBA")
    except (OSError, ValueError) as error:
        raise Loi("Không đọc được ảnh logo.") from error
    img.thumbnail((1200, 1200))
    folder = thu_muc_du_lieu() / "nhan-dien"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "logo.jpg").unlink(missing_ok=True)
    img.save(folder / "logo.png")
    return nhan_dien()


# --- nhật ký gửi AI: người dùng tự xem được máy đã gửi những gì ---
def ghi_gui(viec: str, buoc: str, tool: str, chu: int, anh: list[str]) -> None:
    path = thu_muc_du_lieu() / "da-gui.jsonl"
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"luc": time.strftime("%Y-%m-%d %H:%M"), "viec": viec, "buoc": buoc, "tool": tool, "chu": chu, "anh": len(anh)}, ensure_ascii=False) + "\n")


def da_gui(so: int = 30) -> list[dict]:
    path = thu_muc_du_lieu() / "da-gui.jsonl"
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()[-so:]][::-1]


# --- FFmpeg ---
def tai_ffmpeg(bao=print) -> Path:
    """Chỉ cho Windows. Đặt vào thư mục dữ liệu của CutOnce, không đụng PATH hay cần quyền quản trị."""
    if sys.platform != "win32":
        raise Loi("Tự cài FFmpeg bằng trình quản lý gói của máy, ví dụ: brew install ffmpeg, hoặc sudo apt install ffmpeg.")
    from urllib.request import urlopen
    out = thu_muc_du_lieu() / "ffmpeg"
    bao("Đang tải FFmpeg (khoảng 100 MB)")
    try:
        with urlopen(FF_URL, timeout=60) as web:
            data = web.read()
    except OSError as error:
        raise Loi(f"Không tải được FFmpeg: {error}. Kiểm tra mạng rồi thử lại.") from error
    if hashlib.sha256(data).hexdigest() != FF_SHA:
        raise Loi("Tệp FFmpeg tải về không đúng mã kiểm nên đã bỏ. Thử lại sau.")
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            if name.endswith(("/bin/ffmpeg.exe", "/bin/ffprobe.exe")):
                (out / Path(name).name).write_bytes(z.read(name))
    return out
