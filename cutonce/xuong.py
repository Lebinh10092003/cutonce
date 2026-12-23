"""Xưởng: bàn chỉnh sửa trong trình duyệt. Một máy chủ nhỏ bằng thư viện chuẩn của Python, chỉ nghe trên máy này, và một trang HTML.
Trang chỉ gửi thứ tự và số giây; tệp nguồn nào được mở là do máy chủ tra trong kho, trang không tự nêu được đường dẫn."""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import shutil
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from .ai import hoi
from .chung import FFMPEG, FFPROBE, Loi, chay, doc_json, ghi_json
from .am import song
from .ban import cho_logo, CHUYEN, FPS, KHO, chinh, chuyen, dai, doi_lop, kieu_chu, ma, moc, nang_cap, so
from .chu import ds_phong, ve_lop_chu
from .dung import do_anh, dung, ma_nguon
from .giong import MAC_DINH, MAY, cai, doc_het, doc_srt, lich, python_giong
from . import caidat, the
from .kho import Kho
from .quet import do as do_video
from .tim import CO_THAT, bien, tim_hinh, tim_loi
from .viec import Viec

NHAC = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
ANH = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
PHIM = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi"}
TO_NHAT = 8_000_000_000
KIEU = {".mp4": "video/mp4", ".jpg": "image/jpeg", ".html": "text/html; charset=utf-8", ".json": "application/json; charset=utf-8"}
CHUOI, SO_ = {"type": "string"}, {"type": "number"}
KHUON_SUA = {"type": "object", "required": ["noi", "doan", "lop"], "properties": {
    "noi": CHUOI,
    "doan": {"type": "array", "items": {"type": "object", "required": ["goc", "giay", "chu", "doc"], "properties": {
        "goc": {"type": "integer"}, "giay": SO_, "toc": SO_, "chuyen": CHUOI, "chu": CHUOI, "doc": CHUOI, "tim": {"type": "array", "items": CHUOI}}}},
    "lop": {"type": "array", "items": {"type": "object", "required": ["viec"], "properties": {
        "viec": {"type": "string", "enum": ["them", "sua", "xoa"]}, "id": CHUOI, "canh": {"type": "integer"}, "lech": SO_, "dai": SO_, "the": CHUOI, "chu": CHUOI,
        "vi_tri": {"type": "string", "enum": ["tren", "giua", "duoi"]}, "o": {"type": "array", "items": {"type": "object", "required": ["k", "v"], "properties": {"k": CHUOI, "v": CHUOI}}}}}}}}


