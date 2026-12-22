"""Xưởng: bàn chỉnh sửa trong trình duyệt. Một máy chủ nhỏ bằng thư viện chuẩn của Python, chỉ nghe trên máy này, và một trang HTML.
Trang chỉ gửi thứ tự và số giây; tệp nguồn nào được mở là do máy chủ tra trong kho, trang không tự nêu được đường dẫn."""
from __future__ import annotations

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
from urllib.parse import parse_qs, urlsplit

from .ai import hoi
from .chung import FFMPEG, Loi, chay, doc_json
from .dung import FPS, KHO, dung
from .giong import MAC_DINH, MAY, doc_het, lich, python_giong
from .kho import Kho
from .tim import CO_THAT, bien, tim_hinh, tim_loi
from .viec import Viec

NHAC = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
KIEU = {".mp4": "video/mp4", ".jpg": "image/jpeg", ".html": "text/html; charset=utf-8", ".json": "application/json; charset=utf-8"}
KHUON_SUA = {"type": "object", "required": ["doan", "noi"], "properties": {"noi": {"type": "string"}, "doan": {"type": "array", "items": {
    "type": "object", "required": ["goc", "giay", "chu", "doc"], "properties": {
        "goc": {"type": "integer"}, "giay": {"type": "number"}, "chu": {"type": "string"}, "doc": {"type": "string"},
        "tim": {"type": "array", "items": {"type": "string"}}}}}}}


