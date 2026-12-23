"""Trang chủ và những phần không cần gõ lệnh: riêng tư, lọc, lời theo từng chữ, phụ đề, mẫu, hàng loạt, lịch sử."""
import http.client
import io
import json
import threading
import time
from pathlib import Path

import pytest
from PIL import Image

from cutonce import ai, caidat
from cutonce.chung import Loi, doc_json, ghi_json
from cutonce.giong import doc_srt, viet_srt
from cutonce.nap import nap
from cutonce.nha import Nha, doc_bang, ten_sach
from cutonce.xuong import tao_may_chu
from test_xuong import MayGia, them


@pytest.fixture
def nha(kho, mat, nguon, tmp_path, monkeypatch):
    monkeypatch.setenv("CUTONCE_VIEC", str(tmp_path / "việc của tôi"))
    nap(kho, nguon, mat, bao=lambda *_: None)
    n = Nha(mat, MayGia())
    n.goc.mkdir()
    yield n
    n.kho.close()


def video(nha, ten, *cau, **k):
    nha.lam("tao", json.dumps({"ten": ten}).encode())
    x = nha.mo(ten)
    them(x, *cau, **k)
    return x


def lenh(nha, viec_gi, **d):
    return nha.lam(viec_gi, json.dumps(d).encode())


def doi(nha):
    for _ in range(600):
        if not nha.nen["chay"]:
            return nha.nen
        time.sleep(.1)
    raise AssertionError("việc nền không xong")


def noi_that(x, nguon, *tu):
    """Gắn lời thật cho clip: [(bắt đầu, kết thúc, chữ)]."""
    x.kho.ghi_loi(x.kho.db.execute("SELECT video FROM shot WHERE id=?", (int(nguon[1:]),)).fetchone()[0], [(tu[0][0], tu[-1][1], " ".join(t for _, _, t in tu), [list(t) for t in tu])])


def test_ten_va_duong_dan_la(nha, tmp_path):
    assert ten_sach(' Tết: "2027"?/. ') == "Tết 2027"
    for xau in ("", "..", "CON", "nul.txt", "_da-xoa", "///"):
        with pytest.raises(Loi):
            ten_sach(xau)
    (tmp_path / "ngoai").mkdir()
    for xau in ("../ngoai", "..", "", "a/b", "..\\ngoai"):
        with pytest.raises(Loi):
            nha.mo(xau)


def test_vong_doi_mot_video(nha):
    x = video(nha, "Bản một", "đỏ")
    assert lenh(nha, "nhan-ban", ten="Bản một")["video"][0]["canh"] == 1 and nha.anh("v/Bản một")
    assert {v["ten"] for v in lenh(nha, "doi-ten", ten="Bản một", moi="Bản: hai")["video"]} == {"Bản hai", "Bản một 2"}
    assert len(lenh(nha, "xoa", ten="Bản hai")["video"]) == 1
    assert len(list((nha.goc / "_da-xoa").iterdir())) == 1 and x  # xoá là chuyển chỗ, lấy lại được


def test_rieng_tu_chan_ai_va_thu_muc_kin(nha, nguon, monkeypatch):
    goi = []
    monkeypatch.setattr(ai, "chay", lambda *a, **k: goi.append(a), raising=False)
    lenh(nha, "cai-dat", rieng_tu=True)
    x = video(nha, "A", "đỏ")
    with pytest.raises(Loi, match="riêng tư"):
        ai.hoi(nha.kho, "A", "sua", ["claude"], "xin chào", {}, lambda d: "", x.viec.folder)
    assert not goi
    lenh(nha, "cai-dat", rieng_tu=False, kin=[str(nguon)])
    assert caidat.la_kin(str(nguon / "sâu" / "a.mp4")) and not caidat.la_kin(str(nguon) + " khác/a.mp4")
    assert caidat.loc_kho(nha.kho, bo_kin=True) == set()
    assert x.tim("đỏ", 1, False)["canh"]  # người dùng vẫn tự tìm được


def test_loc_theo_thu_muc_va_ngay(nha, nguon):
    x = video(nha, "A", "đỏ")
    assert x.tim("đỏ", 1, False, thu_muc=str(nguon))["canh"]
    assert not x.tim("đỏ", 1, False, thu_muc=str(nguon.parent / "khác"))["canh"]
    assert not x.tim("đỏ", 1, False, den="2001-01-01")["canh"]
    with pytest.raises(Loi):
        x.tim("đỏ", 1, False, tu="hôm qua")


