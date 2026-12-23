"""Trang chủ: các video đang làm, kho nguồn, mẫu, bộ nhận diện, chế độ riêng tư. Người dùng không phải gõ lệnh nào."""
from __future__ import annotations

import csv
import io
import json
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from urllib.parse import quote

from . import caidat
from .ban import dai, nang_cap
from .chung import NO_WINDOW, Loi, doc_json, thu_muc_du_lieu
from .kho import Kho
from .xuong import Xuong, tao_may_chu

CAM = {"con", "prn", "aux", "nul", *(f"{a}{i}" for a in ("com", "lpt") for i in range(1, 10))}   # tên Windows không cho đặt


def ten_sach(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", name)
    name = " ".join(name.split()).strip(" .")[:60].strip(" .")
    if not name or name.lower().split(".")[0] in CAM or name[:1] in "._":
        raise Loi("Đặt một tên khác cho video.")
    return name


def doc_bang(text: str) -> tuple[list[str], list[dict]]:
    """Bảng dán từ Excel, Google Sheets hay tệp CSV: hàng đầu là tên cột."""
    text = text.lstrip("\ufeff").strip("\r\n")
    first = text.split("\n", 1)[0]
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=max("\t;,", key=first.count)) if any(c.strip() for c in r)]
    if len(rows) < 2:
        raise Loi("Bảng cần một hàng tên cột và ít nhất một hàng nội dung.")
    head = [c.strip() for c in rows[0]]
    if len(rows) > 301:
        raise Loi("Mỗi lần tối đa 300 hàng.")
    return head, [{h: (r[i].strip() if i < len(r) else "") for i, h in enumerate(head) if h} for r in rows[1:]]


def dien(lock: dict, row: dict) -> set[str]:
    """Thay {{cột}} trong chữ, lời đọc và thẻ. Trả những ô không có cột tương ứng."""
    keys, lost = {k.casefold(): v for k, v in row.items()}, set()

    def thay(s: str) -> str:
        def mot(m):
            k = m[1].strip().casefold()
            if k not in keys:
                lost.add(m[1].strip())
                return m[0]
            return keys[k]
        return re.sub(r"\{\{([^{}]+)\}\}", mot, s)
    for d in lock["doan"]:
        d["chu"], d["doc"] = thay(d.get("chu", "")), thay(d.get("doc", ""))
    for t in lock["lop"]:
        for c in t["clip"]:
            if c.get("chu"):
                c["chu"] = thay(c["chu"])
            if c.get("o"):
                c["o"] = {k: thay(v) for k, v in c["o"].items()}
    return lost