class Xuong:
    def __init__(self, folder: Path, mat=None, may=None, bao=print):
        self.kho = Kho()
        self.mat, self.may = mat, may or MAY
        self.viec = Viec(self.kho, Path(folder), mat, bao=self._tin)
        self.khoa_kho, self.khoa_dung, self.khoa_viec = threading.RLock(), threading.Lock(), threading.Lock()
        self.tin, self.ban = "", 0
        self.nguon: dict[str, dict] = {}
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
        return doc_json(path) if path.exists() else {"khung": "9:16", "vua": "tu-dong", "doan": []}

    # --- nguồn: mã mà trang được dùng -> tệp thật ---
    @staticmethod
    def _ma(d: dict) -> str:
        return f"c{d['canh']}" if d.get("canh") is not None else "h" + d["video"].rpartition("#")[0]

    def _nho(self, d: dict) -> dict:
        key = self._ma(d)
        if key not in self.nguon:
            row = self.kho.canh([d["canh"]]).get(d["canh"]) if d.get("canh") is not None else None
            lo, hi = bien(self.kho, row) if row is not None else (0, 60)
            self.nguon[key] = {"canh": d.get("canh"), "video": d["video"], "tep": d["tep"], "ma": d.get("ma", ""), "html": d["loai"] == "html",
                               "lo": lo, "hi": hi, "dai": row["dur"] if row is not None else 60, "tieng": bool(row["audio"]) if row is not None else False}
        return self.nguon[key]

    def _tu_kho(self, key: str) -> dict:
        if key not in self.nguon:
            row = self.kho.canh([int(key[1:])]).get(int(key[1:])) if re.fullmatch(r"c\d{1,12}", key) else None
            if row is None:
                raise Loi("Cảnh này không còn trong kho.")
            self._nho({"canh": row["id"], "video": row["video"], "tep": row["path"], "loai": "hinh"})
        return self.nguon[key]

    # --- trạng thái gửi cho trang ---
    def trang_thai(self) -> dict:
        with self.khoa_kho:
            lock = self.khoa()
            rows, lost = lich(self.viec.folder, lock)
            late = {r["nhip"]: r for r in rows}
            out = []
            for d in lock["doan"]:
                n = self._nho(d)
                r = late.get(d["nhip"])
                out.append({"nguon": self._ma(d), "tu": d["tu"], "den": d["den"], "chu": d.get("chu", ""), "doc": d.get("doc", ""), "giu_tieng": d["loai"] == "loi", "ly_do": d.get("ly_do", ""),
                            "ten": Path(d["tep"]).name, "html": n["html"], "lo": n["lo"], "hi": n["hi"], "dai": n["dai"], "co_tieng": n["tieng"],
                            "doc_dai": round(r["den"] - r["tu"], 2) if r else None, "tran": bool(r and r["tran"]), "chua_doc": d["nhip"] in lost})
            plan = self.viec.tep("dan-y.json")
            return {"ten": (doc_json(plan).get("tieu_de") if plan.exists() else "") or self.viec.ten, "khung": lock["khung"], "vua": lock.get("vua", "tu-dong"), "doan": out,
                    "giong": lock.get("giong") or MAC_DINH, "phu_de": lock.get("phu_de", True), "nhac": lock.get("nhac"), "co_giong": bool(python_giong()) or self.may is not MAY,
                    "kho": self.kho.dem(), "co_ban": self.viec.tep("ban-dung.mp4").exists()}

    def luu(self, data: dict) -> dict:
        """Nhận bản của trang, kiểm từng số rồi ghi. Không tin bất cứ thứ gì ngoài mã nguồn và các con số."""
        if data.get("khung") not in KHO or data.get("vua") not in ("tu-dong", "phu", "mo") or not isinstance(data.get("doan"), list) or len(data["doan"]) > 400:
            raise Loi("Bản gửi lên không đúng khuôn.")
        doan = []
        with self.khoa_kho:
            for i, x in enumerate(data["doan"], 1):
                n = self._tu_kho(str(x["nguon"]))
                tu, den = float(x["tu"]), float(x["den"])
                tu = min(max(0.0, tu), max(0.0, n["dai"] - .2))
                den = min(max(tu + .2, den), n["dai"])
                if den - tu < .15:
                    raise Loi(f"Đoạn {i} quá ngắn.")
                keep = bool(x.get("giu_tieng")) and n["tieng"]
                doan.append({"nhip": i, "loai": "html" if n["html"] else "loi" if keep else "hinh", "ly_do": str(x.get("ly_do", ""))[:200], "chu": str(x.get("chu", "")).strip()[:200],
                             "doc": str(x.get("doc", "")).strip()[:1200], "doi_diem_vao": 0, "ma": n["ma"] or f"{i}", "canh": n["canh"], "video": n["video"], "tep": n["tep"],
                             "tu": round(tu, 3), "den": round(den, 3), "loi": self.kho.loi_trong(n["video"], tu, den)[:160] if n["canh"] is not None else ""})
            music, ask = None, data.get("nhac")
            if isinstance(ask, dict):
                name = Path(str(ask.get("tep", ""))).name  # chỉ nhận tệp đã nằm trong thư mục nhạc của việc này
                if name and self.viec.tep("nhac/" + name).is_file():
                    music = {"tep": "nhac/" + name, "to": min(1.0, max(0.0, float(ask.get("to", .12))))}
            self.viec.ghi_khoa({"khung": data["khung"], "vua": data["vua"], "giong": str(data.get("giong") or MAC_DINH)[:60], "phu_de": bool(data.get("phu_de", True)), "nhac": music, "doan": doan})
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

    def tim(self, text: str, secs: float, spoken: bool) -> dict:
        if not text.strip():
            raise Loi("Gõ câu tả cảnh cần tìm.")
        with self.khoa_kho:
            found = tim_loi(self.kho, text, secs, 18) if spoken else tim_hinh(self.kho, self._mat(), [text], secs, 18)
            for c in found:
                self._nho({**c, "loai": "hinh"})
        weak = not spoken and bool(found) and max(c["tho"] for c in found) < CO_THAT
        return {"canh": [{"nguon": f"c{c['canh']}", "tu": c["tu"], "den": c["den"], "ten": Path(c["tep"]).name, "loi": c["loi"][:120]} for c in found], "kho_thieu": weak}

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
            for d in lock["doan"]:
                if d["nhip"] not in rows:
                    continue
                lack = rows[d["nhip"]]["den"] - rows[d["nhip"]]["tu"] + .2 - (d["den"] - d["tu"])
                if lack > .02:
                    src = self._nho(d)
                    after = max(0.0, min(lack, src["hi"] - d["den"]))
                    before = max(0.0, min(lack - after, d["tu"] - src["lo"]))
                    d["den"], d["tu"] = round(d["den"] + after, 3), round(d["tu"] - before, 3)
                    longer += after + before > .02
            self.viec.ghi_khoa(lock)
            self.ban += 1
            return {**self.trang_thai(), "noi": f"Đã đọc {n} câu mới" + (f", kéo dài {longer} cảnh cho vừa lời" if longer else "") + "."}

    def nho_ai(self, ask: str, tools=("claude", "agy")) -> dict:
        """Một lần gọi: AI nhận dòng thời gian dạng chữ, trả lại dòng thời gian mới. Code tìm cảnh thay và giữ mọi luật; trang áp vào và hoàn tác được."""
        with self.khoa_viec:
            lock = self.khoa()
            cards = self.kho.canh([d["canh"] for d in lock["doan"]])
            lines = []
            for i, d in enumerate(lock["doan"], 1):
                src, card = self._nho(d), json.loads((cards[d["canh"]]["card"] if d.get("canh") in cards else None) or "{}")
                lines.append(f"{i}. {d['den'] - d['tu']:.1f}s (tối đa {src['hi'] - src['lo']:.1f}s) | hình: {card.get('mo_ta') or d.get('ly_do') or Path(d['tep']).stem} | chữ đè: {d.get('chu') or '-'} | lời đọc: {d.get('doc') or '-'}")
            n = len(lines)

            def kiem(data):
                for x in data.get("doan") or []:
                    if not isinstance(x, dict) or not isinstance(x.get("goc"), int) or not 0 <= x["goc"] <= n or not isinstance(x.get("giay"), (int, float)) or not .3 <= x["giay"] <= 60:
                        return f"mỗi đoạn cần goc từ 0 đến {n} và giay từ 0.3 đến 60"
                    if x["goc"] == 0 and not [t for t in x.get("tim") or [] if t.strip()]:
                        return "đoạn có goc = 0 phải ghi tim"
                return "" if data.get("doan") else "danh sách doan trống"
            self._tin("AI đang sửa")
            data = hoi(self.kho, self.viec.ten, "sua", list(tools), f"""Sửa dòng thời gian của video theo yêu cầu. Trả TOÀN BỘ dòng thời gian mới, theo thứ tự phát.
goc = số của đoạn cũ được giữ; goc = 0 là cảnh mới. giay = độ dài. chu = chữ đè, doc = lời đọc (tối đa 4 chữ mỗi giây); "" là không có.
tim = chỉ ghi khi cần tìm cảnh khác trong kho: 2 câu tả thứ camera thấy, một tiếng Việt một tiếng Anh. Đoạn nào yêu cầu không nhắc tới thì giữ nguyên từng chữ.
noi = một câu ngắn nói đã đổi gì.

YÊU CẦU: {ask.strip()[:2000]}

DÒNG THỜI GIAN:
""" + "\n".join(lines), KHUON_SUA, kiem, self.viec._san())
            now, out, lost = self.trang_thai()["doan"], [], []
            used = {d["canh"] for d in lock["doan"]}
            for k, x in enumerate(data["doan"], 1):
                base = dict(now[x["goc"] - 1]) if x["goc"] else {"giu_tieng": False, "ly_do": ""}
                want = [t for t in x.get("tim") or [] if t.strip()]
                if want:
                    with self.khoa_kho:
                        found = tim_hinh(self.kho, self._mat(), want, x["giay"], 1, tranh=used)
                    if not found or found[0]["tho"] < CO_THAT:
                        lost.append(want[0])
                        if not x["goc"]:
                            continue
                    else:
                        c = found[0]
                        used.add(c["canh"])
                        src = self._nho({**c, "loai": "hinh"})
                        base.update(nguon=f"c{c['canh']}", tu=c["tu"], den=c["den"], ten=Path(c["tep"]).name, html=False, lo=src["lo"], hi=src["hi"], dai=src["dai"], co_tieng=src["tieng"], ly_do="AI tìm: " + want[0][:80])
                elif abs(x["giay"] - (base["den"] - base["tu"])) > .06:
                    base["den"] = min(base["hi"], base["tu"] + x["giay"])
                    base["tu"] = max(base["lo"], min(base["tu"], base["den"] - x["giay"]))
                base.update(chu=str(x.get("chu") or "").strip("- "), doc=str(x.get("doc") or "").strip("- "))
                out.append(base)
            return {"doan": out, "noi": data["noi"] + (f" Kho không có cảnh: {'; '.join(lost)}." if lost else "")}

    def tao(self, brief: str, secs: float, tools=("claude", "agy")) -> dict:
        """Từ một câu yêu cầu tới bản dựng đầu: dàn ý, tìm, xem, chọn. Nhịp kho không có cảnh thì để trống và báo lại."""
        with self.khoa_viec:
            v = self.viec
            if not brief.strip():
                raise Loi("Viết yêu cầu cho video trước đã.")
            if not self.kho.dem()["canh"]:
                raise Loi("Kho chưa có video nào. Chạy: cutonce nap \"thư mục video\"")
            if not v.tep("dan-y.json").exists():
                self._tin("Bước 1/4: AI viết dàn ý")
                v.viet_dan_y(brief, min(180, max(5, secs)), list(tools))
            self._tin("Bước 2/4: tìm cảnh trong kho")
            self._mat()
            v.ung_vien()
            self._tin("Bước 3/4: AI xem cảnh ứng viên")
            v.xem(list(reversed(tools)))
            self._tin("Bước 4/4: AI chọn cảnh")
            v.chon(list(tools))
            lost = [str(p["nhip"]) for p in doc_json(v.tep("chon.json"))["chon"] if not p["chinh"]]
            self._mo()
            self.ban += 1
            return {**self.trang_thai(), "noi": f"Xong bản đầu. Kho thiếu cảnh cho nhịp {', '.join(lost)}." if lost else "Xong bản đầu."}

    def xuat(self) -> dict:
        with self.khoa_dung:
            if self.khoa()["doan"] and any((d.get("doc") or "").strip() for d in self.khoa()["doan"]):
                doc_het(self.viec.folder, self.khoa(), self.may, self._tin)
            self._tin("Đang dựng bản chính")
            done = dung(self.viec)
            return {"loi": done["loi"], "giay_lam": done["giay_lam"], "tep": "/tep/ban-dung.mp4?" + str(time.time_ns()), "o_dau": done["tep"]}

    def nhan_nhac(self, name: str, body: bytes) -> dict:
        ext = Path(name).suffix.lower()
        if ext not in NHAC:
            raise Loi("Nhạc phải là mp3, wav, m4a, aac, ogg hoặc flac.")
        folder = self.viec.tep("nhac")
        folder.mkdir(parents=True, exist_ok=True)
        out = folder / (re.sub(r"[^\w .-]", "_", Path(name).stem)[:60] + ext)
        out.write_bytes(body)
        if chay([FFMPEG, "-v", "error", "-nostdin", "-t", "1", "-i", out, "-map", "0:a:0", "-f", "null", "-"], 60).returncode:
            out.unlink()
            raise Loi(f"Không đọc được tiếng trong {name}.")
        lock = self.khoa()
        lock["nhac"] = {"tep": f"nhac/{out.name}", "to": (lock.get("nhac") or {}).get("to", .12)}
        self.viec.ghi_khoa(lock)
        self.ban += 1
        return self.trang_thai()

    def tep(self, name: str) -> Path | None:
        if re.fullmatch(r"xem-[0-9a-f]+\.mp4", name):
            return self.viec.tep("doan") / name
        return self.viec.tep(name) if name == "ban-dung.mp4" else None

    def anh(self, key: str) -> bytes | None:
        with self.khoa_kho:
            row = self.kho.canh([int(key)]).get(int(key)) if key.isdigit() and len(key) < 13 else None
        return row["thumb"] if row is not None else None