def test_phu_de_loi_that_theo_tung_chu(nha):
    x = video(nha, "A", "đỏ", giu_tieng=True)
    d = x.trang_thai()["doan"][0]
    noi_that(x, d["nguon"], (d["tu"] + .1, d["tu"] + .4, "xin"), (d["tu"] + .4, d["tu"] + .9, "chào."))
    st = x.trang_thai()
    st.update(phu_de=True, phu_goc=True)
    st["doan"][0]["toc"] = 2.0
    x.luu(st)
    from cutonce.dung import moi_phu_de
    cum = moi_phu_de(x.viec, x.khoa(), [])
    assert len(cum) == 1 and abs(cum[0][0] - .05) < .03 and abs(cum[0][1] - .45) < .3  # nhanh gấp đôi thì phụ đề cũng nhanh gấp đôi
    st["doan"][0]["giu_tieng"] = False
    x.luu(st)
    assert not moi_phu_de(x.viec, x.khoa(), [])  # tắt tiếng thì không hiện lời


def test_sua_chu_nghe_nham(nha):
    x = video(nha, "A", "đỏ")
    key = x.trang_thai()["doan"][0]["nguon"]
    noi_that(x, key, (0, .3, "mê"), (.3, .6, "sét"), (.6, .9, "áp"))
    c = x.loi(key)["cau"][0]
    assert x.sua_loi(key, c["id"], 1, "Setup")["cau"][0]["tu"][1][2] == "Setup"
    assert "Setup" in x.kho.db.execute("SELECT text FROM speech WHERE id=?", (c["id"],)).fetchone()[0]
    with pytest.raises(Loi):
        x.sua_loi(key, c["id"], 9, "x")


def test_srt_hai_chieu():
    text = viet_srt([(0, 1.25, "Xin chào"), (3661.5, 3662, "Hết")])
    assert "00:00:02,000" in viet_srt([(0, 1.9999, "a")])
    assert "00:00:01,250" in text and "01:01:01,500" in text
    assert [(round(a, 2), t) for a, _, t in [(d["bat"], 0, d["chu"]) for d in doc_srt(text)]] == [(0, "Xin chào"), (3661.5, "Hết")]
    assert doc_srt("WEBVTT\n\n00:01.000 --> 00:02.000\n<i>Chào</i>\n")[0]["chu"] == "Chào"
    assert doc_srt("không phải phụ đề") == []


def test_nhan_dien_ap_nhieu_lan_khong_chong(nha):
    b = io.BytesIO()
    Image.new("RGBA", (200, 100), (255, 0, 0, 255)).save(b, "PNG")
    nha.lam("logo", b.getvalue())
    lenh(nha, "nhan-dien", nen="#101010", chinh="Mê lập trình", nut="Theo dõi", co_logo=.2)
    x = video(nha, "A", "đỏ")
    for _ in range(3):
        st = x.ap_nhan_dien()
    assert len(st["doan"]) == 2 and sum(t["id"].startswith("nd-") for t in st["lop"]) == 2
    with pytest.raises(Loi):
        nha.lam("logo", b"khong phai anh")


def test_logo_o_dung_goc_khi_xuat_khung_khac(nha):
    import cv2
    b = io.BytesIO()
    Image.new("RGB", (100, 100), (255, 255, 255)).save(b, "PNG")
    nha.lam("logo", b.getvalue())
    x = video(nha, "A", "đỏ")
    x.ap_nhan_dien()
    out = x.xuat(khung=["16:9"])
    ok, f = cv2.VideoCapture(str(Path(out["o_dau"]) / "ban-dung-16x9.mp4")).read()
    ys, xs = (f.min(axis=2) > 200).nonzero()
    assert ok and ys.min() > 20 and xs.max() < 1900 and abs((ys.max() - ys.min()) - 173) < 12 and xs.min() > 1600


def test_lich_su_quay_lai(nha):
    x = video(nha, "A", "đỏ")
    them(x, "đỏ", "vàng")
    ban = x.lich_su()["ban"]
    assert ban
    truoc = ban[-1]["canh"]
    assert len(x.quay_lai(ban[-1]["ten"])["doan"]) == truoc
    for xau in ("../duyet.json", "khong-co", ""):
        with pytest.raises(Loi):
            x.quay_lai(xau)


