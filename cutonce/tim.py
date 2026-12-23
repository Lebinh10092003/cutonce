"""Tìm cảnh: theo hình (câu tả tiếng Việt hoặc tiếng Anh) và theo lời nói. Chạy bằng code, không tốn token nào."""
from __future__ import annotations

import re

import numpy as np

from .chung import khong_dau
from .kho import Kho

TOI = 14.0          # sáng trung bình dưới mức này coi như màn đen
NHAM = 0.5          # trừ bao nhiêu điểm của "cảnh dễ nhầm" (đo ở docs/KET-QUA-DO.md: 0.5 tốt nhất, 1.0 là quá tay)
CO_THAT = 0.10      # điểm tho cao nhất dưới mức này: kho nhiều khả năng không có cảnh cần tìm (docs/KET-QUA-DO.md)
GIONG_NHAU = 0.95   # hai ảnh giống tới mức này là một cảnh (đo trên ảnh thật: cùng cú máy 0.94-0.96, khác người 0.83-0.93)


def bien(kho: Kho, shot) -> tuple[float, float]:
    """Hai đầu của cú máy liền chứa cảnh này: các cửa sổ chia ra từ một cú máy dài nối sát nhau nên được lấy lấn sang."""
    rows = kho.db.execute("SELECT id,t0,t1 FROM shot WHERE video=? ORDER BY t0", (shot["video"],)).fetchall()
    at = next(i for i, r in enumerate(rows) if r["id"] == shot["id"])
    a = b = at
    while a > 0 and abs(rows[a - 1]["t1"] - rows[a]["t0"]) < .005:
        a -= 1
    while b + 1 < len(rows) and abs(rows[b]["t1"] - rows[b + 1]["t0"]) < .005:
        b += 1
    return rows[a]["t0"], rows[b]["t1"]


def cua_so(key_t: float, t0: float, t1: float, need: float) -> tuple[float, float] | None:
    """Đoạn dài `need` giây quanh ảnh đại diện, nằm trọn trong cú máy."""
    if t1 - t0 < need - 0.034:
        return None
    start = min(max(key_t - need / 2, t0), max(t0, t1 - need))
    return round(start, 3), round(min(start + need, t1), 3)


def tim_hinh(kho: Kho, mat, texts: list[str], need: float = 1.0, so: int = 6, moi_video: int = 2, tranh=(), trong: str = "",
             de_nham=(), loc: set[str] | None = None) -> list[dict]:
    """`de_nham`: câu tả những cảnh trông giống mà KHÔNG phải cảnh cần tìm, ví dụ tìm úp rổ thì ghi "ném rổ ở sân tập"."""
    ids, mat_vec = kho.vectors()
    if not len(ids) or not texts:
        return []
    tho = (mat_vec @ mat.chu(list(texts)).T).max(1)

    def cham(lines):
        # mỗi câu tả có mức điểm riêng: chuẩn hoá trong kho rồi mới lấy trung bình
        raw = mat_vec @ mat.chu(list(lines)).T
        return ((raw - raw.mean(0)) / (raw.std(0) + 1e-6)).mean(1)
    score = cham(texts) - (NHAM * cham(de_nham) if de_nham else 0)
    picked, kept_vecs, per_video, avoid = [], [], {}, set(tranh)
    order = np.argsort(-score)
    if loc is not None:
        # bỏ cảnh ngoài phạm vi trước khi duyệt: thư mục nhỏ trong kho lớn vẫn đủ ứng viên
        ok = np.fromiter((r["id"] for r in kho.db.execute("SELECT id,video FROM shot") if r["video"] in loc), "int64")
        order = order[np.isin(ids[order], ok)]
    # lượt đầu giữ đa dạng nguồn; kho chỉ có vài video dài (livestream) thì lượt sau nới ra cho đủ ứng viên
    for limit in dict.fromkeys((moi_video, max(moi_video, so))):
        for start in range(0, min(len(order), 4200), 200):
            part = order[start:start + 200]
            rows = kho.canh(ids[part])
            for i in part:
                row = rows[int(ids[i])]
                if row["id"] in avoid or row["bright"] < TOI or per_video.get(row["video"], 0) >= limit:
                    continue
                if trong and khong_dau(trong) not in khong_dau(row["path"]):
                    continue
                if kept_vecs and float(np.max(np.stack(kept_vecs) @ mat_vec[i])) > GIONG_NHAU:
                    continue
                span = cua_so(row["key_t"], *bien(kho, row), need)
                if span is None or any(p["video"] == row["video"] and p["tu"] < span[1] and p["den"] > span[0] for p in picked):
                    continue
                avoid.add(row["id"])
                per_video[row["video"]] = per_video.get(row["video"], 0) + 1
                kept_vecs.append(mat_vec[i])
                picked.append({"canh": row["id"], "video": row["video"], "tep": row["path"], "tu": span[0], "den": span[1],
                               "diem": round(float(score[i]), 2), "tho": round(float(tho[i]), 3), "loi": kho.loi_trong(row["video"], *span)[:160]})
                if len(picked) >= so:
                    return sorted(picked, key=lambda c: -c["diem"])
    return sorted(picked, key=lambda c: -c["diem"])


