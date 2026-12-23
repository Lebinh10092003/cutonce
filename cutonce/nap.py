"""Nạp kho: chỉ làm phần chưa có, bị ngắt thì chạy lại là làm tiếp."""
from __future__ import annotations

import shutil
import sqlite3
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

import cv2
import numpy as np

from .chung import Loi
from .kho import Kho, khoa_noi_dung
from .quet import BAN_DOC, doc, liet_ke


def _vector(mat, shots: list[dict]):
    parts = []
    for start in range(0, len(shots), 32):
        parts.append(mat.hinh([cv2.imdecode(np.frombuffer(s["jpg"], np.uint8), cv2.IMREAD_COLOR) for s in shots[start:start + 32]]))
    return np.concatenate(parts)


def nap(kho: Kho, folder: Path, mat, luong: int = 2, lai_hong: bool = False, bao=print, ky: bool = False, dung=lambda: False) -> dict:
    """`mat` là Mat (hay thứ có .hinh/.ten). Giải mã chạy song song, phần tính vector một chỗ để không tranh card."""
    folder = Path(folder).resolve()
    if not folder.exists():
        raise Loi(f"Không thấy {folder}")
    if (old := kho.meta("mat")) and old != mat.ten:
        raise Loi(f"Kho này lập bằng mô hình {old}, không trộn được với {mat.ten}. Dùng một CUTONCE_DIR khác.")
    kho.meta("mat", mat.ten)
    if kho.meta("doc") != BAN_DOC:
        with kho.db:
            old_count = kho.db.execute("UPDATE video SET status='cu' WHERE status='xong'").rowcount
        kho.meta("doc", BAN_DOC)
        if old_count:
            bao(f"Cách đọc đã nâng cấp: {old_count} video trong kho sẽ được đọc lại khi gặp trong thư mục nạp. Lời đã chép được giữ.")
    files = liet_ke(folder)
    begun = time.time()
    count = {"tep": len(files), "moi": 0, "co_san": 0, "trung": 0, "hong": 0, "canh": 0, "giay_video": 0.0}
    todo, taken = [], set()
    for path in files:
        try:
            stat = path.stat()
            # đường dẫn, cỡ và giờ sửa còn nguyên: không mở tệp (quan trọng khi kho nằm trên Google Drive)
            if kho.theo_duong_dan(path, stat.st_size, stat.st_mtime):
                count["co_san"] += 1
                continue
            key = khoa_noi_dung(path)
        except OSError as error:
            count["hong"] += 1
            bao(f"HỎNG {path.name}: {error}")
            continue
        old = kho.da_co(key)
        if key in taken:
            count["trung"] += 1
        elif old and old["status"] == "xong":
            if Path(old["path"]).exists():
                count["trung"] += 1
            else:
                kho.doi_cho(key, path, stat)
                count["co_san"] += 1
        elif old and old["status"] == "hong" and not lai_hong:
            count["hong"] += 1
        else:
            taken.add(key)
            todo.append((key, path, stat))
    done = 0
    with ThreadPoolExecutor(max(1, luong)) as pool:
        queue = iter(todo)
        running = {}

        def them():
            # chỉ đưa vào vài việc một lúc: khung hình của cả kho không nằm chờ trong bộ nhớ
            while not dung() and len(running) < max(1, luong) + 1 and (item := next(queue, None)):
                running[pool.submit(doc, item[1], ky)] = item
        them()
        while running:
            for future in wait(running, return_when=FIRST_COMPLETED).done:
                key, path, stat = running.pop(future)
                done += 1
                try:
                    info, shots = future.result()
                    if shutil.disk_usage(kho.folder).free < 500_000_000:
                        raise sqlite3.OperationalError("còn dưới 500 MB trống")
                    if not shots:
                        raise Loi("không có cảnh nào đủ dài")
                    kho.ghi_video(key, path, stat, info, shots, _vector(mat, shots))
                    count["moi"] += 1
                    count["canh"] += len(shots)
                    count["giay_video"] += info["dur"]
                    bao(f"[{done}/{len(todo)}] {path.name}: {len(shots)} cảnh, {info['dur']:.0f} giây")
                except (sqlite3.Error, MemoryError) as error:
                    raise Loi(f"Không ghi được vào kho ({error}). Kiểm chỗ trống trên đĩa rồi chạy lại: phần đã xong được giữ.") from error
                except Exception as error:  # noqa: BLE001 - một video hỏng không được làm dừng cả kho
                    kho.ghi_hong(key, path, stat, str(error))
                    count["hong"] += 1
                    bao(f"[{done}/{len(todo)}] HỎNG {path.name}: {error}")
            them()
    count["giay_lam"] = time.time() - begun
    return count


def chep_loi(kho: Kho, tai, chi: str | None = None, language: str | None = "vi", bao=print, dung=lambda: False) -> tuple[int, int]:
    """(số video chép được, số video hỏng)"""
    rows = kho.db.execute("SELECT id,path FROM video WHERE status='xong' AND audio=1 AND speech=0 AND path LIKE ? ORDER BY path",
                          (f"%{chi or ''}%",)).fetchall()
    bad = 0
    for i, row in enumerate(rows, 1):
        if dung():
            return i - 1 - bad, bad
        try:
            found = tai.chep(Path(row["path"]), language)
            kho.ghi_loi(row["id"], found)
            bao(f"[{i}/{len(rows)}] {Path(row['path']).name}: {len(found)} câu")
        except sqlite3.Error as error:
            raise Loi(f"Không ghi được vào kho ({error}). Kiểm chỗ trống trên đĩa rồi chạy lại.") from error
        except Exception as error:  # noqa: BLE001
            bad += 1
            bao(f"[{i}/{len(rows)}] HỎNG {Path(row['path']).name}: {error}")
    return len(rows) - bad, bad
