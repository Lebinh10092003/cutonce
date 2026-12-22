import subprocess
import sys

import cv2
import numpy as np
import pytest

from cutonce.kho import Kho

MAU = {"đỏ": "red", "xanh lá": "green", "xanh dương": "blue", "vàng": "yellow"}


class MatGia:
    """Mắt giả: vector là màu trung bình, câu tả là tên màu. Đủ để thử mọi thứ quanh mô hình mà không phải tải mô hình."""
    ten = "gia"
    BGR = {"đỏ": (0, 0, 255), "xanh lá": (0, 128, 0), "xanh dương": (255, 0, 0), "vàng": (0, 255, 255)}

    @staticmethod
    def _vec(bgr):
        v = np.asarray(bgr, "float32") + 1
        return v / np.linalg.norm(v)

    def hinh(self, images):
        return np.stack([self._vec(cv2.mean(i)[:3]) for i in images])

    def chu(self, texts):
        return np.stack([self._vec(self.BGR[t]) for t in texts])


def lam_video(path, colours, secs=2, size="320x180", sound=True):
    """Video mỗi `secs` giây một màu, có hoạ tiết chuyển động để không bị coi là hình đứng."""
    inputs, parts = [], []
    for i, c in enumerate(colours):
        inputs += ["-f", "lavfi", "-i", f"color={c}:s={size}:r=30:d={secs},drawbox=x='mod(t*60,200)':y=40:w=30:h=30:color=gray:t=fill,noise=alls=12:allf=t"]
        parts.append(f"[{i}:v]")
    inputs += ["-f", "lavfi", "-i", f"sine=440:d={secs * len(colours)}"] if sound else []
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", f"{''.join(parts)}concat=n={len(colours)}[v]", "-map", "[v]",
                    *(["-map", f"{len(colours)}:a", "-c:a", "aac"] if sound else []), "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)


@pytest.fixture
def mat():
    return MatGia()


@pytest.fixture
def kho(tmp_path, monkeypatch):
    monkeypatch.setenv("CUTONCE_DIR", str(tmp_path / "kho"))
    monkeypatch.setenv("CUTONCE_CPU", "1")
    k = Kho()
    yield k
    k.close()


@pytest.fixture
def nguon(tmp_path):
    folder = tmp_path / "Nguồn quay 'thử'"
    folder.mkdir()
    lam_video(folder / "Ngày 1.mp4", ["red", "green"])
    lam_video(folder / "Ngày 2.mp4", ["blue", "yellow", "red"])
    return folder


@pytest.fixture
def cli_gia(tmp_path, monkeypatch):
    """Đặt claude/agy giả vào PATH. Mỗi lần gọi ghi lại tham số, stdin và môi trường rồi trả câu kế tiếp trong danh sách."""
    if sys.platform == "win32":
        pytest.skip("lệnh giả viết cho Linux/macOS")
    import json
    import os
    folder = tmp_path / "bin"
    folder.mkdir()

    def dat(tool, answers):
        (folder / f"{tool}.json").write_text(json.dumps(answers))
        exe = folder / tool
        exe.write_text(f"""#!{sys.executable}
import json, os, sys
base = {str(folder / tool)!r}
answers = json.load(open(base + ".json"))
log = base + ".log"
n = len(open(log).readlines()) if os.path.exists(log) else 0
stdin = "" if sys.stdin.isatty() or {tool!r} == "agy" else sys.stdin.read()
open(log, "a").write(json.dumps({{"args": sys.argv[1:], "stdin": stdin, "env": dict(os.environ), "cwd": os.getcwd()}}) + "\\n")
print(json.dumps(answers[min(n, len(answers) - 1)]))
""")
        exe.chmod(0o755)

    def goi(tool):
        log = folder / f"{tool}.log"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}/usr/bin{os.pathsep}/bin{os.pathsep}{os.path.dirname(__import__('shutil').which('ffmpeg'))}")
    dat.goi = goi
    return dat
