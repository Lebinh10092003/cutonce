"""So lối đọc khung khoá với giải mã đủ, trên bản chép có khung khoá đều 1 giây (như điện thoại, máy quay).
python scripts/do_khung_khoa.py <thư mục video có đáp án của do_tach_canh/do_chuyen_mo hoặc clip thường> <thư mục tạm>"""
import subprocess, sys, time
from pathlib import Path
from cutonce.quet import do, doc, khoa_day, liet_ke, moc_khoa

src, tmp = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
tmp.mkdir(parents=True, exist_ok=True)
tong = {False: [0, 0], True: [0, 0]}
for f in liet_ke(src):
    out, fps = tmp / (f.stem + ".mp4"), round(do(f)["fps"])
    if not out.exists():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f, "-an", "-c:v", "libx264", "-preset", "veryfast", "-g", str(fps),
                        "-keyint_min", str(fps), "-sc_threshold", "0", out], check=True)
    assert khoa_day(moc_khoa(out), do(out)["dur"]), out
    for ky in (True, False):
        t = time.time()
        shots = doc(out, ky)[1]
        tong[ky][0] += time.time() - t
        tong[ky][1] += len(shots)
for ky, name in ((True, "giải mã đủ"), (False, "khung khoá")):
    print(f"{name}: {tong[ky][0]:.1f} giây, {tong[ky][1]} đoạn")
