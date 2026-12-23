"""Những thứ mọi phần cùng dùng: thư mục dữ liệu, chạy lệnh, chữ tiếng Việt không dấu."""
from __future__ import annotations

import json
import os
import subprocess
import unicodedata
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Loi(Exception):
    """Lỗi nói được bằng lời cho người dùng; dòng lệnh in ra và thoát mã 1."""


def thu_muc_du_lieu() -> Path:
    if named := os.environ.get("CUTONCE_DIR"):
        return Path(named)
    base = os.environ.get("LOCALAPPDATA")
    return Path(base) / "CutOnce" if base else Path.home() / ".cutonce"


def _cong_cu(name: str) -> str:
    """Biến môi trường, rồi bản CutOnce tự tải, rồi bản trong PATH."""
    if named := os.environ.get(f"{name.upper()}_PATH"):
        return named
    own = thu_muc_du_lieu() / "ffmpeg" / f"{name}.exe"
    return str(own) if own.exists() else name


FFMPEG, FFPROBE = _cong_cu("ffmpeg"), _cong_cu("ffprobe")


def khong_dau(text: str) -> str:
    """"Đội cờ" -> "doi co". Chữ đ không tách được bằng Unicode nên phải đổi riêng."""
    flat = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(ch for ch in flat if not unicodedata.combining(ch)).lower()


def chay(cmd: list, timeout: float = 3600, **kw) -> subprocess.CompletedProcess:
    try:
        return subprocess.run([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=timeout, creationflags=NO_WINDOW, **kw)
    except FileNotFoundError as error:
        raise Loi(f"Máy này thiếu {cmd[0]}. Cài rồi mở lại cửa sổ lệnh.") from error


def doc_json(path: Path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError as error:
        raise Loi(f"Không thấy tệp {path}") from error
    except ValueError as error:
        raise Loi(f"{path} không phải JSON đúng: {error}") from error


def ghi_json(path: Path, data) -> None:
    """Ghi ra tệp tạm rồi đổi tên: mất điện giữa chừng không làm hỏng tệp cũ."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".tam")
    part.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(part, path)


def dong_ho(seconds: float) -> str:
    return f"{int(seconds // 60):02d}:{seconds % 60:04.1f}"
