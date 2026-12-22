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
