import shutil

import numpy as np
from conftest import lam_video

from cutonce.chung import khong_dau
from cutonce.nap import nap
from cutonce.quet import doc, tach_canh
from cutonce.tim import tim_hinh, tim_loi


def im(*_):
    pass


def test_bo_dau_ca_chu_d():
    assert khong_dau("Đội Cờ đỏ") == "doi co do"


def test_tach_canh_dung_cho_va_khong_dinh_canh_ben(nguon):
    info, shots = doc(nguon / "Ngày 2.mp4")
    assert info["audio"] and len(shots) == 3
    for shot, (a, b) in zip(shots, [(0, 2), (2, 4), (4, 6)]):
        assert a <= shot["t0"] < a + .2 and b - .25 < shot["t1"] <= b + .02


def test_may_lia_deu_khong_bi_tinh_la_doi_canh():
    assert tach_canh(np.array([0] + [.35] * 20)) == []
    assert tach_canh(np.array([0, .02, .03, .9, .02, .01, .02])) == [3]


def test_nap_lai_khong_doc_lai_va_nhan_ra_ban_sao(kho, mat, nguon):
    first = nap(kho, nguon, mat, bao=im)
    assert (first["moi"], first["canh"]) == (2, 5)
    shutil.copy(nguon / "Ngày 1.mp4", nguon / "bản sao.mp4")
    again = nap(kho, nguon, mat, bao=im)
    assert (again["moi"], again["co_san"], again["trung"]) == (0, 2, 1)


def test_doi_ten_thu_muc_thi_van_la_video_cu(kho, mat, nguon):
    nap(kho, nguon, mat, bao=im)
    moved = nguon.with_name("đã chuyển")
    nguon.rename(moved)
    again = nap(kho, moved, mat, bao=im)
    assert again["moi"] == 0 and again["co_san"] == 2
    assert all(str(moved) in r[0] for r in kho.db.execute("SELECT path FROM video"))


def test_mot_video_hong_khong_dung_ca_kho(kho, mat, nguon):
    (nguon / "a-hong.mp4").write_bytes(b"khong phai video" * 100)
    c = nap(kho, nguon, mat, bao=im)
    assert (c["moi"], c["hong"]) == (2, 1)
    assert kho.dem()["hong"] == 1


def test_tim_theo_hinh_ra_dung_canh(kho, mat, nguon):
    nap(kho, nguon, mat, bao=im)
    best = tim_hinh(kho, mat, ["xanh dương"], 1.5, 1)[0]
    assert best["tep"].endswith("Ngày 2.mp4") and best["den"] <= 2.0 and abs(best["den"] - best["tu"] - 1.5) < .01
    assert tim_hinh(kho, mat, ["xanh dương"], 5, 3) == []  # không cảnh nào dài 5 giây


def test_tim_loi_khong_dau_khop_ca_tu(kho, mat, nguon):
    nap(kho, nguon, mat, bao=im)
    a, b = [r[0] for r in kho.db.execute("SELECT id FROM video ORDER BY path")]
    kho.ghi_loi(a, [(0.2, 1.5, "Lá cờ đỏ tung bay"), (1.6, 3.0, "Cả trường cùng hát")])
    kho.ghi_loi(b, [(0.5, 2.0, "Công trường đang thi công, cô giáo đi qua")])
    assert [c["tep"][-9:] for c in tim_loi(kho, "co do")] == ["Ngày 1.mp4"[-9:]]
    assert tim_loi(kho, "lá cờ", need=2.5)[0]["loi"].endswith("cùng hát")
    kho.ghi_loi(a, [(0, 1, "nội dung mới")])  # chép lại thì lời cũ không còn tìm ra
    assert tim_loi(kho, "tung bay") == []


def test_video_doc_quay_dung_chieu(kho, tmp_path):
    lam_video(tmp_path / "doc.mp4", ["red"], size="180x320", sound=False)
    info, shots = doc(tmp_path / "doc.mp4")
    assert (info["w"], info["h"], info["audio"]) == (180, 320, False) and len(shots) == 1


def test_kho_chi_co_mot_video_dai_van_du_ung_vien(kho, mat, tmp_path):
    lam_video(tmp_path / "live.mp4", ["red", "green", "blue", "yellow", "white", "gray"], secs=1)
    nap(kho, tmp_path / "live.mp4", mat, bao=im)
    found = tim_hinh(kho, mat, ["đỏ"], .7, 4)
    assert len(found) == 4 and found[0]["tu"] < 1


def test_canh_de_nham_bi_day_xuong(kho, mat, nguon):
    nap(kho, nguon, mat, bao=im)
    plain = tim_hinh(kho, mat, ["vàng"], 1, 5)
    less = tim_hinh(kho, mat, ["vàng"], 1, 5, de_nham=["đỏ"])
    rank = lambda items: [i for i, c in enumerate(items) if c["tep"].endswith("Ngày 2.mp4") and c["tu"] >= 4 or c["tep"].endswith("Ngày 1.mp4") and c["den"] <= 2]
    assert less[0]["canh"] == plain[0]["canh"]
    assert min(rank(less)) >= min(rank(plain))


