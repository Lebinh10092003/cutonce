"""Đoạn đồ hoạ viết bằng HTML, dựng bằng seek2mp4 (Tong Duc Thanh Nam, Apache-2.0, https://github.com/TongDucThanhNam/seek2mp4).
seek2mp4 chạy trang KHÔNG có lớp bảo vệ của trình duyệt, nên ở đây chỉ nhận tệp .html nằm trong thư mục việc, không nhận địa chỉ web."""
from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path

from .chung import Loi, chay

BAN = "0.2.9"  # ghim đúng bản đã thử


def trang(folder: Path, name: str) -> Path:
    root = folder.resolve()
    page = (root / name).resolve()
    if "://" in name or not page.is_relative_to(root) or page.suffix.lower() not in (".html", ".htm"):
        raise Loi(f"trang phải là tệp .html nằm trong {folder}, không phải '{name}'")
    if not page.is_file():
        raise Loi(f"Không thấy {page}")
    return page


def dau_van(page: Path) -> str:
    """Đổi trang hay bất cứ tệp nào cạnh nó (ảnh, css) thì dựng lại."""
    digest = hashlib.sha1()
    for file in sorted(p for p in page.parent.rglob("*") if p.is_file())[:500]:
        digest.update(f"{file.relative_to(page.parent)}|".encode() + file.read_bytes())
    return digest.hexdigest()[:16]


def dung_trang(page: Path, size: tuple[int, int], fps: int, secs: float, out: Path) -> None:
    npx = shutil.which("npx")
    if not npx:
        raise Loi("Đoạn HTML cần Node.js 20 trở lên. Cài Node rồi chạy: npx -y seek2mp4@" + BAN + " setup")
    env = {k: v for k, v in os.environ.items() if "KEY" not in k.upper() and "TOKEN" not in k.upper() and "SECRET" not in k.upper()}
    done = chay([npx, "-y", f"seek2mp4@{BAN}", "render", page, "-o", out, "--width", size[0], "--height", size[1], "--fps", fps,
                 "--duration", f"{secs:.3f}", "--allow-static"], 1800, env=env)
    if done.returncode or not out.exists():
        text = (done.stderr + done.stdout).decode("utf-8", "replace").strip()
        raise Loi(f"Chưa cài seek2mp4. Chạy một lần: npx -y seek2mp4@{BAN} setup" if "SETUP_REQUIRED" in text else f"seek2mp4 không dựng được {page.name}: {text[-250:]}")