class Nha:
    def __init__(self, mat=None, may=None, tai=None):
        self.kho, self.khoa = Kho(), threading.RLock()
        self.mat, self.may, self.tai = mat, may, tai
        self.dang_mo: dict[str, Xuong] = {}
        self.cham = time.time()
        self.nen = {"ten": "", "tin": "", "chay": False, "loi": ""}
        self.ngung = threading.Event()
        self.goc = caidat.thu_muc_viec()

    # --- video ---
    def _o(self, name: str) -> Path:
        path = self.goc / name
        if not name or "/" in name or "\\" in name or name[:1] in "._" or not path.is_dir():
            raise Loi("Không thấy video này. Có thể nó đã bị đổi tên hoặc xoá.")
        return path

    def mo(self, name: str) -> Xuong:
        path = self._o(name)
        with self.khoa:
            if name not in self.dang_mo:
                self.dang_mo[name] = Xuong(path, self.mat, self.may, kho=self.kho, khoa_kho=self.khoa, tai=self.tai)
            x = self.dang_mo[name]
            x.mat, x.viec.mat = x.mat or self.mat, x.viec.mat or self.mat
            return x

    def _moi(self, name: str) -> Path:
        name, k, base = ten_sach(name), 2, ten_sach(name)
        while (self.goc / name).exists():
            name, k = f"{base} {k}", k + 1
        (self.goc / name).mkdir(parents=True)
        return self.goc / name

    def _ds(self, root: Path) -> list[dict]:
        out = []
        for p in root.iterdir() if root.is_dir() else []:
            if not p.is_dir() or p.name[:1] in "._":
                continue
            lock = p / "duyet.json"
            try:
                data = nang_cap(doc_json(lock)) if lock.exists() else {"doan": []}
            except Loi:
                continue
            film = p / "ban-dung.mp4"
            out.append({"ten": p.name, "duong": "/v/" + quote(p.name, safe=""), "luc": (lock if lock.exists() else p).stat().st_mtime, "giay": round(sum(dai(d) for d in data["doan"]), 1), "canh": len(data["doan"]),
                        "xuat": film.exists() and film.stat().st_mtime >= (lock.stat().st_mtime if lock.exists() else 0) - 1, "co_ban": film.exists(),
                        "o_trong": sorted({m.strip() for m in re.findall(r"\{\{([^{}]+)\}\}", json.dumps(data, ensure_ascii=False))})})
        return sorted(out, key=lambda x: -x["luc"])

    def trang_thai(self) -> dict:
        with self.khoa:
            c, folders = self.kho.dem(), {}
            for r in self.kho.db.execute("SELECT path,dur,speech,status,audio FROM video"):
                f = folders.setdefault(str(Path(r["path"]).parent), {"video": 0, "giay": 0.0, "chep": 0, "tieng": 0, "hong": 0})
                f["hong" if r["status"] == "hong" else "video"] += 1
                f["giay"] += r["dur"] or 0
                f["chep"] += int(bool(r["speech"]))
                f["tieng"] += int(bool(r["audio"]))
        set_ = caidat.doc()
        return {"video": self._ds(self.goc), "mau": self._ds(thu_muc_du_lieu() / "mau"), "kho": c, "thu_muc_viec": str(self.goc), "rieng_tu": set_["rieng_tu"], "kin": set_["kin"],
                "thu_muc": [{"duong": k, **v, "con": Path(k).is_dir(), "kin": caidat.la_kin(k, set_["kin"])} for k, v in sorted(folders.items())], "da_gui": caidat.da_gui(), "nhan_dien": caidat.nhan_dien(), "phong": self._phong(), "nen": self.tien_do()}

    @staticmethod
    def _phong() -> list[str]:
        from .chu import ds_phong
        return list(ds_phong())

    def tien_do(self) -> dict:
        return dict(self.nen)

    def anh(self, path: str) -> tuple[bytes, str] | None:
        if path == "logo":
            logo = caidat.tep_logo()
            return (logo.read_bytes(), "image/png") if logo else None
        kind, _, name = path.partition("/")
        root = {"v": self.goc, "m": thu_muc_du_lieu() / "mau"}.get(kind)
        lock = root / name / "duyet.json" if root and name and "/" not in name and "\\" not in name and name[:1] != "." else None
        if not lock or not lock.exists():
            return None
        for d in doc_json(lock)["doan"]:
            key = d.get("nguon") or (f"c{d['canh']}" if d.get("canh") else "")
            if key[:1] == "m":
                continue
            try:
                x = self.mo(name) if kind == "v" else Xuong(lock.parent, self.mat, self.may, kho=self.kho, khoa_kho=self.khoa)
                if data := x.anh(key):
                    return data, "image/jpeg"
            except Loi:
                continue
        return None

    # --- việc chạy nền: mỗi lúc một việc ---
    def _nen(self, name: str, f) -> dict:
        with self.khoa:
            if self.nen["chay"]:
                raise Loi(f"Đang làm: {self.nen['ten']}. Đợi xong hoặc bấm Dừng trước.")
            self.nen = {"ten": name, "tin": "Bắt đầu", "chay": True, "loi": ""}
        self.ngung.clear()

        def chay():
            wrong, say = "", ""
            try:
                say = f(lambda text: self.nen.update(tin=str(text))) or ""
            except Loi as error:
                wrong = str(error)
            except Exception as error:  # noqa: BLE001 - việc nền hỏng phải hiện ra trang, không được im lặng
                wrong = f"{type(error).__name__}: {error}"[:300]
            self.nen = {"ten": name, "tin": say or "Xong", "chay": False, "loi": wrong}
        threading.Thread(target=chay, daemon=True).start()
        return self.tien_do()

    def nap(self, folder: str, loi: bool, cho_phep_moi: bool = True) -> dict:
        path = Path(folder.strip().strip('"')).expanduser()
        if not folder.strip() or not path.is_dir():
            raise Loi(f"Không thấy thư mục {folder.strip() or '(trống)'}.")

        def lam(bao):
            from .nap import chep_loi, nap
            kho = Kho()  # kết nối riêng: người dùng vẫn tìm và dựng được trong lúc nạp
            try:
                if self.mat is None:
                    bao("Chuẩn bị mô hình nhìn hình (lần đầu tải khoảng 970 MB)")
                    from .mat import Mat
                    self.mat = Mat()
                c = nap(kho, path, self.mat, bao=bao, dung=self.ngung.is_set)
                with self.khoa:
                    self.kho._vec = None
                say = f"Đã đọc {c['moi']} video mới, {c['canh']} cảnh." + (f" {c['co_san'] + c['trung']} video đã có sẵn." if c["co_san"] + c["trung"] else "") + (f" {c['hong']} video không đọc được." if c["hong"] else "")
                if not c["tep"]:
                    return "Thư mục này không có video nào."
                if self.ngung.is_set():
                    return "Đã dừng. " + say + " Lần sau sẽ làm tiếp phần còn lại."
                if loi:
                    bao("Chuẩn bị phần chép lời")
                    n, _ = chep_loi(kho, self._tai(), str(path.resolve()).replace("%", ""), bao=bao, dung=self.ngung.is_set)
                    say += f" Chép lời {n} video."
                return say
            finally:
                kho.close()
        return self._nen(f"Nạp {path.name}", lam)

    def _tai(self):
        if self.tai is None:
            from .nghe import Tai
            self.tai = Tai()
        return self.tai

    def quen(self, folder: str) -> dict:
        """Bỏ một thư mục khỏi kho: xoá sạch ảnh nhỏ, vector, lời chép. Video gốc trên đĩa không bị đụng tới."""
        with self.khoa:
            ids = [r["id"] for r in self.kho.db.execute("SELECT id,path FROM video") if str(Path(r["path"]).parent) == folder]
            with self.kho.db:
                for key in ids:
                    self.kho._xoa_video(key)
            self.kho.db.execute("VACUUM")
            self.kho._vec = None
            for x in self.dang_mo.values():
                x.nguon.clear()
        shutil.rmtree(self.kho.folder / "xem", ignore_errors=True)
        return self.trang_thai()

    # --- mẫu ---
    def _chep(self, src: Path, dst: Path) -> None:
        shutil.copyfile(src / "duyet.json", dst / "duyet.json")
        for sub in ("tep", "nhac"):
            if (src / sub).is_dir():
                shutil.copytree(src / sub, dst / sub, dirs_exist_ok=True)

    def luu_mau(self, x: Xuong, name: str) -> dict:
        if not x.khoa()["doan"]:
            raise Loi("Video trống thì chưa làm mẫu được.")
        dst = thu_muc_du_lieu() / "mau" / ten_sach(name)
        if dst.exists():
            shutil.rmtree(dst)
        dst.mkdir(parents=True)
        self._chep(x.viec.folder, dst)
        return {**x.trang_thai(), "noi": f"Đã lưu mẫu “{dst.name}”. Dùng ở trang chủ."}

    def _mau(self, name: str) -> Path:
        path = thu_muc_du_lieu() / "mau" / name
        if not name or "/" in name or "\\" in name or name[:1] == "." or not (path / "duyet.json").exists():
            raise Loi("Không thấy mẫu này.")
        return path

    def hang_loat(self, mau: str, bang: str, xuat: bool) -> dict:
        """Mỗi hàng một video. Cột `ten` đặt tên; cột canh1, canh2... là câu tả để tìm cảnh thay vào vị trí đó; các cột khác thay vào {{tên cột}}."""
        src = self._mau(mau)
        _, rows = doc_bang(bang)

        def lam(bao):
            from .tim import CO_THAT, tim_hinh
            notes, made = [], 0
            for i, row in enumerate(rows, 1):
                if self.ngung.is_set():
                    break
                low = {k.casefold(): v for k, v in row.items()}
                bao(f"Video {i}/{len(rows)}")
                dst = self._moi(low.get("ten") or low.get("tên") or f"{mau} {i}")
                self._chep(src, dst)
                x = self.mo(dst.name)
                with self.khoa:
                    lock = x.khoa()
                    if lost := dien(lock, row):
                        notes.append(f"{dst.name}: không có cột {', '.join(sorted(lost))}")
                    used = set()
                    for k, text in low.items():
                        m = re.fullmatch(r"(?:canh|cảnh)\s*(\d+)", k)
                        if not m or not text or not 1 <= int(m[1]) <= len(lock["doan"]):
                            continue
                        d = lock["doan"][int(m[1]) - 1]
                        if self.mat is None:
                            from .mat import Mat
                            self.mat = Mat()
                        found = tim_hinh(self.kho, self.mat, [text], d["den"] - d["tu"], 1, tranh=used)
                        if not found or found[0]["tho"] < CO_THAT:
                            notes.append(f"{dst.name}: kho không có cảnh “{text[:40]}”")
                            continue
                        c = found[0]
                        used.add(c["canh"])
                        d.update({k2: c[k2] for k2 in ("canh", "video", "tep", "tu", "den", "loi")}, nguon=f"c{c['canh']}", ly_do=f"bảng: {text[:80]}", loai="hinh")
                    x.viec.ghi_khoa(lock)
                if any((d.get("doc") or "").strip() for d in lock["doan"]):
                    x.doc()
                if xuat:
                    bao(f"Xuất video {i}/{len(rows)}: {dst.name}")
                    notes += [f"{dst.name}: {w}" for w in x.xuat()["loi"]]
                made += 1
            return f"Đã làm {made} video" + (" và xuất xong" if xuat else "") + "." + (" Cần xem lại: " + "; ".join(notes[:12]) if notes else "")
        return self._nen(f"Làm hàng loạt từ mẫu {mau}", lam)

    def xuat_nhieu(self, names: list[str]) -> dict:
        todo = [n for n in names if self._o(n)]

        def lam(bao):
            notes = []
            for i, n in enumerate(todo, 1):
                if self.ngung.is_set():
                    return f"Đã dừng sau {i - 1} video."
                bao(f"Xuất {i}/{len(todo)}: {n}")
                notes += [f"{n}: {w}" for w in self.mo(n).xuat()["loi"]]
            return f"Đã xuất {len(todo)} video." + (" Cần xem lại: " + "; ".join(notes[:12]) if notes else "")
        return self._nen(f"Xuất {len(todo)} video", lam)

    @staticmethod
    def chon_thu_muc() -> dict:
        """Hộp chọn thư mục của hệ điều hành: trang web không được biết đường dẫn thật nên phải nhờ máy chủ mở."""
        code = ("import sys,tkinter as t;from tkinter import filedialog as f;r=t.Tk();r.withdraw();r.attributes('-topmost',True);"
                "sys.stdout.buffer.write((f.askdirectory(title='Chọn thư mục video') or '').encode('utf-8'))")
        try:
            done = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600, creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            return {"duong": ""}
        if done.returncode:
            raise Loi("Máy này không mở được hộp chọn thư mục. Dán đường dẫn vào ô bên cạnh.")
        return {"duong": done.stdout.decode("utf-8", "replace")}

    # --- lệnh từ trang ---
    def lam(self, name: str, body: bytes, server=None) -> dict:
        if name == "logo":
            return {**self.trang_thai(), "nhan_dien": caidat.ghi_logo(body)}
        x = json.loads(body or b"{}")
        if name == "tao":
            p = self._moi(str(x.get("ten") or time.strftime("Video %d-%m-%Y")))
            return {"duong": "/v/" + quote(p.name, safe="")}
        if name == "tu-mau":
            src = self._mau(str(x["mau"]))
            p = self._moi(str(x.get("ten") or x["mau"]))
            self._chep(src, p)
            return {"duong": "/v/" + quote(p.name, safe="")}
        if name == "nhan-ban":
            src = self._o(str(x["ten"]))
            if not (src / "duyet.json").exists():
                raise Loi("Video này còn trống.")
            self._chep(src, self._moi(src.name))
            return self.trang_thai()
        if name in ("doi-ten", "xoa"):
            src = self._o(str(x["ten"]))
            with self.khoa:
                self.dang_mo.pop(src.name, None)
                try:
                    if name == "doi-ten":
                        dst = self.goc / ten_sach(str(x["moi"]))
                        if dst.exists() and dst.name.casefold() != src.name.casefold():
                            raise Loi("Đã có video tên này.")
                        src.rename(dst)
                    else:
                        bin_ = self.goc / "_da-xoa"
                        bin_.mkdir(exist_ok=True)
                        src.rename(bin_ / f"{src.name} {time.strftime('%Y%m%d-%H%M%S')}")
                except OSError as error:
                    raise Loi("Video đang mở ở chương trình khác. Đóng nó rồi thử lại.") from error
            return self.trang_thai()
        if name == "xoa-mau":
            shutil.rmtree(self._mau(str(x["ten"])))
            return self.trang_thai()
        if name == "hang-loat":
            return self.hang_loat(str(x["mau"]), str(x["bang"]), bool(x.get("xuat")))
        if name == "xuat":
            return self.xuat_nhieu([str(n) for n in x["ten"]])
        if name == "nap":
            return self.nap(str(x["thu_muc"]), bool(x.get("loi")))
        if name == "dung":
            self.ngung.set()
            return self.tien_do()
        if name == "chon-thu-muc":
            return self.chon_thu_muc()
        if name == "quen":
            return self.quen(str(x["thu_muc"]))
        if name == "cai-dat":
            kin = [str(k) for k in x["kin"]][:500] if isinstance(x.get("kin"), list) else caidat.doc()["kin"]
            caidat.ghi(rieng_tu=bool(x.get("rieng_tu", caidat.doc()["rieng_tu"])), kin=kin)
            return self.trang_thai()
        if name == "nhan-dien":
            caidat.ghi_nhan_dien(x)
            return self.trang_thai()
        if name == "mo-thu-muc":
            path = self._o(str(x["ten"]))
            if sys.platform == "win32":
                subprocess.Popen(["explorer", str(path)])
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {}
        if name == "tat":
            if server:
                threading.Timer(.3, server.shutdown).start()
            return {}
        raise Loi("Không có lệnh này.")


