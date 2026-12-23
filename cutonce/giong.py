"""Giọng đọc tiếng Việt trên máy này: VieNeu-TTS (Apache-2.0). Nằm trong môi trường Python riêng vì nó kéo theo nhiều thư viện nặng;
không cài thì mọi phần khác của CutOnce vẫn chạy. Mỗi câu đọc một lần rồi nhớ theo nội dung."""
from __future__ import annotations

import atexit
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import wave
from pathlib import Path

import numpy as np

from .ban import dai
from .chung import NO_WINDOW, Loi, chay, thu_muc_du_lieu

MAC_DINH = "Hải Đăng"
GOI = ["vieneu>=3,<4", "tokenizers<1"]  # tokenizers 1.0 đổi cách gọi, VieNeu chưa theo kịp
HZ = 48000
NGHI = 0.12    # hai câu đọc cách nhau ít nhất chừng này


def python_giong() -> Path | None:
    if named := os.environ.get("CUTONCE_GIONG_PY"):
        return Path(named) if Path(named).exists() else None
    root = thu_muc_du_lieu() / "giong"
    return next((p for p in (root / "Scripts/python.exe", root / "bin/python") if p.exists()), None)


def cai(bao=print) -> None:
    root = thu_muc_du_lieu() / "giong"
    bao(f"Tạo môi trường giọng đọc ở {root} (khoảng 800 MB, cộng mô hình ở lần đọc đầu)")
    for cmd in ([sys.executable, "-m", "venv", root], [root / ("Scripts/python.exe" if os.name == "nt" else "bin/python"), "-m", "pip", "install", *GOI]):
        done = chay(cmd, 3600)
        if done.returncode:
            raise Loi("Cài giọng đọc không được: " + (done.stderr or done.stdout).decode("utf-8", "replace").strip()[-300:])


class May:
    """Một tiến trình con giữ mô hình trong bộ nhớ; tự tắt sau 5 phút không dùng để trả lại RAM."""

    def __init__(self):
        self.child = self.hen = None
        self.giong: list[dict] = []
        self.khoa = threading.Lock()
        atexit.register(self.tat)

    def _mo(self):
        if self.child and self.child.poll() is None:
            return
        python = python_giong()
        if not python:
            raise Loi("Chưa cài giọng đọc. Bấm “Cài giọng đọc” trong xưởng, hoặc chạy một lần: cutonce giong-cai")
        env = {**os.environ, "PYTHONUTF8": "1"}
        self.child = subprocess.Popen([str(python), "-I", "-X", "utf8", str(Path(__file__).with_name("giong_may.py"))], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, creationflags=NO_WINDOW, env=env)
        self.giong = self._nghe().get("giong", [])

    def _nghe(self) -> dict:
        line = self.child.stdout.readline()
        if not line:
            self.child = None
            raise Loi("Máy đọc dừng giữa chừng. Thử lại; nếu vẫn thế, chạy lại: cutonce giong-cai")
        return json.loads(line)

    def tat(self):
        if self.hen:
            self.hen.cancel()
        if self.child and self.child.poll() is None:
            self.child.kill()
        self.child = None

    def _tat_khi_ranh(self):
        with self.khoa:
            self.tat()

    def ds(self) -> list[dict]:
        with self.khoa:
            self._mo()
            self._hen()
            return self.giong

    def _hen(self):
        if self.hen:
            self.hen.cancel()
        self.hen = threading.Timer(300, self._tat_khi_ranh)
        self.hen.daemon = True
        self.hen.start()

    def doc(self, text: str, voice: str, out: Path) -> None:
        with self.khoa:
            self._mo()
            part = out.with_suffix(".tam.wav")
            self.child.stdin.write((json.dumps({"chu": text, "giong": voice, "ra": str(part)}) + "\n").encode())
            self.child.stdin.flush()
            back = self._nghe()
            self._hen()
            if not back["ok"]:
                raise Loi(f"Không đọc được câu “{text[:40]}”: {back['loi']}")
            os.replace(part, out)


MAY = May()


def tep_doc(folder: Path, text: str, voice: str) -> Path:
    return folder / "giong" / (hashlib.sha1(json.dumps([text.strip(), voice]).encode()).hexdigest()[:16] + ".wav")


def tieng(path: Path) -> np.ndarray:
    """Tiếng một kênh 48 kHz, cắt khoảng lặng hai đầu để phụ đề và nhịp cắt khớp lời."""
    with wave.open(str(path)) as w:
        if w.getsampwidth() != 2:
            raise Loi(f"{path.name} không phải WAV 16 bit")
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype("float32")[::w.getnchannels()] / 32768
        rate = w.getframerate()
    if rate != HZ:
        x = np.interp(np.arange(0, len(x), rate / HZ), np.arange(len(x)), x).astype("float32")
    loud = np.flatnonzero(np.abs(x) > 0.02 * max(1e-6, float(np.abs(x).max())))
    return x[max(0, loud[0] - 960): loud[-1] + 2400] if len(loud) else x


def doc_het(folder: Path, lock: dict, may=None, bao=lambda *_: None) -> int:
    """Đọc những câu chưa có tệp. Trả số câu vừa đọc."""
    voice = lock.get("giong") or MAC_DINH
    need = {t: tep_doc(folder, t, voice) for d in lock["doan"] if (t := (d.get("doc") or "").strip())}
    need = {t: p for t, p in need.items() if not p.exists()}
    (folder / "giong").mkdir(parents=True, exist_ok=True)
    for i, (text, path) in enumerate(need.items(), 1):
        bao(f"Đọc câu {i}/{len(need)}")
        (may or MAY).doc(text, voice, path)
    return len(need)


