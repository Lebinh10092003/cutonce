"""Đo phần tách cảnh: nối các clip thật thành video có chỗ cắt biết trước, rồi so. python scripts/do_tach_canh.py <thư mục clip> <thư mục tạm>"""
import random, subprocess, sys
from pathlib import Path
from cutonce.quet import do, doc, liet_ke

clips, tmp = liet_ke(Path(sys.argv[1]).resolve()), Path(sys.argv[2]).resolve()
tmp.mkdir(parents=True, exist_ok=True)
random.seed(7)
hit = lost = extra = bleed = 0
for v in range(6):
    out = tmp / f"noi-{v}.mp4"
    parts, at, cuts = [], 0.0, []
    for i, c in enumerate(random.sample(clips, 20)):
        n = min(random.randint(38, 125), int(do(c)["dur"] * 25) - 2)
        p = tmp / f"p{v}-{i}.mp4"
        if not p.exists():
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", c, "-frames:v", str(n), "-an", "-vf", "scale=1280:720,setsar=1,fps=25", "-c:v", "libx264", "-preset", "ultrafast", p], check=True)
        parts.append(f"file '{p.name}'\n")
        at += n / 25
        cuts.append(at)
    (tmp / "l.txt").write_text("".join(parts))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-i", tmp / "l.txt", "-c", "copy", out], check=True)
    _, shots = doc(out)
    cuts = cuts[:-1]
    gaps = [(a["t1"], b["t0"]) for a, b in zip(shots, shots[1:]) if b["t0"] - a["t1"] > .005]
    for c in cuts:
        ok = any(a - .12 <= c <= b + .12 for a, b in gaps)
        hit += ok
        lost += not ok
    extra += sum(not any(a - .12 <= c <= b + .12 for c in cuts) for a, b in gaps)
    # cảnh dính khung của cảnh bên: một chỗ cắt thật nằm lọt trong cảnh
    bleed += sum(any(s["t0"] + .001 < c < s["t1"] - .001 for c in cuts) for s in shots)
print(f"{hit + lost} chỗ cắt thật: thấy {hit} ({hit / (hit + lost):.0%}), sót {lost}, báo thừa {extra}, cảnh dính khung của cảnh bên {bleed}")