class Xuong:
    def __init__(self, folder: Path, mat=None, may=None, bao=print, kho=None, khoa_kho=None, tai=None):
        """`kho`, `khoa_kho`: trang chủ mở nhiều video cùng lúc thì các xưởng dùng chung một kho trong bộ nhớ."""
        self.kho = kho or Kho()
        self.mat, self.may, self.tai = mat, may or MAY, tai
        self.viec = Viec(self.kho, Path(folder), mat, bao=self._tin)
        self.khoa_kho, self.khoa_dung, self.khoa_viec = khoa_kho or threading.RLock(), threading.Lock(), threading.Lock()
        self.tin, self.ban, self.chu = "", 0, ""
        self.nguon: dict[str, dict] = {}
        self.song: dict[str, list[int]] = {}
        self.anh_nho: dict[str, bytes] = {}
        self._mo()

    def _tin(self, text):
        self.tin = str(text)

    def _mo(self):
        if not self.viec.tep("duyet.json").exists() and self.viec.tep("chon.json").exists():
            empty = {p["nhip"]: "bo" for p in doc_json(self.viec.tep("chon.json"))["chon"] if not p["chinh"]}
            self.viec.duyet(empty)
        if self.viec.tep("duyet.json").exists():
            for d in self.khoa()["doan"]:
                self._nho(d)

    def khoa(self) -> dict:
        path = self.viec.tep("duyet.json")
        lock = nang_cap(doc_json(path) if path.exists() else {"khung": "9:16", "vua": "tu-dong", "doan": []})
        for d in lock["doan"]:
            d["nguon"] = ma_nguon(d)
        return lock

    # --- nguồn: mã mà trang được dùng -> tệp thật. c12 = cảnh trong kho, f... = tệp riêng của việc này, m#rrggbb = nền màu, h... = trang HTML ---
    def _nho(self, d: dict) -> dict:
        key = ma_nguon(d)
        if key not in self.nguon:
            if key[:1] in "fm":
                return self._tim_nguon(key)
            row = self.kho.canh([d["canh"]]).get(d["canh"]) if d.get("canh") is not None else None
            lo, hi = bien(self.kho, row) if row is not None else (0, 60)
            self.nguon[key] = {"canh": d.get("canh"), "video": d["video"], "tep": d["tep"], "ma": d.get("ma", ""), "html": d["loai"] == "html", "lo": lo, "hi": hi,
                               "dai": row["dur"] if row is not None else 60, "tieng": bool(row["audio"]) if row is not None else False,
                               "w": row["w"] if row is not None else 9, "h": row["h"] if row is not None else 16, "kieu": "hinh"}
        return self.nguon[key]

    def _tim_nguon(self, key: str) -> dict:
        if key in self.nguon:
            return self.nguon[key]
        if re.fullmatch(r"m#[0-9a-fA-F]{6}", key):
            W, H = KHO[self.khoa()["khung"]]
            return {"canh": None, "video": key, "tep": "", "ma": "", "html": False, "lo": 0, "hi": 3600, "dai": 3600, "tieng": False, "w": W, "h": H, "kieu": "mau"}
        if re.fullmatch(r"c\d{1,12}", key):
            row = self.kho.canh([int(key[1:])]).get(int(key[1:]))
            if row is None:
                raise Loi("Cảnh này không còn trong kho.")
            return self._nho({"canh": row["id"], "video": row["video"], "tep": row["path"], "loai": "hinh"})
        m = re.fullmatch(r"f(tep|nhac)/([^/\\]+)", key)
        path = self.viec.tep(m[1]) / m[2] if m else None
        if path is None or m[2].startswith(".") or not path.is_file():
            raise Loi("Không thấy tệp này trong việc. Thêm lại tệp rồi thử tiếp.")
        ext = path.suffix.lower()
        if ext in NHAC:
            info = {"w": 1, "h": 1, "audio": True, "dur": _dai_tieng(path)}
        else:
            info = do_anh(path) if ext in (".png", ".jpg") else do_video(path)
        self.nguon[key] = {"canh": None, "video": f"{key}|{path.stat().st_mtime_ns}", "tep": f"{m[1]}/{m[2]}", "ma": "", "html": False, "lo": 0, "hi": info["dur"], "dai": info["dur"],
                           "tieng": bool(info["audio"]), "w": info["w"], "h": info["h"], "kieu": "am" if ext in NHAC else "anh" if info.get("anh") else "hinh"}
        return self.nguon[key]

    def _ve_trang(self, key: str, n: dict) -> dict:
        ten = "Nền màu" if n["kieu"] == "mau" else Path(n["tep"]).name
        return {"nguon": key, "ten": ten, "html": n["html"], "lo": n["lo"], "hi": n["hi"], "dai_nguon": n["dai"], "co_tieng": n["tieng"], "kieu": n["kieu"], "vang": bool(n["tep"]) and not self._duong(n["tep"]).exists()}

    def _duong(self, tep: str) -> Path:
        return Path(tep) if Path(tep).is_absolute() else self.viec.tep(tep)

    # --- trạng thái gửi cho trang ---
    def trang_thai(self) -> dict:
        with self.khoa_kho:
            lock = self.khoa()
            size = W, H = KHO[lock["khung"]]
            rows, lost = lich(self.viec.folder, lock)
            late = {r["nhip"]: r for r in rows}
            out, layers = [], []
            for d in lock["doan"]:
                key, r = ma_nguon(d), late.get(d["nhip"])
                out.append({**self._ve_trang(key, self._nho(d)), **chinh(d), "id": d["id"], "tu": d["tu"], "den": d["den"], "chu": d.get("chu", ""), "doc": d.get("doc", ""), "giu_tieng": d["loai"] == "loi",
                            "ly_do": d.get("ly_do", ""), "chuyen": d.get("chuyen"), "doc_dai": round(r["den"] - r["tu"], 2) if r else None, "tran": bool(r and r["tran"]), "chua_doc": d["nhip"] in lost})
            for t in lock["lop"]:
                clips = []
                for c in t["clip"]:
                    if c["loai"] == "the":
                        w, h = the.co_the(the.chuan(c), size)
                        clips.append({**c, "ten": the.MUC[c["the"]]["ten"], "kho": [round(w / W, 4), round(h / H, 4)]})
                        continue
                    if c["loai"] == "chu":
                        w, h = ve_lop_chu(kieu_chu(c), size, None)
                        clips.append({**c, "ten": c["chu"], "kho": [round(w / W, 4), round(h / H, 4)]})
                        continue
                    n = self._tim_nguon(c["nguon"])
                    k = min(W / n["w"], H / n["h"])
                    clips.append({**c, **self._ve_trang(c["nguon"], n), "kho": [round(n["w"] * k / W, 4), round(n["h"] * k / H, 4)]})
                    clips[-1].pop("tep", None)
                layers.append({"id": t["id"], "ten": t["ten"], "loai": t["loai"], "an": bool(t.get("an")), "khoa": bool(t.get("khoa")), "clip": clips})
            plan = self.viec.tep("dan-y.json")
            mine = [f for name in ("tep", "nhac") if self.viec.tep(name).is_dir() for f in sorted(self.viec.tep(name).iterdir()) if f.suffix.lower() in NHAC | PHIM | {".png", ".jpg"} and f.name[:1] != "."]
            return {"dua_tren": self.ban, "ten": (doc_json(plan).get("tieu_de") if plan.exists() else "") or self.viec.ten, "khung": lock["khung"], "kho_khung": [W, H], "vua": lock.get("vua", "tu-dong"), "doan": out, "lop": layers,
                    "giong": lock.get("giong") or MAC_DINH, "phu_de": lock.get("phu_de", True), "phu_goc": lock.get("phu_goc", True), "kieu_phu": lock.get("kieu_phu") or {}, "nhan_dien": caidat.nhan_dien()["co"], "rieng_tu": caidat.doc()["rieng_tu"], "co_giong": bool(python_giong()) or self.may is not MAY,
                    "phong": list(ds_phong()), "the": the.cho_trang(), "tro_chuyen": self.tro_chuyen(), "tep_rieng": [{"nguon": f"f{f.parent.name}/{f.name}", "ten": f.name, "kieu": "am" if f.suffix.lower() in NHAC else "anh" if f.suffix.lower() in ANH else "hinh"} for f in mine],
                    "kho": self.kho.dem(), "co_ban": self.viec.tep("ban-dung.mp4").exists()}

    def luu(self, data: dict) -> dict:
        """Nhận bản của trang, kiểm từng số rồi ghi. Không tin bất cứ thứ gì ngoài mã nguồn và các con số."""
        if data.get("khung") not in KHO or data.get("vua") not in ("tu-dong", "phu", "mo") or not isinstance(data.get("doan"), list) or len(data["doan"]) > 1000 or not isinstance(data.get("lop", []), list) or len(data.get("lop", [])) > 40:
            raise Loi("Bản gửi lên không đúng khuôn.")
        tab = str(data.get("cua_so", ""))[:40]
        if tab and self.chu and self.chu != tab and data.get("dua_tren") != self.ban:
            raise Loi("Video này vừa được sửa ở một cửa sổ khác. Tải lại trang (F5) để lấy bản mới nhất rồi sửa tiếp.")
        self.chu = tab or self.chu
        doan, layers, ids = [], [], set()
        with self.khoa_kho:
            for i, x in enumerate(data["doan"], 1):
                key = str(x["nguon"])
                n = self._tim_nguon(key)
                if n["kieu"] == "am":
                    raise Loi("Tệp âm thanh không nằm được trên mạch chính. Đặt nó ở lớp âm thanh.")
                tu, den = float(x["tu"]), float(x["den"])
                tu = min(max(0.0, tu), max(0.0, n["dai"] - .2))
                den = min(max(tu + .1, den), n["dai"])
                if not den - tu >= .05:
                    raise Loi(f"Cảnh {i} quá ngắn.")
                keep = bool(x.get("giu_tieng")) and n["tieng"]
                d = {"id": ma(x, ids, "d"), "nhip": i, "loai": "html" if n["html"] else "loi" if keep else "hinh", "ly_do": str(x.get("ly_do", ""))[:200], "chu": str(x.get("chu", "")).strip()[:200],
                     "doc": str(x.get("doc", "")).strip()[:1200], "doi_diem_vao": 0, "ma": n["ma"] or f"{i}", "canh": n["canh"], "video": n["video"], "tep": n["tep"], "nguon": key,
                     "tu": round(tu, 3), "den": round(den, 3), "loi": self.kho.loi_trong(n["video"], tu, den)[:160] if n["canh"] is not None else "", **chinh(x)}
                if n["html"]:
                    d.pop("toc", None)
                if (c := chuyen(x)) and i > 1:
                    d["chuyen"] = {**c, "dai": round(min(c["dai"], dai(d) * .8), 3)}
                doan.append(d)
            for t in data.get("lop", []):
                kind, clips = "am" if t.get("loai") == "am" else "hinh", []
                for x in list(t.get("clip", []))[:1000]:
                    c = {"id": ma(x, ids, "l"), "bat": round(min(7200.0, max(0.0, float(x["bat"]))), 3), "dai": round(min(3600.0, max(0.1, float(x["dai"]))), 3), **chinh(x)}
                    if x.get("loai") == "chu":
                        if kind == "am":
                            raise Loi("Chữ không đặt được trên lớp âm thanh.")
                        clips.append({**c, "loai": "chu", **kieu_chu(x)})
                        continue
                    if x.get("loai") == "the":
                        if kind == "am":
                            raise Loi("Thẻ không đặt được trên lớp âm thanh.")
                        clips.append({**c, "loai": "the", **the.chuan(x)})
                        continue
                    key = str(x["nguon"])
                    n = self._tim_nguon(key)
                    if (kind == "am") != (n["kieu"] == "am") and not (kind == "am" and n["tieng"]):
                        raise Loi("Tệp này không hợp với lớp đang đặt.")
                    c.update(loai="am" if kind == "am" else "hinh", nguon=key, video=n["video"], tep=n["tep"], tu=round(min(max(0.0, float(x.get("tu", 0))), max(0.0, n["dai"] - .1)), 3))
                    if x.get("hieu") in ("mo", "truot", "phong"):
                        c["hieu"] = x["hieu"]
                    for flag in ("het", "lap", "nhuong"):
                        if x.get(flag) and kind == "am":
                            c[flag] = True
                    if x.get("het") and n["kieu"] in ("anh", "mau"):
                        c["het"] = True
                    if x.get("giu_tieng") and n["tieng"]:
                        c["giu_tieng"] = True
                    if not c.get("lap") and n["kieu"] not in ("anh", "mau"):
                        c["dai"] = round(max(.1, min(c["dai"], (n["dai"] - c["tu"]) / c.get("toc", 1))), 3)
                    clips.append(c)
                layers.append({"id": ma(t, ids, "t"), "ten": str(t.get("ten") or "Lớp")[:40], "loai": kind, **({"an": True} if t.get("an") else {}), **({"khoa": True} if t.get("khoa") else {}), "clip": clips})
            k = data.get("kieu_phu") if isinstance(data.get("kieu_phu"), dict) else {}
            style = {"co": round(so(k, "co", {"co": (1, .5, 2.5)}), 3), "cao": round(so(k, "cao", {"cao": (.78, .05, .95)}), 3), "mau": kieu_chu(k)["mau"], "phong": str(k.get("phong", ""))[:80]} if k else {}
            self._chup()
            self.viec.ghi_khoa({"khung": data["khung"], "vua": data["vua"], "giong": str(data.get("giong") or MAC_DINH)[:60], "phu_de": bool(data.get("phu_de", True)), "phu_goc": bool(data.get("phu_goc", True)), "kieu_phu": style, "lop": layers, "doan": doan})
        self.ban += 1
        return self.trang_thai()

    def xem_thu(self) -> dict:
        """Dựng bản xem thử của lần sửa mới nhất. Đang dựng mà có lần sửa mới hơn chờ sau thì lần cũ tự nhường."""
        mine = self.ban
        with self.khoa_dung:
            if mine != self.ban:
                return {"cu": True}
            if not self.khoa()["doan"]:
                return {"tep": None}
            folder = self.viec.tep("doan")
            folder.mkdir(exist_ok=True)
            # mỗi bản một tên: trên Windows không ghi đè được tệp mà trình duyệt đang phát
            out = folder / f"xem-{time.time_ns():x}.mp4"
            done = dung(self.viec, thu=True, ra=out)
            for f in sorted(folder.glob("xem-*.mp4"))[:-3]:
                try:
                    f.unlink()
                except OSError:
                    pass
            return {"tep": f"/tep/{out.name}", "giay": done["giay_video"], "giay_lam": done["giay_lam"], "lam_moi": done["lam_moi"]}

    def tim(self, text: str, secs: float, spoken: bool, thu_muc: str = "", tu: str = "", den: str = "") -> dict:
        if not text.strip():
            raise Loi("Gõ câu tả cảnh cần tìm.")
        with self.khoa_kho:
            loc = caidat.loc_kho(self.kho, thu_muc, tu, den)
            if loc is not None and not loc:
                return {"canh": [], "kho_thieu": False}
            found = tim_loi(self.kho, text, secs, 18, loc=loc) if spoken else tim_hinh(self.kho, self._mat(), [text], secs, 18, loc=loc)
            for c in found:
                self._nho({**c, "loai": "hinh"})
        weak = not spoken and bool(found) and max(c["tho"] for c in found) < CO_THAT
        return {"canh": [{"nguon": f"c{c['canh']}", "tu": c["tu"], "den": c["den"], "ten": Path(c["tep"]).name, "loi": c["loi"][:120], "vang": not Path(c["tep"]).exists()} for c in found], "kho_thieu": weak}

    def thu_muc(self) -> dict:
        count: dict[str, int] = {}
        with self.khoa_kho:
            for r in self.kho.db.execute("SELECT path FROM video WHERE status='xong'"):
                for up in list(Path(r["path"]).parents)[:3]:   # cả thư mục cha gần: chọn "2026" là gồm mọi buổi trong đó
                    count[str(up)] = count.get(str(up), 0) + 1
        return {"thu_muc": [{"duong": k, "so": v} for k, v in sorted(count.items()) if len(Path(k).parts) > 1][:500]}

    # --- lời nói thật trong clip ---
    def _tep_loi(self, n: dict) -> Path:
        return self.viec.tep(n["tep"] + ".loi.json")

    def loi(self, key: str) -> dict:
        """Từng câu, từng chữ người ta nói trong tệp nguồn này."""
        with self.khoa_kho:
            n = self._tim_nguon(key)
            if n["canh"] is not None:
                done = self.kho.db.execute("SELECT speech FROM video WHERE id=?", (n["video"],)).fetchone()
                return {"da_chep": bool(done and done["speech"]), "cau": self.kho.cau(n["video"])}
            path = self._tep_loi(n) if n["tep"] else None
            return {"da_chep": bool(path and path.exists()), "cau": doc_json(path) if path and path.exists() else []}

    def chep(self, key: str) -> dict:
        with self.khoa_viec:
            n = self._tim_nguon(key)
            if not n["tieng"]:
                raise Loi("Clip này không có tiếng.")
            self._tin("Đang nghe và chép lời (lần đầu phải tải mô hình)")
            if self.tai is None:
                from .nghe import Tai
                self.tai = Tai()
            found = self.tai.chep(self._duong(n["tep"]), "vi")
            with self.khoa_kho:
                if n["canh"] is not None:
                    self.kho.ghi_loi(n["video"], found)
                else:
                    from .kho import chia_tu
                    ghi_json(self._tep_loi(n), [{"id": i, "t0": f[0], "t1": f[1], "tu": f[3] if len(f) > 3 else chia_tu(*f[:3])} for i, f in enumerate(found)])
            self.ban += 1
            return self.loi(key)

    def sua_loi(self, key: str, cau: int, vi_tri: int, chu: str) -> dict:
        """Sửa một chữ máy nghe nhầm. Mốc giây giữ nguyên; để trống là bỏ chữ đó khỏi phụ đề, tiếng vẫn còn."""
        chu = " ".join(chu.split())[:60]
        with self.khoa_kho:
            n, rows = self._tim_nguon(key), self.loi(key)["cau"]
            row = next((r for r in rows if r["id"] == cau), None)
            if row is None or not 0 <= vi_tri < len(row["tu"]):
                raise Loi("Không thấy chữ này nữa. Mở lại cảnh rồi thử tiếp.")
            row["tu"][vi_tri][2] = chu
            if n["canh"] is not None:
                self.kho.sua_cau(cau, row["tu"])
            else:
                ghi_json(self._tep_loi(n), rows)
        self.ban += 1
        return self.loi(key)

    # --- bộ nhận diện, mẫu, lịch sử ---
    def ap_nhan_dien(self) -> dict:
        """Màu, phông, kiểu phụ đề, logo ở góc và màn kết của bộ nhận diện vào video này. Làm lại lần nữa không bị chồng."""
        b = caidat.nhan_dien()
        if not b["co"]:
            raise Loi("Chưa có bộ nhận diện. Đặt ở trang chủ, hoặc bấm Lưu thành bộ nhận diện từ một video ưng ý.")
        with self.khoa_kho:
            lock = self.khoa()
            for t in lock["lop"]:
                for c in t["clip"]:
                    if c["loai"] == "the":
                        c.update(mau=b["mau"], nhan=b["nhan"], phong=b["phong"], **({"nen": b["nen"]} if c.get("nen") else {}))
                    elif c["loai"] == "chu":
                        c.update(phong=b["phong"], **({"nen": b["nhan"]} if c.get("nen") else {}))
            lock["kieu_phu"] = {**(lock.get("kieu_phu") or {}), **b["phu"], **({"phong": b["phong"]} if b["phong"] else {})}
            lock["lop"] = [t for t in lock["lop"] if t["id"] not in ("nd-logo", "nd-ket")]
            if logo := caidat.tep_logo():
                self.viec.tep("tep").mkdir(parents=True, exist_ok=True)
                mine = self.viec.tep("tep") / f"logo{logo.suffix}"
                shutil.copyfile(logo, mine)
                key = f"ftep/{mine.name}"
                self.nguon.pop(key, None)
                self.anh_nho.pop(key, None)
                n = self._tim_nguon(key)
                x, y = cho_logo(n["w"], n["h"], KHO[lock["khung"]], b["co_logo"], "trai" in b["goc"], "tren" in b["goc"])
                lock["lop"].insert(0, {"id": "nd-logo", "ten": "Logo", "loai": "hinh", "clip": [{
                    "id": "nd-logo-1", "loai": "hinh", "nguon": key, "video": n["video"], "tep": n["tep"], "bat": 0, "dai": 1, "het": True, "co": b["co_logo"],
                    "x": x, "y": y}]})
            if b["chinh"].strip() and lock["doan"]:
                if lock["doan"][-1].get("id") != "nd-nen":
                    lock["doan"].append({"id": "nd-nen", "nhip": len(lock["doan"]) + 1, "loai": "hinh", "ly_do": "màn kết của bộ nhận diện", "chu": "", "doc": "", "doi_diem_vao": 0, "ma": "ket", "canh": None,
                                         "video": f"m{b['nen']}", "nguon": f"m{b['nen']}", "tep": "", "tu": 0, "den": 3, "loi": ""})
                lock["doan"][-1].update(video=f"m{b['nen']}", nguon=f"m{b['nen']}")
                lock["lop"].append({"id": "nd-ket", "ten": "Màn kết", "loai": "hinh", "clip": [{"id": "nd-ket-1", "loai": "the", "bat": moc(lock)[-1] / FPS, "dai": dai(lock["doan"][-1]),
                    **the.chuan({"the": "ket", "o": {"chinh": b["chinh"], "duoi": b["duoi"], "nut": b["nut"]}, "nen": b["nen"], "mau": b["mau"], "nhan": b["nhan"], "phong": b["phong"]})}]})
            self._chup(True)
            self.viec.ghi_khoa(lock)
            self.ban += 1
            return {**self.trang_thai(), "noi": "Đã áp bộ nhận diện."}

    def lay_nhan_dien(self) -> dict:
        """Lấy màu, phông, kiểu phụ đề của video này làm bộ nhận diện."""
        lock = self.khoa()
        cards = [c for t in lock["lop"] for c in t["clip"] if c["loai"] == "the"]
        texts = [c for t in lock["lop"] for c in t["clip"] if c["loai"] == "chu"]
        end = next((c["o"] for c in cards if c["the"] == "ket"), {})
        look = {k: cards[-1][k] for k in ("nen", "mau", "nhan", "phong") if cards and cards[-1].get(k)} or {"phong": texts[-1]["phong"]} if cards or texts else {}
        caidat.ghi_nhan_dien({**look, **{k: end[k] for k in ("chinh", "duoi", "nut") if end.get(k)}, "phu": lock.get("kieu_phu") or {}})
        return {**self.trang_thai(), "noi": "Đã lưu bộ nhận diện. Thêm logo và chỉnh tiếp ở trang chủ."}

    def _chup(self, ngay: bool = False) -> None:
        """Giữ lại bản trước khi ghi đè, thưa nhất ba phút một bản, để hôm sau còn quay về được."""
        now, folder = self.viec.tep("duyet.json"), self.viec.tep("lich-su")
        if not now.exists():
            return
        folder.mkdir(exist_ok=True)
        old = sorted(folder.glob("*.json"))
        if not ngay and old and time.time() - old[-1].stat().st_mtime < 180:
            return
        out = folder / (time.strftime("%Y%m%d-%H%M%S") + ".json")
        shutil.copyfile(now, out)
        for f in old[:-59]:
            f.unlink(missing_ok=True)

    def lich_su(self) -> dict:
        out = []
        for f in sorted(self.viec.tep("lich-su").glob("*.json"), reverse=True):
            lock = nang_cap(doc_json(f))
            t = f.stem
            out.append({"ten": t, "luc": f"{t[9:11]}:{t[11:13]} ngày {t[6:8]}/{t[4:6]}/{t[:4]}", "canh": len(lock["doan"]), "giay": round(sum(dai(d) for d in lock["doan"]), 1), "lop": sum(len(t["clip"]) for t in lock["lop"])})
        return {"ban": out}

    def quay_lai(self, name: str) -> dict:
        path = self.viec.tep("lich-su") / f"{name}.json"
        if not re.fullmatch(r"\d{8}-\d{6}", name) or not path.exists():
            raise Loi("Không còn bản này.")
        with self.khoa_kho:
            data = doc_json(path)
            self._chup(True)
            self.viec.ghi_khoa(data)
            self.ban += 1
            return {**self.trang_thai(), "noi": "Đã quay về bản cũ. Bản vừa rồi vẫn nằm trong lịch sử."}

    def xem_nguon(self, key: str, tu: float, den: float) -> Path | None:
        """Một khúc nhỏ, nhẹ của clip nguồn để xem thử khi rê chuột."""
        with self.khoa_kho:
            n = self._tim_nguon(key)
        path = self._duong(n["tep"]) if n["tep"] else None
        if n["kieu"] != "hinh" or path is None or not path.exists():
            return None
        den = min(max(den, tu + 2), tu + 5, n["dai"])
        folder = self.kho.folder / "xem"
        folder.mkdir(exist_ok=True)
        out = folder / (hashlib.sha1(f"{n['video']}|{tu:.2f}|{den:.2f}".encode()).hexdigest()[:20] + ".mp4")
        if not out.exists():
            part = out.with_suffix(f".{secrets.token_hex(3)}.mp4")
            chay([FFMPEG, "-v", "error", "-nostdin", "-y", "-ss", f"{tu:.2f}", "-t", f"{den - tu:.2f}", "-i", path, "-map", "0:v:0", "-map", "0:a:0?", "-vf", "scale=320:320:force_original_aspect_ratio=decrease:force_divisible_by=2,fps=15",
                  "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", part], 60)
            if not part.exists() or not part.stat().st_size:
                part.unlink(missing_ok=True)
                return None
            part.replace(out)
            for old in sorted(folder.glob("*.mp4"), key=lambda f: f.stat().st_mtime)[:-600]:
                old.unlink(missing_ok=True)
        return out

    def _mat(self):
        if self.mat is None:
            from .mat import Mat
            self.mat = self.viec.mat = Mat()
        return self.mat

    def doc(self) -> dict:
        """Đọc các câu chưa có tiếng, rồi kéo dài những cảnh ngắn hơn lời, trong giới hạn của cú máy."""
        with self.khoa_viec:
            n = doc_het(self.viec.folder, self.khoa(), self.may, self._tin)
        with self.khoa_kho:
            lock = self.khoa()  # lấy lại bản mới nhất: người dùng có thể đã sửa trong lúc máy đọc
            rows = {r["nhip"]: r for r in lich(self.viec.folder, lock)[0]}
            longer = 0
            for i, d in enumerate(lock["doan"]):
                if d["nhip"] not in rows:
                    continue
                toc = d.get("toc", 1)
                lack = (rows[d["nhip"]]["den"] - rows[d["nhip"]]["tu"] + .2 - dai(d)) * toc
                if lack > .02:
                    src, was = self._nho(d), dai(d)
                    after = max(0.0, min(lack, src["hi"] - d["den"]))
                    before = max(0.0, min(lack - after, d["tu"] - src["lo"]))
                    end = moc(lock)[i] / FPS + was
                    d["den"], d["tu"] = round(d["den"] + after, 3), round(d["tu"] - before, 3)
                    doi_lop(lock, end, dai(d) - was)
                    longer += after + before > .02
            self.viec.ghi_khoa(lock)
            self.ban += 1
            return {**self.trang_thai(), "noi": f"Đã đọc {n} câu mới" + (f", kéo dài {longer} cảnh cho vừa lời" if longer else "") + "."}

    def tro_chuyen(self) -> list[dict]:
        path = self.viec.tep("tro-chuyen.json")
        return doc_json(path) if path.exists() else []

    def nho_ai(self, ask: str, tools=("claude", "agy")) -> dict:
        """Một lượt trò chuyện = một lần gọi, chỉ gửi chữ. AI nhận vài lượt gần nhất và dòng thời gian hiện tại, trả lại phần cần đổi.
        Code tìm cảnh thay và giữ mọi luật; trang áp vào và hoàn tác được. Hỏi thì AI chỉ trả lời, không đổi gì."""
        with self.khoa_viec:
            ask = ask.strip()[:2000]
            if not ask:
                raise Loi("Gõ điều bạn muốn sửa hoặc muốn hỏi.")
            lock = self.khoa()
            cards, starts = self.kho.canh([d["canh"] for d in lock["doan"]]), [f / FPS for f in moc(lock)]
            lines, kin = [], caidat.doc()["kin"]
            for i, d in enumerate(lock["doan"], 1):
                src, card = self._nho(d), json.loads((cards[d["canh"]]["card"] if d.get("canh") in cards else None) or "{}")
                lines.append(f"{i}. {dai(d):.1f}s (tối đa {(src['hi'] - src['lo']) / d.get('toc', 1):.1f}s) | tốc độ {d.get('toc', 1):g} | chuyển vào: {(d.get('chuyen') or {}).get('kieu', '-')} | hình: {'cảnh riêng tư' if caidat.la_kin(d['tep'], kin) else card.get('mo_ta') or d.get('ly_do') or Path(d['tep']).stem or 'nền màu'} | chữ đè: {d.get('chu') or '-'} | lời đọc: {d.get('doc') or '-'}")
            n, layers = len(lines), {c["id"]: c for t in lock["lop"] if not t.get("khoa") for c in t["clip"]}
            above = []
            for c in layers.values():
                i = max([k for k, at in enumerate(starts) if at <= c["bat"] + .01] or [0])
                what = "chữ: " + c["chu"] if c["loai"] == "chu" else f"thẻ {c['the']}: " + "; ".join(f"{k}={v}" for k, v in c["o"].items()) if c["loai"] == "the" else ("âm thanh: " if c["loai"] == "am" else "hình chồng: ") + Path(c["tep"]).name
                above.append(f"[{c['id']}] cảnh {i + 1} + {c['bat'] - (starts[i] if starts else 0):.1f}s, dài {'hết phim' if c.get('het') else format(c['dai'], '.1f') + 's'} | {what[:300]}".replace("\n", " / "))

            def kiem(data):
                for x in data.get("doan") or []:
                    if not isinstance(x, dict) or not isinstance(x.get("goc"), int) or not 0 <= x["goc"] <= n or not isinstance(x.get("giay"), (int, float)) or not .3 <= x["giay"] <= 60:
                        return f"mỗi đoạn cần goc từ 0 đến {n} và giay từ 0.3 đến 60"
                    if x["goc"] == 0 and not [t for t in x.get("tim") or [] if t.strip()]:
                        return "đoạn có goc = 0 phải ghi tim"
                total = len(data.get("doan") or []) or n
                for x in data.get("lop") or []:
                    if not isinstance(x, dict) or x.get("viec") not in ("them", "sua", "xoa"):
                        return "viec phải là them, sua hoặc xoa"
                    if x["viec"] != "them" and x.get("id") not in layers:
                        return f"không có lớp {x.get('id')}"
                    if x["viec"] == "them" and (not isinstance(x.get("canh"), int) or not 1 <= x["canh"] <= total):
                        return f"thêm lớp cần canh từ 1 đến {total}"
                    if x["viec"] == "them" and not (x.get("the") or str(x.get("chu") or "").strip()):
                        return "thêm lớp cần the hoặc chu"
                    if x.get("the") and x["the"] not in the.MUC:
                        return "the phải là một trong " + ", ".join(the.MUC)
                return "" if str(data.get("noi") or "").strip() else "thiếu noi"
            self._tin("AI đang nghĩ")
            before = self.tro_chuyen()
            talk = "\n".join(f"{'AI' if x['ai'] else 'Chủ video'}: {x['chu'][:400]}" for x in before[-8:])
            data = hoi(self.kho, self.viec.ten, "sua", list(tools), f"""Bạn là người dựng phim, đang trò chuyện với chủ video về dòng thời gian dưới đây. Chỉ đổi điều được yêu cầu.
noi = câu trả lời ngắn cho chủ video: đã đổi gì, hoặc trả lời câu hỏi. Chỉ hỏi hoặc xin góp ý thì để doan và lop rỗng.
doan = để RỖNG nếu mạch cảnh không đổi; nếu đổi thì trả TOÀN BỘ mạch cảnh mới theo thứ tự phát:
  goc = số của cảnh cũ được giữ, 0 là cảnh mới. giay = độ dài. chu = chữ đè, doc = lời đọc (tối đa 4 chữ mỗi giây), "" là không có; cảnh không được nhắc tới thì giữ nguyên từng chữ.
  toc = tốc độ, 1 là thường. chuyen = kiểu chuyển từ cảnh trước: {", ".join(CHUYEN)}; "" là cắt thẳng. tim = chỉ ghi khi cần tìm cảnh khác trong kho: 2 câu tả thứ camera thấy, một tiếng Việt một tiếng Anh.
lop = chỉ những lớp cần đổi. viec = them, sua, xoa. id = lớp cần sửa, xoá. canh = số cảnh trong mạch SAU khi đổi, lech = giây tính từ đầu cảnh đó, dai = giây.
  chu = lớp chữ thường. the + o = thẻ đồ hoạ động, o là các ô cần điền. vi_tri = tren, giua, duoi. Số liệu, tên, giá chỉ lấy từ lời chủ video, không tự đặt ra.
  Các thẻ: {"; ".join(f"{m['ma']} ({m['ten']}: {', '.join(f['ma'] + '=' + f['ten'] for f in m['o'])})" for m in the.MUC.values())}

{("CÁC LƯỢT TRƯỚC:" + chr(10) + talk + chr(10) * 2) if talk else ""}CHỦ VIDEO VỪA NÓI: {ask}

MẠCH CẢNH:
""" + "\n".join(lines) + ("\n\nCÁC LỚP:\n" + "\n".join(above) if above else ""), KHUON_SUA, kiem, self.viec._san())
            now, out, lost = self.trang_thai()["doan"], [], []
            used, seen = {d["canh"] for d in lock["doan"]}, set()
            for x in data.get("doan") or []:
                base = dict(now[x["goc"] - 1]) if x["goc"] else {"giu_tieng": False, "ly_do": ""}
                if x["goc"] in seen or not x["goc"]:
                    base.pop("id", None)
                seen.add(x["goc"])
                toc = min(8.0, max(.1, float(x.get("toc") or base.get("toc", 1))))
                want = [t for t in x.get("tim") or [] if t.strip()]
                if want:
                    with self.khoa_kho:
                        found = tim_hinh(self.kho, self._mat(), want, x["giay"] * toc, 1, tranh=used, loc=caidat.loc_kho(self.kho, bo_kin=True))
                    if not found or found[0]["tho"] < CO_THAT:
                        lost.append(want[0])
                        if not x["goc"]:
                            continue
                    else:
                        c = found[0]
                        used.add(c["canh"])
                        base.update(self._ve_trang(f"c{c['canh']}", self._nho({**c, "loai": "hinh"})), tu=c["tu"], den=c["den"], ly_do="AI tìm: " + want[0][:80])
                elif abs(x["giay"] - (base["den"] - base["tu"]) / base.get("toc", 1)) > .06 or toc != base.get("toc", 1):
                    base["den"] = min(base["hi"], base["tu"] + x["giay"] * toc)
                    base["tu"] = max(base["lo"], min(base["tu"], base["den"] - x["giay"] * toc))
                base.update(chu=str(x.get("chu") or "").strip("- "), doc=str(x.get("doc") or "").strip("- "), toc=toc)
                if "chuyen" in x:
                    base["chuyen"] = {"kieu": x["chuyen"], "dai": (base.get("chuyen") or {}).get("dai", .5)} if x["chuyen"] in CHUYEN else None
                out.append(base)
            ops = []
            for x in data.get("lop") or []:
                if x["viec"] == "xoa":
                    ops.append({"viec": "xoa", "id": x["id"]})
                    continue
                old = layers.get(x.get("id")) or {}
                kind = x.get("the") or old.get("the", "")
                clip = {}
                if x["viec"] == "them" or x.get("dai"):
                    clip["dai"] = min(60.0, max(.3, float(x.get("dai") or (the.MUC[kind]["giay"] if kind else 3))))
                if kind:
                    fill = {**(old.get("o") or {f["ma"]: "" for f in the.MUC[kind]["o"]}), **{str(p.get("k")): str(p.get("v", "")) for p in x.get("o") or [] if isinstance(p, dict)}}
                    clip.update(loai="the", **the.chuan({**old, "the": kind, "o": fill}))
                elif str(x.get("chu") or "").strip():
                    clip.update({"loai": "chu", **kieu_chu({"vien": "#000000", "cochu": .085, "hieu": "truot", **old, "chu": x["chu"]})})
                if x.get("vi_tri") in ("tren", "giua", "duoi"):
                    clip["y"] = {"tren": -.27, "giua": 0, "duoi": .24}[x["vi_tri"]]
                elif x["viec"] == "them":
                    clip["y"] = 0 if kind else -.25
                op = {"viec": x["viec"], "id": x.get("id"), "clip": clip}
                if isinstance(x.get("canh"), int) and x["canh"] > 0:
                    op.update(canh=x["canh"], lech=max(0.0, float(x.get("lech") or 0)))
                ops.append(op)
            say = data["noi"].strip()[:1500] + (f" Kho không có cảnh: {'; '.join(lost)}." if lost else "")
            ghi_json(self.viec.tep("tro-chuyen.json"), [*before, {"ai": False, "chu": ask}, {"ai": True, "chu": say}][-60:])
            return {"doan": out, "lop": ops, "noi": say, "tro_chuyen": self.tro_chuyen()}

    def tao(self, brief: str, secs: float, tools=("claude", "agy")) -> dict:
        """Từ một câu yêu cầu tới bản dựng đầu: dàn ý, tìm, xem, chọn. Nhịp kho không có cảnh thì để trống và báo lại."""
        with self.khoa_viec:
            v = self.viec
            if not brief.strip():
                raise Loi("Viết yêu cầu cho video trước đã.")
            if not self.kho.dem()["canh"]:
                raise Loi("Kho chưa có video nào. Thêm thư mục video ở trang chủ trước.")
            if not v.tep("dan-y.json").exists():
                self._tin("Bước 1/4: AI viết dàn ý")
                v.viet_dan_y(brief, min(180, max(5, secs)), list(tools))
            self._tin("Bước 2/4: tìm cảnh trong kho")
            self._mat()
            v.ngoai_ai()
            v.ung_vien()
            self._tin("Bước 3/4: AI xem cảnh ứng viên")
            v.xem(list(reversed(tools)))
            self._tin("Bước 4/4: AI chọn cảnh")
            v.chon(list(tools))
            lost = [str(p["nhip"]) for p in doc_json(v.tep("chon.json"))["chon"] if not p["chinh"]]
            self._mo()
            self.ban += 1
            return {**self.trang_thai(), "noi": f"Xong bản đầu. Kho thiếu cảnh cho nhịp {', '.join(lost)}." if lost else "Xong bản đầu."}

    def xuat(self, cao: bool = False, khung: list[str] = ()) -> dict:
        """Bản chính theo khung của video; `khung` là những khung khác cần thêm, mỗi khung một tệp."""
        with self.khoa_dung:
            lock = self.khoa()
            if any((d.get("doc") or "").strip() for d in lock["doan"]):
                doc_het(self.viec.folder, lock, self.may, self._tin)
            self._tin("Đang dựng bản chính")
            done = dung(self.viec, cao=cao)
            wrong, files, secs = list(done["loi"]), [done["tep"]], done["giay_lam"]
            for k in dict.fromkeys(k for k in khung if k in KHO and k != lock["khung"]):
                self._tin(f"Đang dựng bản {k}")
                more = dung(self.viec, cao=cao, khung=k, ra=self.viec.tep(f"ban-dung-{k.replace(':', 'x')}.mp4"))
                files.append(more["tep"])
                secs += more["giay_lam"]
            return {"loi": wrong, "giay_lam": round(secs, 1), "tep": "/tep/ban-dung.mp4?" + str(time.time_ns()), "o_dau": str(self.viec.folder.resolve()), "cac_tep": [Path(f).name for f in files],
                    "srt": self.viec.tep("ban-dung.srt").exists()}

    def cai_giong(self) -> dict:
        with self.khoa_viec:
            if not python_giong():
                cai(self._tin)
            return {**self.trang_thai(), "noi": "Đã cài giọng đọc. Lần đọc đầu sẽ tải thêm mô hình."}

    def nhan_tep(self, name: str, stream, size: int) -> dict:
        """Tệp riêng người dùng kéo vào: ghi thẳng ra đĩa từng khúc (video vài GB không nằm trong bộ nhớ), đọc thử rồi mới nhận."""
        ext = Path(name).suffix.lower()
        if ext not in NHAC | ANH | PHIM:
            raise Loi(f"Chưa đọc được loại tệp {ext or 'này'}. Nhận video mp4, mov, mkv, webm, avi; ảnh png, jpg, webp; nhạc mp3, wav, m4a, ogg, flac.")
        folder = self.viec.tep("tep")
        folder.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(folder).free < size + 500_000_000:
            raise Loi("Ổ đĩa không đủ chỗ cho tệp này.")
        stem = re.sub(r"[^\w -]", "_", Path(name).stem).strip()[:60] or "tep"
        part = folder / f".{secrets.token_hex(4)}{ext}"
        try:
            with open(part, "wb") as f:
                left = size
                while left > 0:
                    chunk = stream.read(min(1 << 20, left))
                    if not chunk:
                        raise Loi("Tệp gửi lên bị đứt giữa chừng.")
                    f.write(chunk)
                    left -= len(chunk)
            if ext in ANH:
                from PIL import Image, ImageOps
                try:
                    with Image.open(part) as raw:
                        img = ImageOps.exif_transpose(raw)
                        img.thumbnail((4096, 4096))
                        clear = img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info
                        ext, img = (".png", img.convert("RGBA")) if clear else (".jpg", img.convert("RGB"))
                except (OSError, ValueError) as error:
                    raise Loi(f"Không đọc được ảnh {name}.") from error
                part.unlink()
                part = part.with_suffix(ext)
                img.save(part, **({} if clear else {"quality": 95}))
            elif ext in NHAC:
                _dai_tieng(part)
            else:
                do_video(part)
            out, k = folder / (stem + ext), 2
            while out.exists():
                out, k = folder / f"{stem} {k}{ext}", k + 1
            part.replace(out)
        finally:
            part.unlink(missing_ok=True)
        with self.khoa_kho:
            key = f"ftep/{out.name}"
            return {**self.trang_thai(), "moi": self._ve_trang(key, self._tim_nguon(key))}

    def xoa_tep(self, key: str) -> dict:
        lock = self.khoa()
        if any(c.get("nguon") == key for c in [*lock["doan"], *(c for t in lock["lop"] for c in t["clip"])]):
            raise Loi("Tệp đang dùng trong video. Bỏ nó khỏi dòng thời gian trước.")
        n = self._tim_nguon(key)
        if key[:1] == "f":
            self.viec.tep(n["tep"]).unlink(missing_ok=True)
            self.nguon.pop(key, None)
        return self.trang_thai()

    def hinh_song(self, key: str) -> list[int]:
        if key not in self.song:
            n = self._tim_nguon(key)
            path = Path(n["tep"]) if Path(n["tep"]).is_absolute() else self.viec.tep(n["tep"])
            self.song[key] = song(str(path)) if n["tieng"] else []
        return self.song[key]

    def tep(self, name: str) -> Path | None:
        if re.fullmatch(r"xem-[0-9a-f]+\.mp4", name):
            return self.viec.tep("doan") / name
        return self.viec.tep(name) if re.fullmatch(r"ban-dung(-\d+x\d+)?\.(mp4|srt)", name) else None

    def anh(self, key: str) -> bytes | None:
        """Ảnh nhỏ: của cảnh thì có sẵn trong kho, của tệp riêng thì lấy một khung rồi nhớ lại."""
        if re.fullmatch(r"c\d{1,12}", key):
            with self.khoa_kho:
                row = self.kho.canh([int(key[1:])]).get(int(key[1:]))
            return row["thumb"] if row is not None else None
        if key[:1] != "f":
            return None
        with self.khoa_kho:
            n = self._tim_nguon(key)
        if n["kieu"] == "am":
            return None
        if key not in self.anh_nho:
            self.anh_nho[key] = chay([FFMPEG, "-v", "error", "-nostdin", *(["-ss", f"{min(1.0, n['dai'] / 3):.2f}"] if n["kieu"] == "hinh" else []), "-i", self.viec.tep(n["tep"]), "-frames:v", "1",
                                      "-vf", "scale=320:320:force_original_aspect_ratio=decrease", "-f", "image2pipe", "-c:v", "mjpeg", "-"], 60).stdout
        return self.anh_nho[key] or None


