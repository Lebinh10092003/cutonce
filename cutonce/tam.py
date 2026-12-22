"""Ảnh ghép: nhiều cảnh trên một tấm, mỗi ô một số. AI xem một tấm thay vì xem hai chục video."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

O_RONG, O_CAO, COT, HANG, NHAN = 316, 238, 5, 4, 26
MOI_TAM = COT * HANG


def ghep(items: list[tuple[str, bytes | np.ndarray]], path: Path, cot: int = COT) -> None:
    hang = -(-len(items) // cot)
    sheet = np.full((hang * (O_CAO + NHAN + 4), cot * (O_RONG + 4), 3), 24, np.uint8)
    for i, (label, data) in enumerate(items):
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if isinstance(data, bytes) else data
        y, x = (i // cot) * (O_CAO + NHAN + 4), (i % cot) * (O_RONG + 4)
        cv2.putText(sheet, label, (x + 6, y + 20), cv2.FONT_HERSHEY_SIMPLEX, .68, (255, 255, 255), 2, cv2.LINE_AA)
        if img is None:
            continue
        s = min(O_RONG / img.shape[1], O_CAO / img.shape[0])
        img = cv2.resize(img, (max(1, int(img.shape[1] * s)), max(1, int(img.shape[0] * s))), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
        oy, ox = y + NHAN + (O_CAO - img.shape[0]) // 2, x + (O_RONG - img.shape[1]) // 2
        sheet[oy:oy + img.shape[0], ox:ox + img.shape[1]] = img
    ok, buf = cv2.imencode(".jpg", sheet, [cv2.IMWRITE_JPEG_QUALITY, 82])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(buf.tobytes())  # cv2.imwrite không ghi được đường dẫn có dấu trên Windows
