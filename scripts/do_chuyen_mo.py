"""Đo phần tách cảnh khi chuyển cảnh mờ dần: ghép clip thật bằng xfade 1 giây (đáp án biết trước) rồi đếm đoạn trộn hai nội dung.
python scripts/do_chuyen_mo.py <thư mục clip> <thư mục tạm>"""
import random, subprocess, sys
from pathlib import Path
from cutonce.quet import do, doc, liet_ke

random.seed(3)
clips = [c for c in liet_ke(Path(sys.argv[1]).resolve()) if do(c)["dur"] >= 5]
random.shuffle(clips)
tmp = Path(sys.argv[2]).resolve()
tmp.mkdir(parents=True, exist_ok=True)
mixed = total = seen = parts = 0
for v in range(5):
    cs, out = clips[v * 10:v * 10 + 10], tmp / f"m{v}.mp4"
    ls = [round(random.uniform(2.5, 4.8), 1) for _ in cs]
    if not out.exists():
        inp, f = [], []
        for i, (c, l) in enumerate(zip(cs, ls)):
            inp += ["-t", str(l), "-i", str(c)]
            f.append(f"[{i}:v]scale=640:360,setsar=1,fps=25,settb=1/25,format=yuv420p[a{i}]")
        last, at = "a0", ls[0]
        for i in range(1, 10):
            f.append(f"[{last}][a{i}]xfade=duration=1:offset={at - 1:.2f}[x{i}]")
            last = f"x{i}"
            at += ls[i] - 1
        subprocess.run(["ffmpeg", "-v", "error", "-y", *inp, "-filter_complex", ";".join(f), "-map", f"[{last}]", "-c:v", "libx264", "-preset", "ultrafast", out], check=True)
    pure, t = [], 0
    for i, l in enumerate(ls):
        pure.append((t + (1 if i else 0), t + l - (1 if i < 9 else 0)))
        t += l - 1
    _, shots = doc(out)
    total += len(shots)
    mixed += sum(sum(min(s["t1"], q) - max(s["t0"], p) > .3 for p, q in pure) > 1 for s in shots)
    seen += sum(any(p <= s["key_t"] <= q for s in shots) for p, q in pure)
    parts += len(pure)
print(f"{total} đoạn, {mixed} đoạn trộn hai nội dung; {seen}/{parts} nội dung có ảnh đại diện sạch")