def tim_loi(kho: Kho, text: str, need: float = 0, so: int = 6, moi_video: int = 3, loc: set[str] | None = None) -> list[dict]:
    words = list(dict.fromkeys(w for w in re.split(r"[^a-z0-9]+", khong_dau(text)) if w))
    if not words:
        return []
    rows = kho.db.execute(
        """SELECT s.*, v.path, v.dur, bm25(speech_fts) AS rank FROM speech_fts JOIN speech s ON s.id=speech_fts.rowid JOIN video v ON v.id=s.video
           WHERE speech_fts MATCH ? ORDER BY rank LIMIT ?""", (" OR ".join(f'"{w}"' for w in words), 200 if loc is None else 20_000)).fetchall()
    if loc is not None:
        rows = [r for r in rows if r["video"] in loc]
    exact = set(re.findall(r"\w+", text.lower()))
    rows.sort(key=lambda r: r["rank"] - len(exact & set(re.findall(r"\w+", r["text"].lower()))))  # đúng cả dấu thì đứng trước
    out, per_video = [], {}
    for row in rows:
        said = set(re.split(r"[^a-z0-9]+", khong_dau(row["text"])))
        count = sum(w in said for w in words)
        hit = count / len(words)
        # bỏ dấu thì "cờ" và "cô" như nhau: một từ khớp lẻ chưa nói lên gì khi câu tìm có từ hai từ
        if hit < 0.5 or count < min(2, len(words)) or per_video.get(row["video"], 0) >= moi_video:
            continue
        # đủ câu trọn vẹn: lấy thêm câu kế cho tới khi đủ thời lượng, không cắt giữa câu
        t1, said_text = row["t1"], row["text"]
        for nxt in kho.db.execute("SELECT t0,t1,text FROM speech WHERE video=? AND t0>=? ORDER BY t0 LIMIT 8", (row["video"], row["t1"] - .01)):
            if t1 - row["t0"] >= need * 0.8 or nxt["t0"] - t1 > 1.2:
                break
            t1, said_text = nxt["t1"], f"{said_text} {nxt['text']}"
        if any(o["video"] == row["video"] and o["tu"] < t1 and o["den"] > row["t0"] for o in out):
            continue
        shot = kho.db.execute("SELECT id FROM shot WHERE video=? ORDER BY abs((t0+t1)/2-?) LIMIT 1", (row["video"], (row["t0"] + t1) / 2)).fetchone()
        if not shot:
            continue
        per_video[row["video"]] = per_video.get(row["video"], 0) + 1
        out.append({"canh": shot["id"], "video": row["video"], "tep": row["path"], "tu": round(max(0, row["t0"] - .2), 3),
                    "den": round(min(row["dur"], t1 + .25), 3), "diem": round(hit * 3 - row["rank"] / 10, 2), "loi": said_text[:240]})
        if len(out) >= so:
            break
    return out
