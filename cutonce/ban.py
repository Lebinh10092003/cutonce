"""Bản dựng: mạch chính (các cảnh nối liền nhau) và các lớp (hình, chữ, âm thanh đặt tự do trên dòng thời gian).
Tệp này giữ khuôn, giới hạn và phép tính thời gian; mọi phần khác hỏi ở đây, không tự tính lấy."""
from __future__ import annotations

import re

FPS = 30
KHO = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350)}
# tên: (mặc định, nhỏ nhất, lớn nhất). x, y tính theo phần của khung, 0 là giữa: đổi cỡ khung không phải chỉnh lại
SO = {"toc": (1.0, .1, 8.0), "co": (1.0, .05, 4.0), "x": (0.0, -2.0, 2.0), "y": (0.0, -2.0, 2.0), "xoay": (0.0, -180.0, 180.0), "mo": (1.0, 0.0, 1.0),
      "sang": (0.0, -.5, .5), "tuong": (1.0, .3, 2.0), "bao": (1.0, 0.0, 3.0), "to": (1.0, 0.0, 2.0), "vao": (0.0, 0.0, 10.0), "ra": (0.0, 0.0, 10.0)}
CHUYEN = {"mo": "fade", "den": "fadeblack", "trang": "fadewhite", "truot": "slideleft", "len": "slideup", "quet": "wipeleft", "tron": "circleopen", "phong": "zoomin", "nhoe": "hblur"}
HIEU = ("", "mo", "truot", "phong", "go")
CHU = {"cochu": (.075, .015, .4)}  # cỡ chữ theo cạnh ngắn của khung
MAU = re.compile(r"#[0-9a-fA-F]{6}")
MA = re.compile(r"[\w-]{1,32}")


def so_khung(d: dict) -> int:
    return max(1, round((d["den"] - d["tu"]) / d.get("toc", 1) * FPS))


def dai(d: dict) -> float:
    return so_khung(d) / FPS


def tong(lock: dict) -> float:
    return sum(so_khung(d) for d in lock["doan"]) / FPS


def moc(lock: dict) -> list[int]:
    """Khung bắt đầu của từng cảnh trên mạch chính."""
    out, at = [], 0
    for d in lock["doan"]:
        out.append(at)
        at += so_khung(d)
    return out


def so(x: dict, ten: str, bang=SO) -> float:
    base, lo, hi = bang[ten]
    value = float(x.get(ten, base))
    if value != value:
        raise ValueError(ten)
    return min(hi, max(lo, value))


def _mau(value, base: str) -> str:
    return value if isinstance(value, str) and MAU.fullmatch(value) else base


def chinh(x: dict) -> dict:
    """Các chỉnh sửa về hình và tiếng dùng chung cho cảnh và lớp; chỉ giữ những gì khác mặc định để tệp gọn và bộ nhớ đoạn khớp."""
    out = {k: round(so(x, k), 4) for k in SO if abs(so(x, k) - SO[k][0]) > 1e-6}
    if x.get("lat"):
        out["lat"] = True
    if x.get("zoom") in ("vao", "ra"):
        out["zoom"] = x["zoom"]
    if x.get("vua") in ("phu", "mo"):
        out["vua"] = x["vua"]
    return out


def chuyen(x: dict) -> dict | None:
    c = x.get("chuyen")
    if not isinstance(c, dict) or c.get("kieu") not in CHUYEN:
        return None
    return {"kieu": c["kieu"], "dai": round(min(2.0, max(.1, float(c.get("dai", .5)))), 3)}


def kieu_chu(x: dict) -> dict:
    return {"chu": str(x.get("chu", ""))[:600], "phong": str(x.get("phong", ""))[:80], "cochu": round(so(x, "cochu", CHU), 4), "mau": _mau(x.get("mau"), "#ffffff"),
            "vien": _mau(x.get("vien"), "") if x.get("vien") else "", "nen": _mau(x.get("nen"), "") if x.get("nen") else "",
            "canh": x["canh"] if x.get("canh") in ("trai", "phai") else "giua", "hieu": x["hieu"] if x.get("hieu") in HIEU else ""}


def ma(x: dict, da_co: set, dau: str) -> str:
    """Mã của trang gửi lên nếu dùng được, không thì đặt mã mới."""
    name = str(x.get("id", ""))
    if not MA.fullmatch(name) or name in da_co:
        n = len(da_co) + 1
        while (name := f"{dau}{n}") in da_co:
            n += 1
    da_co.add(name)
    return name


def nang_cap(lock: dict) -> dict:
    """Bản cũ (trước 0.5) có một tệp nhạc riêng và chưa có lớp nào."""
    lock.setdefault("lop", [])
    if music := lock.pop("nhac", None):
        lock["lop"].append({"id": "lop-nhac", "ten": "Nhạc nền", "loai": "am", "clip": [
            {"id": "nhac-nen", "loai": "am", "bat": 0, "dai": 0, "het": True, "lap": True, "nhuong": True, "tu": 0, "to": music.get("to", .12), "ra": 1.5,
             "nguon": "f" + music["tep"], "tep": music["tep"]}]})
    ids: set = set()
    for d in lock["doan"]:
        d["id"] = ma(d, ids, "d")
    return lock


def doi_lop(lock: dict, tai: float, them: float) -> None:
    """Mạch chính dài thêm `them` giây ở mốc `tai`: mọi lớp nằm sau mốc đó dời theo, nhạc nền tới hết phim thì không."""
    for t in lock["lop"]:
        for c in t["clip"]:
            if not c.get("het") and c["bat"] >= tai - 1e-3:
                c["bat"] = round(c["bat"] + them, 3)


def cho_logo(w: int, h: int, size: tuple[int, int], co: float, trai: bool, tren: bool) -> tuple[float, float]:
    """Tâm của logo khi nằm sát một góc, theo phần của khung."""
    W, H = size
    k, le = min(W / w, H / h) * co, .045 * min(W, H)
    x, y = .5 - w * k / W / 2 - le / W, .5 - h * k / H / 2 - le / H
    return round(-x if trai else x, 4), round(-y if tren else y, 4)