def test_chuyen_canh_mo_dan_duoc_tach_theo_noi_dung(tmp_path):
    import subprocess
    out = tmp_path / "mo.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=red:s=320x180:r=30:d=4", "-f", "lavfi", "-i", "color=blue:s=320x180:r=30:d=4",
                    "-filter_complex", "xfade=duration=1.5:offset=2.5", "-pix_fmt", "yuv420p", out], check=True)
    _, shots = doc(out)
    assert any(s["t1"] <= 3.6 for s in shots) and any(s["t0"] >= 2.9 for s in shots)
    assert not any(s["t0"] < 2 and s["t1"] > 4.5 for s in shots)


def test_nang_cap_cach_doc_giu_loi_da_chep(kho, mat, nguon):
    nap(kho, nguon, mat, bao=im)
    vid = kho.db.execute("SELECT id FROM video ORDER BY path").fetchone()[0]
    kho.ghi_loi(vid, [(0.2, 1.5, "lá cờ đỏ tung bay")])
    kho.meta("doc", "1")
    again = nap(kho, nguon, mat, bao=im)
    assert again["moi"] == 2 and kho.dem()["video"] == 2
    assert len(tim_loi(kho, "lá cờ đỏ")) == 1
    assert nap(kho, nguon, mat, bao=im)["moi"] == 0


def test_chinh_diem_cat_tranh_khung_nhoe_va_khong_ra_khoi_canh(kho, mat, tmp_path):
    import subprocess
    from cutonce.net import ba_khung, chinh_diem_cat
    out = tmp_path / "nhoe.mp4"
    # 1,2 giây đầu nhoè, sau đó nét
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=4", "-vf", "gblur=sigma=14:enable='lt(t,1.2)'",
                    "-pix_fmt", "yuv420p", out], check=True)
    nap(kho, out, mat, bao=im)
    row = kho.db.execute("SELECT id,video FROM shot ORDER BY t1 DESC").fetchone()
    old = {"canh": row["id"], "video": row["video"], "tep": str(out), "tu": 0.6, "den": 2.1}
    new = chinh_diem_cat(kho, old)
    assert 1.1 <= new["tu"] <= 1.7 and abs((new["den"] - new["tu"]) - 1.5) < .01 and new["den"] <= 4
    frames = ba_khung([old])[0]
    assert len(frames) == 3 and all(f.shape[1] == 512 for f in frames)


def test_cu_may_ngan_khong_bi_chia_vun():
    from cutonce.quet import tach_noi_dung
    a, b = (np.eye(288, dtype="float32")[k] for k in (0, 1))
    feats = [(a, np.zeros((9, 16, 3), "float32"))] * 4 + [(b, np.full((9, 16, 3), 200, "float32"))] * 6
    assert tach_noi_dung(feats, 0, 10) == [(0, 10, False)]


def _khoa_deu(src, out, giay=1):
    import subprocess
    g = str(30 * giay)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-c:v", "libx264", "-g", g, "-keyint_min", g, "-sc_threshold", "0",
                    "-pix_fmt", "yuv420p", str(out)], check=True)
    return out


def test_doc_khung_khoa_cat_dung_cho_nhu_giai_ma_du(tmp_path):
    from cutonce import quet
    lam_video(tmp_path / "a.mp4", ["red"], secs=8)
    lam_video(tmp_path / "b.mp4", ["blue"], secs=7)
    import subprocess
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp_path / "a.mp4"), "-i", str(tmp_path / "b.mp4"), "-filter_complex",
                    "[0:v]trim=0:7.4,setpts=PTS-STARTPTS[a];[a][1:v]concat=n=2[v]", "-map", "[v]", str(tmp_path / "ab.mp4")], check=True)
    f = _khoa_deu(tmp_path / "ab.mp4", tmp_path / "k.mp4")
    marks, info = quet.moc_khoa(f), quet.do(f)
    assert quet.khoa_day(marks, info["dur"])
    rows = list(quet.khung_thua(f, info, marks))
    assert len({id(r[1]) for r in rows}) < len(rows) / 2          # phần lớn là khung mượn
    assert all(b[0] > a[0] for a, b in zip(rows, rows[1:]))       # thời gian luôn tiến
    for ky in (True, False):
        shots = doc(f, ky)[1]
        assert len(shots) == 2
        assert shots[0]["t1"] <= 7.4 <= shots[1]["t0"] and shots[1]["t0"] - shots[0]["t1"] < 0.5
        assert all(s["t0"] <= s["key_t"] <= s["t1"] for s in shots)


def test_khung_khoa_thua_thot_hay_moc_sai_thi_giai_ma_du(tmp_path, monkeypatch):
    from cutonce import quet
    lam_video(tmp_path / "a.mp4", ["red", "blue"], secs=4)
    thua = _khoa_deu(tmp_path / "a.mp4", tmp_path / "thua.mp4", 4)
    assert not quet.khoa_day(quet.moc_khoa(thua), quet.do(thua)["dur"])
    assert len(doc(thua)[1]) == 2
    monkeypatch.setattr(quet, "moc_khoa", lambda _: [i * 0.5 for i in range(16)])  # mốc nhiều hơn khung khoá thật
    assert len(doc(thua)[1]) == 2


def test_cat_day_thi_chuyen_sang_giai_ma_du(tmp_path):
    lam_video(tmp_path / "a.mp4", ["red", "blue"] * 8, secs=1.5)
    f = _khoa_deu(tmp_path / "a.mp4", tmp_path / "k.mp4")
    assert len(doc(f)[1]) == len(doc(f, True)[1]) == 16
