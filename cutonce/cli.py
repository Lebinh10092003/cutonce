"""Dòng lệnh: cutonce (trang chủ) | nap | loi | tim | dan-y | chon | duyet | doc | dung | xuong | so"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .chung import Loi, dong_ho, thu_muc_du_lieu
from .kho import Kho


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="cutonce", description="Đọc kho video một lần, tìm cảnh theo nghĩa, chọn một lượt, dựng.")
    s = p.add_subparsers(dest="lenh", required=True)
    a = s.add_parser("nap", help="đọc video mới trong một thư mục (chạy lại là làm tiếp)")
    a.add_argument("thu_muc", type=Path)
    a.add_argument("--luong", type=int, default=2, help="số video giải mã cùng lúc (ổ mạng: 1)")
    a.add_argument("--lai-hong", action="store_true", help="thử lại các video lần trước bị hỏng")
    a.add_argument("--ky", action="store_true", help="giải mã mọi khung thay vì đọc khung khoá trước: chậm hơn khoảng 3 lần")
    a = s.add_parser("loi", help="chép lời các video chưa chép")
    a.add_argument("--chi", help="chỉ những đường dẫn có chữ này")
    a.add_argument("--model", help="mô hình Whisper (mặc định: turbo khi có card, small khi không)")
    a.add_argument("--tieng", default="vi", help="mã ngôn ngữ, hoặc 'tu-dong'")
    a = s.add_parser("tim", help="tìm cảnh, không tốn token")
    a.add_argument("cau", nargs="+", help="câu tả cảnh; nhiều câu cùng tả một cảnh thì để riêng trong ngoặc kép")
    a.add_argument("--loi", action="store_true", help="tìm trong lời nói thay vì trong hình")
    a.add_argument("--de-nham", nargs="+", default=[], help="câu tả cảnh trông giống mà không phải cảnh cần tìm")
    a.add_argument("--so", type=int, default=10)
    a.add_argument("--giay", type=float, default=1.0, help="cảnh phải dài ít nhất chừng này")
    a.add_argument("--json", action="store_true")
    a = s.add_parser("dan-y", help="AI viết dàn ý từ yêu cầu (hoặc bạn tự viết dan-y.json)")
    a.add_argument("viec", type=Path)
    a.add_argument("de_bai")
    a.add_argument("--giay", type=float, default=30)
    a = s.add_parser("chon", help="tìm ứng viên, AI xem ảnh ghép, chọn một lượt, ra bảng để duyệt")
    a.add_argument("viec", type=Path)
    a.add_argument("--so", type=int, default=6, choices=range(2, 13), metavar="2-12", help="số ứng viên mỗi nhịp")
    a.add_argument("--khong-ai", action="store_true", help="chỉ dùng điểm máy, 0 token")
    a.add_argument("--chi-tim", action="store_true", help="dừng sau khi tìm ứng viên và ghép ảnh (để AI trong phiên chat tự xem và chọn)")
    a.add_argument("--dung-chon", type=Path, help="dùng bản chọn đã viết sẵn (JSON {chon:[{nhip,chinh,du_phong,ly_do}]})")
    for q in (s.choices["dan-y"], a):
        q.add_argument("--nao", default="claude,agy", help="AI lập dàn ý và chọn, theo thứ tự ưu tiên")
        q.add_argument("--model-claude")
        q.add_argument("--model-agy")
    a.add_argument("--mat", default="agy,claude", help="AI nhìn ảnh ghép, theo thứ tự ưu tiên")
    a = s.add_parser("duyet", help="khoá bản chọn; đổi cảnh bằng --doi 3=3c 5=bo")
    a.add_argument("viec", type=Path)
    a.add_argument("--doi", nargs="*", default=[])
    a = s.add_parser("dung", help="dựng bản đã duyệt (chỉ làm lại đoạn bị đổi) rồi tự kiểm")
    a.add_argument("viec", type=Path)
    a.add_argument("--thu", action="store_true", help="bản xem thử nửa cỡ, nhanh; dùng cho mọi lần sửa")
    a.add_argument("--giong", type=Path, help="tệp giọng đọc")
    a.add_argument("--nhac", type=Path, help="tệp nhạc nền")
    a.add_argument("--lufs", type=float, default=-12)
    a = s.add_parser("xuong", help="mở xưởng chỉnh sửa trong trình duyệt: xem, cắt, đổi cảnh, chữ, giọng đọc, phụ đề, nhạc, xuất")
    a.add_argument("viec", type=Path)
    a.add_argument("--cong", type=int, default=8765)
    a.add_argument("--khong-mo", action="store_true", help="không tự mở trình duyệt")
    a = s.add_parser("doc", help="đọc thành tiếng các lời thuyết minh (trường doc) của bản đã duyệt")
    a.add_argument("viec", type=Path)
    s.add_parser("giong-cai", help="cài giọng đọc tiếng Việt VieNeu-TTS, chạy một lần")
    s.add_parser("so", help="kho có gì, đã tốn bao nhiêu token cho từng việc")
    a = s.add_parser("nha", help="mở trang chủ trong trình duyệt (cũng là lệnh mặc định khi gõ mỗi chữ cutonce)")
    a.add_argument("--cong", type=int, default=8764)
    a.add_argument("--khong-mo", action="store_true", help="không tự mở trình duyệt")
    a.add_argument("--tu-tat", action="store_true", help="tự đóng khi không còn trang nào mở")
    s.add_parser("ffmpeg", help="tải FFmpeg vào thư mục của CutOnce (Windows)")
    args = p.parse_args(argv if argv is not None else sys.argv[1:] or ["nha"])
    if args.lenh in ("nha", "ffmpeg"):
        return _mo_dau(args)
    kho = Kho()
    try:
        if args.lenh == "xuong":
            from .xuong import mo
            mo(args.viec, args.cong, not args.khong_mo)
            return 0
        if args.lenh == "giong-cai":
            from .giong import cai
            cai()
            print("XONG. Mở lại xưởng là có giọng đọc.")
            return 0
        return _lam(args, kho)
    except Loi as error:
        print(f"LỖI: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Đã dừng. Phần đã xong được giữ; chạy lại lệnh này là làm tiếp.", file=sys.stderr)
        return 130
    finally:
        kho.close()


def _mo_dau(args) -> int:
    """Hai lệnh chạy trước khi mở kho. Mở bằng biểu tượng thì không có cửa sổ lệnh: lỗi phải hiện thành hộp thông báo."""
    import shutil

    from .caidat import tai_ffmpeg
    from .chung import FFMPEG, thu_muc_du_lieu
    an = sys.stderr is None
    if an:  # pythonw không có chỗ in ra, thư viện nào in cũng sẽ hỏng: ghi vào tệp nhật ký
        sys.stdout = sys.stderr = open(thu_muc_du_lieu() / "nhat-ky.txt", "w", encoding="utf-8", buffering=1)  # noqa: SIM115
    try:
        if args.lenh == "ffmpeg":
            print(f"XONG: {tai_ffmpeg()}")
            return 0
        if not shutil.which(FFMPEG):
            tai_ffmpeg()
            import subprocess
            return subprocess.call([sys.executable, "-m", "cutonce", *sys.argv[1:]])  # mở lại để nhận bản vừa tải
        from .nha import mo_nha
        mo_nha(args.cong, not args.khong_mo, args.tu_tat)
        return 0
    except KeyboardInterrupt:
        return 0
    except Exception as error:  # noqa: BLE001
        if not isinstance(error, Loi) and not an:
            raise
        print(f"{type(error).__name__}: {error}", file=sys.stderr) if an else None
        if not an:
            print(f"LỖI: {error}", file=sys.stderr)
        elif sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, str(error), "CutOnce", 0x10)
        return 1


def _doi(items: list[str]) -> dict[int, str]:
    out = {}
    for item in items:
        beat, _, code = item.partition("=")
        if not beat.isdigit() or not code:
            raise Loi(f"--doi nhận dạng 3=3c hoặc 3=bo, không phải '{item}'")
        out[int(beat)] = code.lower()
    return out


def _lam(args, kho: Kho) -> int:
    from .viec import Viec
    if args.lenh == "nap":
        from .mat import Mat
        from .nap import nap
        c = nap(kho, args.thu_muc, Mat(), args.luong, args.lai_hong, ky=args.ky)
        speed = c["giay_video"] / c["giay_lam"] if c["giay_video"] else 0
        print(f"XONG: {c['moi']} video mới, {c['canh']} cảnh; {c['co_san']} đã có sẵn, {c['trung']} tệp trùng, {c['hong']} hỏng. "
              f"{c['giay_lam']:.0f} giây" + (f" (nhanh gấp {speed:.0f} lần thời lượng video)" if speed else ""))
        return 0
    if args.lenh == "loi":
        from .nap import chep_loi
        from .nghe import Tai
        n, bad = chep_loi(kho, Tai(args.model), args.chi, None if args.tieng == "tu-dong" else args.tieng)
        print(f"XONG: chép lời {n} video" + (f", {bad} hỏng" if bad else ""))
        return 1 if bad and not n else 0
    if args.lenh == "tim":
        from .mat import Mat
        from .tim import CO_THAT, tim_hinh, tim_loi
        found = tim_loi(kho, " ".join(args.cau), args.giay, args.so) if args.loi else tim_hinh(kho, Mat(), args.cau, args.giay, args.so, de_nham=args.de_nham)
        if args.json:
            print(json.dumps(found, ensure_ascii=False, indent=1))
        else:
            for c in found:
                print(f"{c['diem']:>6} {dong_ho(c['tu'])}-{dong_ho(c['den'])} {c['tep']}" + (f"  “{c['loi'][:90]}”" if c["loi"] else ""))
            if found and not args.loi and max(c["tho"] for c in found) < CO_THAT:
                print("Lưu ý: kho nhiều khả năng KHÔNG CÓ cảnh này. Trên đây chỉ là những cảnh gần nhất.")
            if not found:
                print("Không thấy cảnh nào." + (" Đã chạy 'cutonce loi' chưa?" if args.loi and not kho.dem()["chep_loi"] else ""))
        return 0
    if args.lenh == "so":
        c = kho.dem()
        print(f"Kho {thu_muc_du_lieu()}: {c['video']} video, {c['gio']:.1f} giờ, {c['canh']} cảnh, {c['the']} cảnh có thẻ AI, {c['chep_loi']} video đã chép lời, {c['hong']} hỏng")
        for r in kho.db.execute("SELECT job,step,tool,count(*) n,sum(tin) tin,sum(tcache) tc,sum(tout) tout,sum(secs) secs,sum(1-ok) bad FROM ledger GROUP BY job,step,tool ORDER BY max(at)"):
            bad = f" ({r['bad']} hỏng)" if r["bad"] else ""
            print(f"  {r['job']} · {r['step']} · {r['tool']}: {r['n']} lần gọi{bad}, vào {r['tin']:,} (+{r['tc']:,} đọc từ bộ đệm), ra {r['tout']:,} token, {r['secs']:.0f} giây")
        for r in kho.db.execute("SELECT path,err FROM video WHERE status='hong' LIMIT 20"):
            print(f"  hỏng: {r['path']}: {r['err']}")
        return 0
    if args.lenh == "dan-y":
        v = Viec(kho, args.viec)
        data = v.viet_dan_y(args.de_bai, args.giay, args.nao.split(","), {"claude": args.model_claude, "agy": args.model_agy})
        for i, b in enumerate(data["nhip"], 1):
            print(f"{i:>2}. {b['giay']:g}s [{b['loai']}] {b['y']}")
        print(f"Xem và sửa: {v.tep('dan-y.json')}")
        return 0
    if args.lenh == "chon":
        from .mat import Mat
        v = Viec(kho, args.viec, Mat())
        models = {"claude": args.model_claude, "agy": args.model_agy}
        if args.dung_chon:
            v.nhan_chon(args.dung_chon)
        else:
            if not args.khong_ai:
                v.ngoai_ai()
            v.ung_vien(args.so)
            if args.chi_tim:
                print(v.de_chon())
                return 0
            if not args.khong_ai:
                v.xem(args.mat.split(","), models)
            v.chon(None if args.khong_ai else args.nao.split(","), models)
        print(v.tom_tat())
        print(f"Mở để duyệt: {v.tep('bang-chon.html')}")
        return 0
    if args.lenh == "duyet":
        lock = Viec(kho, args.viec).duyet(_doi(args.doi))
        print(f"Đã khoá {len(lock['doan'])} đoạn, {sum(d['den'] - d['tu'] for d in lock['doan']):.1f} giây. Xem thử: cutonce dung \"{args.viec}\" --thu")
        for d in lock["doan"]:
            if d["doi_diem_vao"]:
                print(f"  nhịp {d['nhip']}: dời điểm vào {d['doi_diem_vao']:+.2f} giây cho nét hơn")
        return 0
    if args.lenh == "doc":
        from .giong import doc_het
        v = Viec(kho, args.viec)
        if not v.tep("duyet.json").exists():
            raise Loi("Chưa duyệt bản chọn nào.")
        print(f"XONG: đọc {doc_het(v.folder, json.loads(v.tep('duyet.json').read_text(encoding='utf-8')), bao=print)} câu mới")
        return 0
    from .dung import dung
    done = dung(Viec(kho, args.viec), args.giong, args.nhac, args.lufs, thu=args.thu)
    print(f"XONG {done['tep']}: {done['giay_video']} giây, làm mới {done['lam_moi']} đoạn, dùng lại {done['dung_lai']} đoạn, {done['giay_lam']} giây")
    for wrong in done["loi"]:
        print(f"CẦN SỬA: {wrong}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