def dang_chay(cong: int) -> bool:
    """CutOnce đã mở sẵn ở cổng này chưa (bấm biểu tượng lần hai thì chỉ mở lại trang)."""
    from urllib.request import urlopen
    try:
        with urlopen(f"http://127.0.0.1:{cong}/nha/tin", timeout=2) as r:
            return "chay" in json.loads(r.read())
    except (OSError, ValueError):
        return False


def mo_nha(cong: int = 8764, trinh_duyet: bool = True, tu_tat: bool = False) -> None:
    from .giong import MAY
    if dang_chay(cong):
        if trinh_duyet:
            webbrowser.open(f"http://127.0.0.1:{cong}/")
        return
    nha = Nha()
    nha.goc.mkdir(parents=True, exist_ok=True)
    try:
        server, url = tao_may_chu(None, cong, nha)
    except OSError:
        server, url = tao_may_chu(None, 0, nha)
    print(f"CutOnce: {url}  (Ctrl+C để đóng)")
    if trinh_duyet:
        threading.Timer(.3, webbrowser.open, [url]).start()

    def canh():
        # mở bằng biểu tượng thì không có cửa sổ nào để đóng: không còn trang nào mở và không có việc nền thì tự tắt
        vang = 0
        while True:
            time.sleep(60)
            vang = vang + 1 if time.time() - nha.cham > 600 and not nha.nen["chay"] else 0
            if vang >= 2:
                return server.shutdown()
    if tu_tat:
        threading.Thread(target=canh, daemon=True).start()
    try:
        server.serve_forever()
    finally:
        server.server_close()
        MAY.tat()
        nha.kho.close()
