"""Kho: một tệp SQLite giữ mọi thứ máy đã biết về video nguồn. Video nguồn chỉ được đọc, không bao giờ bị sửa."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from pathlib import Path

import numpy as np

from .chung import khong_dau, thu_muc_du_lieu

SCHEMA = """
CREATE TABLE IF NOT EXISTS video(
  id TEXT PRIMARY KEY, path TEXT NOT NULL, size INTEGER, mtime REAL, dur REAL, w INTEGER, h INTEGER, fps REAL,
  audio INTEGER, status TEXT NOT NULL, err TEXT, speech INTEGER NOT NULL DEFAULT 0, at REAL);
CREATE INDEX IF NOT EXISTS video_path ON video(path);
CREATE TABLE IF NOT EXISTS shot(
  id INTEGER PRIMARY KEY, video TEXT NOT NULL REFERENCES video(id) ON DELETE CASCADE, n INTEGER, t0 REAL, t1 REAL, key_t REAL,
  sharp REAL, bright REAL, motion REAL, dhash INTEGER, vec BLOB, thumb BLOB);
CREATE INDEX IF NOT EXISTS shot_video ON shot(video, t0);
CREATE TABLE IF NOT EXISTS card(shot INTEGER PRIMARY KEY REFERENCES shot(id) ON DELETE CASCADE, model TEXT, json TEXT, at REAL);
CREATE TABLE IF NOT EXISTS speech(
  id INTEGER PRIMARY KEY, video TEXT NOT NULL REFERENCES video(id) ON DELETE CASCADE, t0 REAL, t1 REAL, text TEXT);