def _dai_tieng(path: Path) -> float:
    done = chay([FFPROBE, "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_name:format=duration", "-of", "default=nk=1:nw=1", path], 60)
    out = done.stdout.decode("utf-8", "replace").split()
    try:
        return float(out[-1]) if len(out) >= 2 else _hong(path)
    except ValueError:
        return _hong(path)


def _hong(path: Path):
    raise Loi(f"Không đọc được tiếng trong {path.name}.")


def tao_may_chu(x: Xuong | None, cong: int = 0, nha=None) -> tuple[ThreadingHTTPServer, str]:
    khoa = secrets.token_urlsafe(18)
    page = Path(__file__).with_name("xuong.html").read_text(encoding="utf-8").replace("__KHOA__", khoa)
    home = Path(__file__).with_name("nha.html").read_text(encoding="utf-8").replace("__KHOA__", khoa) if nha else ""

    def chia(path: str) -> tuple[Xuong | None, str, str]:
        """Đường dẫn -> (xưởng của video nào, phần còn lại, gốc). /v/<tên video>/... khi mở từ trang chủ."""
        m = re.fullmatch(r"/v/([^/]+)(/.*)?", path)
        if nha and m:
            return nha.mo(unquote(m[1])), m[2] or "/", f"/v/{m[1]}"
        return x, path, ""

    class Tay(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def _nha(self) -> bool:
            # chặn trang web lạ mượn trình duyệt để gọi vào máy này (kể cả khi tên miền của nó trỏ về 127.0.0.1)
            if (self.headers.get("Host") or "").rpartition(":")[0] in ("127.0.0.1", "localhost"):
                return True
            self._tra(403, b"", "text/plain")
            return False

        def _tra(self, code: int, body: bytes, kind: str, cache: str = "no-store"):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            if kind.startswith("text/html"):
                self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, data, code: int = 200):
            self._tra(code, json.dumps(data, ensure_ascii=False).encode(), KIEU[".json"])

        def do_GET(self):
            if not self._nha():
                return
            url = urlsplit(self.path)
            try:
                if nha:
                    nha.cham = time.time()
                    if url.path == "/":
                        return self._tra(200, home.encode(), KIEU[".html"])
                    if url.path == "/nha/api":
                        return self._json(nha.trang_thai())
                    if url.path == "/nha/tin":
                        return self._json(nha.tien_do())
                    if url.path.startswith("/nha/anh/") and (got := nha.anh(unquote(url.path[9:]))):
                        return self._tra(200, *got)
                x, path, goc = chia(url.path)
                if x is None:
                    return self._tra(404, b"", "text/plain")
                if path == "/":
                    return self._tra(200, page.replace("__GOC__", goc).encode(), KIEU[".html"])
                if path == "/api/loi":
                    return self._json(x.loi(parse_qs(url.query).get("nguon", [""])[0]))
                if path == "/api/thu-muc":
                    return self._json(x.thu_muc())
                if path == "/api/lich-su":
                    return self._json(x.lich_su())
                if path.startswith("/clip/"):
                    q = parse_qs(url.query)
                    file = x.xem_nguon(unquote(path[6:]), float(q.get("tu", ["0"])[0]), float(q.get("den", ["0"])[0]))
                    return self._tep(file) if file else self._tra(404, b"", "text/plain")
                if path == "/api/viec":
                    return self._json(x.trang_thai())
                if path == "/api/tin":
                    return self._json({"tin": x.tin})
                if path.startswith("/anh/") and (data := x.anh(unquote(path[5:]))):
                    return self._tra(200, data, KIEU[".jpg"], "max-age=86400")
                if path.startswith("/the/") and (data := the.anh_mau(path[5:])):
                    return self._tra(200, data, "image/png", "max-age=3600")
                if path.startswith("/song/"):
                    return self._json(x.hinh_song(unquote(path[6:])))
                if path.startswith("/tep/") and (file := x.tep(path[5:])) and file.is_file():
                    return self._tep(file)
                self._tra(404, b"", "text/plain")
            except Loi as error:
                self._json({"loi_chung": str(error)}, 400)
            except ValueError:
                self._tra(400, b"", "text/plain")
            except (ConnectionError, TimeoutError):
                self.close_connection = True

        do_HEAD = do_GET

        def _tep(self, file: Path):
            size = file.stat().st_size
            a, b = 0, size - 1
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
            if m and (m[1] or m[2]):
                a, b = (int(m[1]), min(int(m[2] or b), b)) if m[1] else (max(0, size - int(m[2])), b)
                if a > b:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    return self.end_headers()
            self.send_response(206 if m else 200)
            self.send_header("Content-Type", KIEU.get(file.suffix, "text/plain; charset=utf-8"))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(b - a + 1))
            if m:
                self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
            self.end_headers()
            if self.command == "HEAD":
                return
            with open(file, "rb") as f:
                f.seek(a)
                left = b - a + 1
                while left > 0 and (part := f.read(min(262_144, left))):
                    self.wfile.write(part)
                    left -= len(part)

        def do_POST(self):
            if not self._nha():
                return
            size, url = int(self.headers.get("Content-Length") or 0), urlsplit(self.path)
            if not secrets.compare_digest(self.headers.get("X-CutOnce") or "", khoa) or size < 0 or size > (TO_NHAT if url.path.endswith("/api/tep") else 20_000_000):
                self.close_connection = True
                return self._tra(403, b"", "text/plain")
            try:
                if nha:
                    nha.cham = time.time()
                    if url.path.startswith("/nha/"):
                        return self._json(nha.lam(url.path[5:], self.rfile.read(size), server))
                x, path, _ = chia(url.path)
                if x is None:
                    return self._json({"loi_chung": "không có video này"}, 404)
                if path == "/api/tep":
                    try:
                        return self._json(x.nhan_tep(parse_qs(url.query).get("ten", [""])[0], self.rfile, size))
                    except Loi:
                        self.close_connection = True  # phần thân có thể chưa đọc hết
                        raise
                body = self.rfile.read(size)
                data = json.loads(body or b"{}")
                viec = {"/api/luu": lambda: x.luu(data), "/api/xem": x.xem_thu, "/api/doc": x.doc, "/api/cai-giong": x.cai_giong, "/api/xuat": lambda: x.xuat(bool(data.get("cao")), [str(k) for k in data.get("khung") or []]),
                        "/api/chep": lambda: x.chep(str(data["nguon"])), "/api/sua-loi": lambda: x.sua_loi(str(data["nguon"]), int(data["cau"]), int(data["vi_tri"]), str(data["chu"])),
                        "/api/srt": lambda: {"dong": doc_srt(str(data["chu"]))}, "/api/quay-lai": lambda: x.quay_lai(str(data["ten"])), "/api/ap-nhan-dien": x.ap_nhan_dien, "/api/lay-nhan-dien": x.lay_nhan_dien,
                        "/api/luu-mau": lambda: nha.luu_mau(x, str(data["ten"])) if nha else {"loi_chung": "Mở CutOnce từ trang chủ để dùng mẫu."}, "/api/xoa-tep": lambda: x.xoa_tep(str(data["nguon"])), "/api/giong": lambda: {"giong": x.may.ds()},
                        "/api/tim": lambda: x.tim(str(data["cau"]), float(data.get("giay", 1)), bool(data.get("loi")), str(data.get("thu_muc") or ""), str(data.get("tu") or ""), str(data.get("den") or "")),
                        "/api/ai": lambda: x.nho_ai(str(data["yeu_cau"])), "/api/tao": lambda: x.tao(str(data["de_bai"]), float(data.get("giay", 30)))}.get(path)
                self._json(viec() if viec else {"loi_chung": "không có lệnh này"}, 200 if viec else 404)
            except Loi as error:
                self._json({"loi_chung": str(error)}, 400)
            except (KeyError, TypeError, ValueError) as error:
                self._json({"loi_chung": f"Bản gửi lên không đúng khuôn ({type(error).__name__})."}, 400)
            except (ConnectionError, TimeoutError):
                self.close_connection = True

    class MayChu(ThreadingHTTPServer):
        def handle_error(self, request, address):
            if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):  # trình duyệt ngắt giữa chừng khi tua là chuyện thường
                super().handle_error(request, address)

    server = MayChu(("127.0.0.1", cong), Tay)
    server.daemon_threads = True
    return server, f"http://127.0.0.1:{server.server_address[1]}/"


def mo(folder: Path, cong: int = 8765, trinh_duyet: bool = True) -> None:
    if not shutil.which(FFMPEG) and not Path(FFMPEG).exists():
        raise Loi("Máy này thiếu FFmpeg.")
    x = Xuong(folder)
    try:
        server, url = tao_may_chu(x, cong)
    except OSError:
        server, url = tao_may_chu(x, 0)  # cổng quen đang bận (một xưởng khác đang mở)
    print(f"Xưởng: {url}  (Ctrl+C để đóng)")
    if trinh_duyet:
        threading.Timer(.3, webbrowser.open, [url]).start()
    try:
        server.serve_forever()
    finally:
        server.server_close()
        MAY.tat()
        x.kho.close()