def test_xuat_nhieu_khung(nha):
    x = video(nha, "A", "đỏ")
    out = x.xuat(khung=["1:1"])
    from cutonce.quet import do
    size = {t: (do(Path(out["o_dau"]) / t)["w"], do(Path(out["o_dau"]) / t)["h"]) for t in out["cac_tep"]}
    assert len(size) == 2 and any(w == h for w, h in size.values()) and any(h > w for w, h in size.values())
    assert x.trang_thai()["khung"] == "9:16"  # xuất thêm khung không được đổi bản đang sửa


def test_hang_loat_tu_bang(nha):
    assert doc_bang('ten;gia\n"a;b";1\n')[1] == [{"ten": "a;b", "gia": "1"}]
    x = video(nha, "Gốc", "đỏ", "vàng", chu="Giá {{gia}}", doc="Còn {{thiếu}}")
    nha.luu_mau(x, "Mẫu giá")
    assert set(nha.trang_thai()["mau"][0]["o_trong"]) == {"gia", "thiếu"}
    lenh(nha, "hang-loat", mau="Mẫu giá", bang="ten\tgia\tcanh2\nMèo\t35.000đ\txanh lá\nChó\t40.000đ\t")
    end = doi(nha)
    assert not end["loi"] and "thiếu" in end["tin"]
    meo = doc_json(nha.goc / "Mèo" / "duyet.json")
    goc = doc_json(nha.goc / "Gốc" / "duyet.json")
    assert meo["doan"][0]["chu"] == "Giá 35.000đ" and meo["doan"][1]["nguon"] != goc["doan"][1]["nguon"]
    assert doc_json(nha.goc / "Chó" / "duyet.json")["doan"][1]["nguon"] == goc["doan"][1]["nguon"]
    assert goc["doan"][0]["chu"] == "Giá {{gia}}"


def test_quen_thu_muc_giu_video_goc(nha, nguon):
    assert lenh(nha, "quen", thu_muc=str(nguon))["kho"]["video"] == 0
    assert len(list(nguon.glob("*.mp4"))) >= 2


def test_o_dia_rut_ra_thi_danh_dau(nha, nguon):
    x = video(nha, "A", "đỏ")
    for f in nguon.glob("*.mp4"):
        f.rename(f.with_suffix(".xa"))
    assert x.trang_thai()["doan"][0]["vang"]


def test_trang_chu_qua_mang(nha):
    video(nha, "Bản một", "đỏ")
    s, url = tao_may_chu(None, 0, nha)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def goi(cach, path, body=None, khoa=True, host=None):
        c = http.client.HTTPConnection("127.0.0.1", s.server_port, timeout=60)
        c.request(cach, path, body, {**({"X-CutOnce": khoa} if isinstance(khoa, str) else {}), "Host": host or f"127.0.0.1:{s.server_port}"})
        r = c.getresponse()
        return r.status, r.read()
    try:
        ma, page = goi("GET", "/")
        import re
        khoa = re.search(r"KHOA='([^']+)'", page.decode())[1]
        assert ma == 200 and khoa != "__KHOA__"
        ma, page = goi("GET", "/v/B%E1%BA%A3n%20m%E1%BB%99t")
        assert ma == 200 and b"__GOC__" not in page
        ma, raw = goi("GET", "/v/B%E1%BA%A3n%20m%E1%BB%99t/api/viec")
        assert ma == 200 and len(json.loads(raw)["doan"]) == 1
        assert goi("POST", "/nha/xoa", json.dumps({"ten": "Bản một"}))[0] == 403          # trang web khác không gọi được
        assert goi("GET", "/nha/api", host="xau.example")[0] == 403
        assert goi("GET", "/v/..%2F..%2Fetc")[0] in (400, 404)
        assert goi("GET", "/nha/anh/v/..%2F..%2Fx")[0] == 404
        assert goi("POST", "/nha/nhan-ban", json.dumps({"ten": "Bản một"}), khoa)[0] == 200
        assert (nha.goc / "Bản một").is_dir()
    finally:
        s.shutdown()
        s.server_close()


def test_cai_dat_hong_van_mo_duoc(nha):
    from cutonce.chung import thu_muc_du_lieu
    ghi_json(thu_muc_du_lieu() / "cai-dat.json", {"rieng_tu": True, "la": 1})
    assert nha.trang_thai()["rieng_tu"] is True