def lich(folder: Path, lock: dict) -> tuple[list[dict], list[int]]:
    """(câu nào phát lúc nào, những nhịp chưa có tiếng). Câu dài hơn cảnh thì tràn sang cảnh sau, câu kế chờ nó xong."""
    out, lost, at, free = [], [], 0.0, 0.0
    for d in lock["doan"]:
        secs = dai(d)
        if text := (d.get("doc") or "").strip():
            path = tep_doc(folder, text, lock.get("giong") or MAC_DINH)
            if path.exists():
                sound = tieng(path)
                start = max(at, free)
                out.append({"nhip": d["nhip"], "tu": start, "den": start + len(sound) / HZ, "chu": text, "tieng": sound, "tran": start + len(sound) / HZ > at + secs + .05})
                free = out[-1]["den"] + NGHI
            else:
                lost.append(d["nhip"])
        at += secs
    return out, lost


def nhom(words: list, chu=str) -> list[list]:
    """Mỗi cụm tối đa 3 chữ, 20 ký tự, không để một chữ đứng lẻ. `chu` lấy chữ từ một phần tử."""
    groups, k = [], 0
    while k < len(words):
        n = 3 if len(words) - k not in (2, 4) else 2
        while n > 1 and len(" ".join(chu(w) for w in words[k:k + n])) > 20:
            n -= 1
        groups.append(words[k:k + n])
        k += n
    return groups


def phu_de_goc(words: list[list]) -> list[tuple[float, float, str]]:
    """Phụ đề từ tiếng nói thật: mốc lấy từ từng chữ máy nghe được. Ngắt ở dấu câu và ở chỗ nghỉ hơn 0,6 giây."""
    out, part = [], []

    def xong():
        for g in nhom(part, lambda w: w[2]):
            out.append([g[0][0], g[-1][1], " ".join(w[2] for w in g).rstrip(",.;:…")])
        part.clear()
    for w in words:
        if part and w[0] - part[-1][1] > .6:
            xong()
        part.append(w)
        if re.search(r"[,.!?;:…]$", w[2]):
            xong()
    xong()
    for a, b in zip(out, out[1:]):       # chữ đứng tới khi chữ kế hiện, trừ khi người nói nghỉ lâu
        a[1] = b[0] if b[0] - a[1] < .6 else a[1] + .25
    return [(a, max(b, a + .12), s) for a, b, s in out if s]


def viet_srt(subs: list[tuple[float, float, str]]) -> str:
    """Gộp các cụm ngắn thành dòng dễ đọc, tối đa 42 ký tự, rồi ghi ra khuôn .srt."""
    rows = []
    for a, b, s in sorted(subs):
        if rows and not (s[:1].isupper() and len(rows[-1][2]) > 11) and a - rows[-1][1] < .35 and len(rows[-1][2]) + len(s) < 42 and b - rows[-1][0] < 5:
            rows[-1][1:] = [b, f"{rows[-1][2]} {s}"]
        else:
            rows.append([a, b, s])

    def moc(t: float) -> str:
        ms = round(t * 1000)
        return f"{ms // 3_600_000:02d}:{ms // 60_000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    return "".join(f"{i}\n{moc(a)} --> {moc(b)}\n{s}\n\n" for i, (a, b, s) in enumerate(rows, 1))


def doc_srt(text: str) -> list[dict]:
    """[{"bat", "dai", "chu"}] từ một tệp .srt hay .vtt."""
    out = []
    giay = lambda s: sum(float(x) * k for x, k in zip(reversed(s.replace(",", ".").split(":")), (1, 60, 3600)))
    for block in re.split(r"\n\s*\n", text.replace("\r", "").lstrip("\ufeff")):
        m = re.search(r"([\d:.,]+)\s*-->\s*([\d:.,]+)[^\n]*\n(.+)", block, re.S)
        if m:
            try:
                a, b = giay(m[1]), giay(m[2])
            except ValueError:
                continue
            line = re.sub(r"<[^>]+>|\{\\[^}]*\}", "", m[3]).strip()
            if line and b > a:
                out.append({"bat": round(a, 3), "dai": round(b - a, 3), "chu": line[:300]})
    return out[:1000]


def cum_chu(text: str) -> list[tuple[str, float]]:
    """Chia lời thành cụm phụ đề: theo dấu câu trước, rồi mỗi cụm tối đa 3 chữ, 20 ký tự, không để một chữ đứng lẻ. Kèm trọng số thời gian."""
    out = []
    for phrase in re.findall(r"[^,.!?;:…\n]+[,.!?;:…\n]*", text):
        words = phrase.split()
        if not words:
            continue
        groups = nhom(words)
        for i, g in enumerate(groups):
            line = " ".join(g)
            pause = (3.0 if re.search(r"[.!?…\n]$", line) else 1.5 if re.search(r"[,;:]$", line) else 0) if i == len(groups) - 1 else 0
            out.append((line.rstrip(",.;:…"), sum(len(w) for w in g) * .5 + len(g) * 2 + pause))
    if out:  # sau chữ cuối không còn khoảng nghỉ nào trong tệp tiếng
        out[-1] = (out[-1][0], out[-1][1] - (3.0 if re.search(r"[.!?…]\s*$", text) else 0))
    return out


def phu_de(rows: list[dict]) -> list[tuple[float, float, str]]:
    """Phụ đề theo giây của cả video. Thời điểm từng cụm ước theo độ dài chữ, không dò từng từ."""
    out = []
    for r in rows:
        parts = cum_chu(r["chu"])
        unit = (r["den"] - r["tu"]) / max(1e-6, sum(w for _, w in parts))
        t = r["tu"]
        for line, w in parts:
            out.append((round(t, 3), round(t + w * unit, 3), line))
            t += w * unit
    return out