CREATE INDEX IF NOT EXISTS speech_video ON speech(video, t0);
CREATE VIRTUAL TABLE IF NOT EXISTS speech_fts USING fts5(text, content='');
CREATE TABLE IF NOT EXISTS ledger(at REAL, job TEXT, step TEXT, tool TEXT, model TEXT, tin INTEGER, tout INTEGER, tcache INTEGER, secs REAL, ok INTEGER);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
"""


def khoa_noi_dung(path: Path) -> str:
    """Nhận ra tệp bằng nội dung (cỡ + 64 KB đầu + 64 KB cuối), cùng cách tính với VideoStudio (library.ts contentKey):
    đổi tên hay chuyển thư mục vẫn là tệp cũ, không phải đọc lại. Chỉ tải 128 KB khi tệp nằm trên ổ đám mây."""
    size = path.stat().st_size
    digest = hashlib.sha1(f"{size}|".encode())
    with open(path, "rb") as file:
        digest.update(file.read(min(65_536, size)))
        if size > 131_072:
            file.seek(size - 65_536)
            digest.update(file.read(65_536))
    return digest.hexdigest()[:24]


def chia_tu(t0: float, t1: float, text: str) -> list:
    """Lời chép bằng bản cũ chỉ có mốc cả câu: chia cho từng chữ theo độ dài."""
    words = text.split()
    size, at, out = sum(len(w) + 2 for w in words) or 1, t0, []
    for w in words:
        end = at + (t1 - t0) * (len(w) + 2) / size
        out.append([round(at, 3), round(end, 3), w])
        at = end
    return out


class Kho:
    def __init__(self, folder: Path | None = None):
        self.folder = Path(folder or thu_muc_du_lieu())
        self.folder.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.folder / "kho.sqlite", timeout=60, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA foreign_keys=ON;" + SCHEMA)
        if "words" not in {r[1] for r in self.db.execute("PRAGMA table_info(speech)")}:
            with self.db:
                self.db.execute("ALTER TABLE speech ADD COLUMN words TEXT")
        self._vec = None

    def close(self):
        self.db.close()

    # --- nạp ---
    def da_co(self, key: str):
        return self.db.execute("SELECT * FROM video WHERE id=?", (key,)).fetchone()

    def theo_duong_dan(self, path: Path, size: int, mtime: float):
        return self.db.execute("SELECT * FROM video WHERE path=? AND size=? AND mtime=? AND status='xong'",
                               (str(path), size, mtime)).fetchone()

    def ghi_video(self, key: str, path: Path, stat, info: dict, shots: list[dict], vecs) -> None:
        """Cả video vào trong một giao dịch: bị ngắt giữa chừng thì coi như chưa nạp, lần sau làm lại đúng video đó."""
        with self.db:
            # đọc lại một video đã có: chỉ thay phần cảnh, lời đã chép (tốn nhiều giờ máy) được giữ
            self.db.execute("DELETE FROM card WHERE shot IN (SELECT id FROM shot WHERE video=?)", (key,))
            self.db.execute("DELETE FROM shot WHERE video=?", (key,))
            self.db.execute("""INSERT INTO video VALUES(?,?,?,?,?,?,?,?,?,?,?,0,?) ON CONFLICT(id) DO UPDATE SET path=excluded.path, size=excluded.size,
                mtime=excluded.mtime, dur=excluded.dur, w=excluded.w, h=excluded.h, fps=excluded.fps, audio=excluded.audio, status='xong', err=NULL, at=excluded.at""", (
                key, str(path), stat.st_size, stat.st_mtime, info["dur"], info["w"], info["h"], info["fps"], int(info["audio"]),
                "xong", None, time.time()))
            self.db.executemany(
                "INSERT INTO shot(video,n,t0,t1,key_t,sharp,bright,motion,dhash,vec,thumb) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                [(key, i + 1, s["t0"], s["t1"], s["key_t"], s["sharp"], s["bright"], s["motion"], s["dhash"],
                  None if vecs is None else vecs[i].astype("float16").tobytes(), s["thumb"]) for i, s in enumerate(shots)])
        self._vec = None

    def ghi_hong(self, key: str, path: Path, stat, reason: str) -> None:
        with self.db:
            self._xoa_video(key)
            self.db.execute("INSERT INTO video(id,path,size,mtime,status,err,at) VALUES(?,?,?,?,?,?,?)",
                            (key, str(path), stat.st_size, stat.st_mtime, "hong", reason[:300], time.time()))

    def doi_cho(self, key: str, path: Path, stat) -> None:
        with self.db:
            self.db.execute("UPDATE video SET path=?, size=?, mtime=? WHERE id=?", (str(path), stat.st_size, stat.st_mtime, key))

    def _xoa_video(self, key: str) -> None:
        self._xoa_loi(key)
        self.db.execute("DELETE FROM card WHERE shot IN (SELECT id FROM shot WHERE video=?)", (key,))
        self.db.execute("DELETE FROM shot WHERE video=?", (key,))
        self.db.execute("DELETE FROM video WHERE id=?", (key,))

    def _xoa_loi(self, key: str) -> None:
        for row in self.db.execute("SELECT id,text FROM speech WHERE video=?", (key,)).fetchall():
            self.db.execute("INSERT INTO speech_fts(speech_fts,rowid,text) VALUES('delete',?,?)", (row["id"], khong_dau(row["text"])))
        self.db.execute("DELETE FROM speech WHERE video=?", (key,))

    def ghi_loi(self, key: str, segments: list[tuple[float, float, str]]) -> None:
        with self.db:
            self._xoa_loi(key)
            for t0, t1, text, *words in segments:
                row = self.db.execute("INSERT INTO speech(video,t0,t1,text,words) VALUES(?,?,?,?,?)", (key, t0, t1, text, json.dumps(words[0], ensure_ascii=False) if words else None)).lastrowid
                self.db.execute("INSERT INTO speech_fts(rowid,text) VALUES(?,?)", (row, khong_dau(text)))
            self.db.execute("UPDATE video SET speech=1 WHERE id=?", (key,))

    def cau(self, key: str) -> list[dict]:
        """Lời của một video theo câu, mỗi câu có mốc từng chữ: [{"id", "t0", "t1", "tu": [[t0, t1, chữ], ...]}]."""
        return [{"id": r["id"], "t0": r["t0"], "t1": r["t1"], "tu": json.loads(r["words"]) if r["words"] else chia_tu(r["t0"], r["t1"], r["text"])}
                for r in self.db.execute("SELECT * FROM speech WHERE video=? ORDER BY t0", (key,))]

    def sua_cau(self, row_id: int, words: list) -> None:
        old = self.db.execute("SELECT text FROM speech WHERE id=?", (row_id,)).fetchone()
        text = " ".join(w[2] for w in words if w[2])
        with self.db:
            self.db.execute("INSERT INTO speech_fts(speech_fts,rowid,text) VALUES('delete',?,?)", (row_id, khong_dau(old["text"])))
            self.db.execute("UPDATE speech SET text=?, words=? WHERE id=?", (text, json.dumps(words, ensure_ascii=False), row_id))
            self.db.execute("INSERT INTO speech_fts(rowid,text) VALUES(?,?)", (row_id, khong_dau(text)))

    # --- tìm ---
    def vectors(self):
        """(mã cảnh, ma trận đơn vị) của cả kho, nạp một lần vào bộ nhớ."""
        if self._vec is None:
            rows = self.db.execute("SELECT id, vec FROM shot WHERE vec IS NOT NULL ORDER BY id").fetchall()
            ids = np.fromiter((r["id"] for r in rows), dtype="int64", count=len(rows))
            mat = (np.frombuffer(b"".join(r["vec"] for r in rows), dtype="float16").reshape(len(rows), -1).astype("float32")
                   if rows else np.zeros((0, 1), "float32"))
            self._vec = ids, mat
        return self._vec

    def canh(self, ids) -> dict[int, sqlite3.Row]:
        ids = [int(i) for i in ids if i is not None]
        found = {}
        for start in range(0, len(ids), 500):
            part = ids[start:start + 500]
            for row in self.db.execute(
                    f"""SELECT s.*, v.path, v.dur, v.w, v.h, v.audio, c.json AS card FROM shot s JOIN video v ON v.id=s.video
                        LEFT JOIN card c ON c.shot=s.id WHERE s.id IN ({','.join('?' * len(part))})""", part):
                found[row["id"]] = row
        return found

    def loi_trong(self, video: str, t0: float, t1: float) -> str:
        return " ".join(r["text"] for r in self.db.execute(
            "SELECT text FROM speech WHERE video=? AND t1>? AND t0<? ORDER BY t0", (video, t0 + .1, t1 - .1)))

    # --- thẻ và sổ ---
    def ghi_the(self, cards: dict[int, dict], model: str) -> None:
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO card VALUES(?,?,?,?)",
                                [(shot, model, json.dumps(card, ensure_ascii=False), time.time()) for shot, card in cards.items()])

    def ghi_so(self, **k) -> None:
        with self.db:
            self.db.execute("INSERT INTO ledger VALUES(?,?,?,?,?,?,?,?,?,?)", (
                time.time(), k.get("job"), k["step"], k["tool"], k.get("model"), k.get("tin", 0), k.get("tout", 0),
                k.get("tcache", 0), k.get("secs", 0), int(k.get("ok", True))))

    def dem(self) -> dict:
        one = lambda sql: self.db.execute(sql).fetchone()[0] or 0
        return {"video": one("SELECT count(*) FROM video WHERE status='xong'"), "hong": one("SELECT count(*) FROM video WHERE status='hong'"),
                "gio": one("SELECT sum(dur) FROM video WHERE status='xong'") / 3600, "canh": one("SELECT count(*) FROM shot"),
                "the": one("SELECT count(*) FROM card"), "chep_loi": one("SELECT count(*) FROM video WHERE speech=1")}

    def meta(self, key: str, value: str | None = None):
        if value is not None:
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (key, value))
            return value
        row = self.db.execute("SELECT v FROM meta WHERE k=?", (key,)).fetchone()
        return row["v"] if row else None
