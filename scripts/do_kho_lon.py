"""Đo tìm kiếm trên kho giả lập lớn: 2.000 video, 90.000 cảnh (vector ngẫu nhiên, chỉ đo tốc độ và dung lượng, không đo đúng sai)."""
import os, tempfile, time
from pathlib import Path
import numpy as np
from cutonce.kho import Kho
from cutonce.tim import tim_hinh, tim_loi

class Gia:
    ten = "gia"
    def chu(self, texts):
        v = np.random.default_rng(1).standard_normal((len(texts), 768)).astype("float32")
        return v / np.linalg.norm(v, axis=1, keepdims=True)

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        kho, rng = Kho(Path(tmp)), np.random.default_rng(0)
        fake = os.stat(__file__)
        t = time.time()
        for v in range(2000):
            vec = rng.standard_normal((45, 768)).astype("float32")
            vec /= np.linalg.norm(vec, axis=1, keepdims=True)
            shots = [dict(t0=i * 4.0, t1=i * 4 + 3.8, key_t=i * 4 + 2, sharp=100, bright=100, motion=.1, dhash=i, thumb=b"\xff" * 11000) for i in range(45)]
            kho.ghi_video(f"v{v}", Path(f"/kho/{v}.mp4"), fake, dict(dur=180, w=1920, h=1080, fps=30, audio=True), shots, vec)
            kho.ghi_loi(f"v{v}", [(i * 6.0, i * 6 + 5, f"câu số {i} của video {v} nói về đề tài {rng.integers(500)}") for i in range(30)])
        print(f"ghi 2.000 video / 90.000 cảnh / 60.000 câu: {time.time() - t:.0f} giây; tệp kho {sum(p.stat().st_size for p in Path(tmp).iterdir()) / 1e9:.2f} GB")
        kho.close(); kho = Kho(Path(tmp))
        t = time.time(); tim_hinh(kho, Gia(), ["a"], 2, 6); print(f"tìm theo hình lần đầu (nạp vector): {time.time() - t:.2f} giây")
        t = time.time(); [tim_hinh(kho, Gia(), ["a", "b"], 2, 6) for _ in range(12)]; print(f"các lần sau: {(time.time() - t) / 12 * 1000:.0f} ms mỗi nhịp")
        t = time.time(); tim_loi(kho, "đề tài 123", 3, 6); print(f"tìm theo lời: {(time.time() - t) * 1000:.0f} ms")
        kho.close()
