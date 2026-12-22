"""Đo phần tìm cảnh trên bộ có nhãn UCF101-subset (405 clip, 10 loại hành động): precision@5, @10 với câu tả tiếng Việt và tiếng Anh.
Chạy: CUTONCE_DIR=<kho đã nạp bộ này> python scripts/do_tim.py"""
from pathlib import Path
from cutonce.kho import Kho
from cutonce.mat import Mat
from cutonce.tim import tim_hinh

CAU = {"ApplyEyeMakeup": ("một người đang kẻ mắt, trang điểm mắt", "a person applying eye makeup"),
       "ApplyLipstick": ("một người đang tô son môi", "a person applying lipstick"),
       "Archery": ("một người đang bắn cung", "a person shooting a bow and arrow"),
       "BabyCrawling": ("em bé đang bò trên sàn", "a baby crawling on the floor"),
       "BalanceBeam": ("vận động viên thể dục trên cầu thăng bằng", "a gymnast on a balance beam"),
       "BandMarching": ("đội kèn diễu hành trên đường", "a marching band parading"),
       "BaseballPitch": ("cầu thủ ném bóng chày", "a baseball pitcher throwing"),
       "Basketball": ("người chơi ném bóng vào rổ", "a person shooting a basketball"),
       "BasketballDunk": ("cầu thủ úp rổ trong trận bóng rổ", "a basketball player dunking"),
       "BenchPress": ("người đàn ông nằm đẩy tạ", "a man doing bench press")}

if __name__ == "__main__":
    kho, mat, tong = Kho(), Mat(), {}
    for nhan, (vi, en) in CAU.items():
        row = []
        for ten, texts in (("việt", [vi]), ("anh", [en]), ("cả hai", [vi, en])):
            got = [Path(c["tep"]).parent.name for c in tim_hinh(kho, mat, texts, 1.0, 10)]
            p5, p10 = (sum(g == nhan for g in got[:k]) / k for k in (5, 10))
            tong.setdefault(ten, []).append((p5, p10))
            row.append(f"{ten} {p5:.0%}/{p10:.0%}")
        print(f"{nhan:16}", "  ".join(row))
    for ten, v in tong.items():
        print(f"TRUNG BÌNH {ten}: đúng {sum(a for a, _ in v) / len(v):.0%} trong 5 cảnh đầu, {sum(b for _, b in v) / len(v):.0%} trong 10 cảnh đầu")