def tao_may_chu(x: Xuong, cong: int = 0) -> tuple[ThreadingHTTPServer, str]:
    khoa = secrets.token_urlsafe(18)
    page = Path(__file__).with_name("xuong.html").read_text(encoding="utf-8").replace("__KHOA__", khoa)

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
            path = urlsplit(self.path).path
            try:
                if path == "/":
                    return self._tra(200, page.encode(), KIEU[".html"])
                if path == "/api/viec":
                    return self._json(x.trang_thai())
                if path == "/api/tin":
                    return self._json({"tin": x.tin})
                if path.startswith("/anh/") and (data := x.anh(path[5:])):
                    return self._tra(200, data, KIEU[".jpg"], "max-age=86400")
                if path.startswith("/tep/") and (file := x.tep(path[5:])) and file.is_file():
                    return self._tep(file)
                self._tra(404, b"", "text/plain")
            except Loi as error:
                self._json({"loi_chung": str(error)}, 400)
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
            self.send_header("Content-Type", KIEU[file.suffix])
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
            size = int(self.headers.get("Content-Length") or 0)
            if not secrets.compare_digest(self.headers.get("X-CutOnce") or "", khoa) or size > 80_000_000:
                self.close_connection = True
                return self._tra(403, b"", "text/plain")
            body = self.rfile.read(size)
            url = urlsplit(self.path)
            try:
                if url.path == "/api/nhac":
                    return self._json(x.nhan_nhac(parse_qs(url.query).get("ten", ["nhac.mp3"])[0], body))
                data = json.loads(body or b"{}")
                viec = {"/api/luu": lambda: x.luu(data), "/api/xem": x.xem_thu, "/api/doc": x.doc, "/api/xuat": x.xuat, "/api/giong": lambda: {"giong": x.may.ds()},
                        "/api/tim": lambda: x.tim(str(data["cau"]), float(data.get("giay", 1)), bool(data.get("loi"))),
                        "/api/ai": lambda: x.nho_ai(str(data["yeu_cau"])), "/api/tao": lambda: x.tao(str(data["de_bai"]), float(data.get("giay", 30)))}.get(url.path)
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
