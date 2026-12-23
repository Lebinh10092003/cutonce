"""Xưởng: máy chủ thật trên cổng tạm, giọng giả. Thử đúng những gì trang gửi lên."""
import http.client
import io
import json
import re
import subprocess
import threading
import wave
from pathlib import Path

import numpy as np
import pytest

from cutonce.chung import Loi, doc_json, ghi_json
from cutonce.giong import cum_chu, lich, phu_de
from cutonce.nap import nap
from cutonce.quet import do
from cutonce.xuong import Xuong, tao_may_chu


class MayGia:
    """Giọng giả: 0,1 giây tiếng cho mỗi chữ."""
    def __init__(self):
        self.da_doc = []

    def ds(self):
        return [{"ma": "A", "ten": "A"}]

    def doc(self, text, voice, out):
        self.da_doc.append(text)
        n = int(4800 * len(text.split()))
        with wave.open(str(out), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(48000)
            w.writeframes((np.sin(np.arange(n) / 20) * 9000).astype("<i2").tobytes())


@pytest.fixture
def xuong(kho, mat, nguon, tmp_path):
    nap(kho, nguon, mat, bao=lambda *_: None)
    x = Xuong(tmp_path / "việc x", mat, MayGia())
    yield x
    x.kho.close()


def them(x, *cau, **k):
    st = x.trang_thai()
    st["doan"] = [{**x.tim(c, 1, False)["canh"][0], **k} for c in cau]
    return x.luu(st)


def test_tim_them_xem_thu_roi_xuat(xuong):
    st = them(xuong, "đỏ", "vàng")
    assert [d["tu"] < d["den"] for d in st["doan"]] == [True, True]
    first = xuong.xem_thu()
    assert first["lam_moi"] == 2 and xuong.tep(first["tep"][5:]).is_file()
    st["doan"][1]["chu"] = "Xin chào"
    xuong.luu(st)
    assert xuong.xem_thu()["lam_moi"] == 1  # chỉ đoạn vừa sửa được dựng lại
    out = xuong.xuat()
    film = Path(out["o_dau"]) / out["cac_tep"][0]
    assert film.is_file() and abs(do(film)["dur"] - 2) < .1
    assert len(doc_json(xuong.viec.tep("cat-nhanh.json"))) == 2


def test_doc_loi_keo_dai_canh_va_co_phu_de(xuong):
    st = them(xuong, "đỏ", "vàng")
    st["doan"][0]["doc"] = "một hai ba bốn năm sáu bảy tám chín mười một hai ba bốn"  # 1,4 giây, cảnh 1 giây
    assert xuong.luu(st)["doan"][0]["chua_doc"]
    st = xuong.doc()
    d = st["doan"][0]
    assert not d["chua_doc"] and not d["tran"] and 1.5 < d["den"] - d["tu"] < 1.8 and d["den"] <= d["hi"] + .01
    assert xuong.doc() and len(xuong.may.da_doc) == 1  # câu đã đọc thì không đọc lại
    rows, lost = lich(xuong.viec.folder, xuong.khoa())
    subs = phu_de(rows)
    assert not lost and subs[0][0] == rows[0]["tu"] and abs(subs[-1][1] - rows[0]["den"]) < .01
    assert all(a[1] <= b[0] + .002 for a, b in zip(subs, subs[1:]))
    assert xuong.xem_thu()["tep"] and list(xuong.viec.tep("doan").glob("phu-*.png"))


def test_cum_phu_de():
    lines = [t for t, _ in cum_chu("Muốn trúng đích, thì phải kiên nhẫn. Đi thôi nào bạn ơi!")]
    assert " ".join(lines) == "Muốn trúng đích thì phải kiên nhẫn Đi thôi nào bạn ơi!"
    assert all(2 <= len(t.split()) <= 3 for t in lines)
    assert cum_chu("") == [] and all(w > 0 for _, w in cum_chu("Ừ. Rồi."))


def test_so_lieu_xau_bi_chan(xuong):
    st = them(xuong, "đỏ")
    good = st["doan"][0]
    st["doan"] = [{**good, "tu": -5, "den": 9999}]
    d = xuong.luu(st)["doan"][0]
    assert d["tu"] == 0 and d["den"] <= d["dai_nguon"]
    for bad in ("../../etc/passwd", "c999999", "h/etc/passwd"):
        with pytest.raises(Loi):
            xuong.luu({**st, "doan": [{**good, "nguon": bad}]})
    for bad in ("ftep/../duyet.json", "f../duyet.json", "ftep/khong-co.mp4", "m#zzz"):
        with pytest.raises(Loi):
            xuong.luu({**st, "doan": [good], "lop": [{"loai": "hinh", "clip": [{"loai": "hinh", "nguon": bad, "bat": 0, "dai": 1}]}]})
    with pytest.raises((Loi, ValueError)):
        xuong.luu({**st, "doan": [{**good, "toc": float("nan")}]})
    assert xuong.luu({**st, "doan": [{**good, "toc": 99, "co": -3}]})["doan"][0]["toc"] == 8
    assert xuong.tep("../duyet.json") is None and xuong.tep("duyet.json") is None


def test_may_chu_chan_trang_la_va_phat_tung_khuc(xuong):
    them(xuong, "đỏ")
    file = xuong.xem_thu()["tep"]
    server, url = tao_may_chu(xuong)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]

    def goi(method, path, body=None, **head):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        c.request(method, path, body, head)
        r = c.getresponse()
        return r, r.read()
    try:
        page = goi("GET", "/")[1].decode()
        khoa = re.search(r"KHOA='([^']+)'", page)[1]
        assert "__KHOA__" not in page
        assert goi("GET", "/api/viec", Host="trang-la.example:80")[0].status == 403
        assert goi("POST", "/api/tim", b'{"cau":"x"}')[0].status == 403
        r, body = goi("POST", "/api/tim", json.dumps({"cau": "vàng"}), **{"X-CutOnce": khoa})
        assert r.status == 200 and json.loads(body)["canh"]
        assert goi("GET", "/anh/" + json.loads(body)["canh"][0]["nguon"])[1][:2] == b"\xff\xd8"
        r, body = goi("GET", file, Range="bytes=0-99")
        assert r.status == 206 and len(body) == 100 and r.getheader("Content-Range").startswith("bytes 0-99/")
        assert goi("GET", "/tep/..%2fduyet.json")[0].status == 404
    finally:
        server.shutdown()
        server.server_close()


def test_nho_ai_sua_mot_lan_goi(xuong, cli_gia):
    st = them(xuong, "đỏ", "vàng")
    st["doan"][0]["doc"] = "giữ câu này"
    xuong.luu(st)
    cli_gia("claude", [{"type": "result", "is_error": False, "usage": {"input_tokens": 700, "output_tokens": 90}, "structured_output": {
        "noi": "Đã đảo cảnh và thêm cảnh xanh.", "doan": [{"goc": 2, "giay": 0.3, "toc": 2, "chuyen": "mo", "chu": "Mở đầu", "doc": ""}, {"goc": 1, "giay": 1.0, "chu": "-", "doc": "giữ câu này"},
                                                       {"goc": 0, "giay": 1, "chu": "", "doc": "", "tim": ["xanh dương"]}]}}])
    r = xuong.nho_ai("đảo hai cảnh, thêm cảnh màu xanh")
    assert len(cli_gia.goi("claude")) == 1 and "giữ câu này" in cli_gia.goi("claude")[0]["stdin"]
    assert [d["nguon"] for d in r["doan"][:2]] == [st["doan"][1]["nguon"], st["doan"][0]["nguon"]] and len(r["doan"]) == 3
    assert abs(r["doan"][0]["den"] - r["doan"][0]["tu"] - .6) < .01 and r["doan"][1]["chu"] == "" and r["doan"][1]["doc"] == "giữ câu này"
    assert r["doan"][0]["toc"] == 2 and r["doan"][0]["chuyen"]["kieu"] == "mo" and r["doan"][0]["id"] == xuong.khoa()["doan"][1]["id"] and "id" not in r["doan"][2]
    assert len(xuong.khoa()["doan"]) == 2  # chưa ghi: trang áp vào, người dùng hoàn tác được
    st["doan"] = r["doan"]
    assert len(xuong.luu(st)["doan"]) == 3 and xuong.xem_thu()["tep"]


def test_mo_viec_da_chon_tu_dong_lenh(xuong, tmp_path):
    v = xuong.viec
    ghi_json(v.tep("dan-y.json"), {"tieu_de": "Cũ", "khung": "1:1", "nhip": [{"giay": 1, "loai": "hinh", "y": "đỏ", "tim": ["đỏ"], "doc": "xin chào"}]})
    v.ung_vien()
    v.chon(None)
    xuong._mo()
    st = xuong.trang_thai()
    assert st["ten"] == "Cũ" and st["khung"] == "1:1" and st["doan"][0]["doc"] == "xin chào"


def gui(xuong, name, data):
    return xuong.nhan_tep(name, io.BytesIO(data), len(data))["moi"]


def khung_o(path, t):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    info = do(Path(path))
    return np.frombuffer(raw, np.uint8).reshape(info["h"], info["w"], 3).astype(int)


def test_tep_rieng_va_nhieu_lop(xuong, tmp_path):
    from PIL import Image
    st = them(xuong, "đỏ", "vàng")
    buf = io.BytesIO()
    Image.new("RGBA", (200, 200), (0, 0, 255, 255)).save(buf, "PNG")
    anh = gui(xuong, "../../lén/ảnh của tôi.png", buf.getvalue())
    assert anh["nguon"] == "ftep/ảnh của tôi.png" and anh["kieu"] == "anh"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=600:d=1", str(tmp_path / "n.wav")], check=True)
    nhac = gui(xuong, "nhạc.wav", (tmp_path / "n.wav").read_bytes())
    for name, body in (("a.exe", b"MZ"), ("hong.mp4", b"abc"), ("hong.jpg", b"abc"), ("hong.mp3", b"abc")):
        with pytest.raises(Loi):
            gui(xuong, name, body)
    assert len(list(xuong.viec.tep("tep").iterdir())) == 2  # tệp hỏng không để lại rác
    st["lop"] = [{"loai": "hinh", "clip": [{"loai": "hinh", "nguon": anh["nguon"], "bat": .5, "dai": 1, "co": .4, "x": .25, "y": -.25}]},
                 {"loai": "hinh", "clip": [{"loai": "chu", "chu": "Xin chào", "bat": 1.2, "dai": .6, "mau": "#ffffff", "cochu": .1, "y": .3}]},
                 {"loai": "am", "clip": [{"nguon": nhac["nguon"], "bat": 0, "dai": 1, "het": True, "lap": True, "nhuong": True, "to": .5}]}]
    st = xuong.luu(st)
    assert xuong.xem_thu()["lam_moi"] == 2
    film = xuong.tep(Path(xuong.xem_thu()["tep"]).name)
    W, H = 540, 960
    at = (round(H * .25), round(W * .75))
    r, g, b = khung_o(film, .8)[at]
    assert b > 200 and r < 60                        # ảnh xanh nằm đúng chỗ, đúng lúc
    assert khung_o(film, .2)[at][2] < 120            # chưa tới giờ thì chưa có
    assert khung_o(film, 1.7)[at][2] < 120           # hết giờ thì mất
    st["lop"][2]["clip"][0]["to"] = .1
    xuong.luu(st)
    assert xuong.xem_thu()["lam_moi"] == 0           # chỉnh tiếng không dựng lại hình
    st["lop"][1]["clip"][0]["chu"] = "Tạm biệt"
    xuong.luu(st)
    assert xuong.xem_thu()["lam_moi"] == 1           # chữ chỉ nằm trên cảnh 2
    with pytest.raises(Loi):
        xuong.xoa_tep(anh["nguon"])                  # đang dùng
    assert xuong.anh(anh["nguon"])[:2] == b"\xff\xd8" and len(xuong.hinh_song(nhac["nguon"])) >= 18


def test_toc_do_chuyen_canh_va_nen_mau(xuong):
    st = them(xuong, "đỏ", "vàng")
    st["doan"][0]["toc"] = 2
    st["doan"][1]["chuyen"] = {"kieu": "mo", "dai": .4}
    st["doan"].append({"nguon": "m#0000ff", "tu": 0, "den": 1.5})
    st = xuong.luu(st)
    out = xuong.xem_thu()
    assert abs(out["giay"] - 3.0) < .04 and len({d["id"] for d in st["doan"]}) == 3
    film = xuong.tep(Path(out["tep"]).name)
    assert abs(do(film)["dur"] - 3.0) < .08
    mid, end = khung_o(film, .7)[480, 270], khung_o(film, 1.3)[480, 270]
    assert 25 < mid[1] < end[1] - 30                 # đang hoà từ đỏ sang vàng
    assert khung_o(film, 2.5)[480, 270][2] > 200


def test_doc_loi_thi_lop_phia_sau_doi_theo(xuong):
    st = them(xuong, "đỏ", "vàng")
    st["doan"][0]["doc"] = "một hai ba bốn năm sáu bảy tám chín mười một hai ba bốn"
    st["lop"] = [{"loai": "hinh", "clip": [{"loai": "chu", "chu": "ở cảnh hai", "bat": 1.2, "dai": .5}, {"loai": "chu", "chu": "ở cảnh một", "bat": .2, "dai": .5}]}]
    xuong.luu(st)
    st = xuong.doc()
    more = st["doan"][0]["den"] - st["doan"][0]["tu"] - 1
    assert more > .4 and abs(st["lop"][0]["clip"][0]["bat"] - 1.2 - more) < .05 and st["lop"][0]["clip"][1]["bat"] == .2


def test_ban_cu_co_nhac_rieng_van_mo_duoc(xuong, tmp_path):
    them(xuong, "đỏ")
    (xuong.viec.tep("nhac")).mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=600:d=1", str(xuong.viec.tep("nhac/cu.wav"))], check=True)
    lock = doc_json(xuong.viec.tep("duyet.json"))
    lock.pop("lop")
    ghi_json(xuong.viec.tep("duyet.json"), {**lock, "nhac": {"tep": "nhac/cu.wav", "to": .2}})
    st = xuong.trang_thai()
    assert st["lop"][0]["loai"] == "am" and st["lop"][0]["clip"][0]["to"] == .2
    assert xuong.luu(st)["lop"][0]["clip"][0]["het"] and xuong.xem_thu()["tep"]


def test_nhac_ha_xuong_khi_co_nguoi_noi():
    from cutonce.am import HZ, NHUONG, ha
    env = ha(3 * HZ, [(1.0, 2.0)])
    assert env[0] == 1 and abs(env[int(1.5 * HZ)] - NHUONG) < 1e-6 and env[-1] == 1 and NHUONG < env[int(2.1 * HZ)] < 1
    assert (np.abs(np.diff(env)) < .01).all()        # không giật


def test_moi_the_do_hoa_deu_dung_duoc(tmp_path):
    from cutonce import the
    for kind, m in the.MUC.items():
        rong = the.chuan({"the": kind, "o": {f["ma"]: "" for f in m["o"]}})         # người dùng xoá hết chữ
        dai_ = the.chuan({"the": kind, "o": {f["ma"]: "chữ rất dài không có điểm dừng " * 12 for f in m["o"]}, "nen": ""})
        for c in (the.chuan({"the": kind}), rong, dai_):
            sap = the._sap(c, (270, 480), 1)
            for t in (0, sap[2] * .4, sap[2]):
                assert the.khung_the(sap, t).size == sap[:2]
        out, n = the.dung_the(the.chuan({"the": kind}), (270, 480), 1, 30, tmp_path)
        assert out.exists() and 1 <= n <= 30
        assert the.anh_mau(kind)[:4] == b"\x89PNG"
    with pytest.raises(Loi):
        the.chuan({"the": "../x"})


def test_viet_so_kieu_viet():
    from cutonce.the import so_viet, viet_so
    assert so_viet("1.250") == (1250, 0) and so_viet("4,5") == (4.5, 1) and so_viet("4.5") == (4.5, 1) and so_viet("1.250.000,75") == (1250000.75, 2)
    assert so_viet("abc") is None and viet_so(1250000.5, 1) == "1.250.000,5" and viet_so(40, 0) == "40"


def test_the_nam_tren_hinh_va_giu_khung_cuoi(xuong):
    st = them(xuong, "đỏ", "vàng")
    st["lop"] = [{"loai": "hinh", "clip": [{"loai": "the", "the": "vong", "o": {"so": "50", "nhan": ""}, "bat": .1, "dai": 1.9, "nen": "#0000ff"}]}]
    st = xuong.luu(st)
    assert st["lop"][0]["clip"][0]["kho"][0] > .3 and st["the"][0]["ma"] == "so"
    film = xuong.tep(Path(xuong.xem_thu()["tep"]).name)
    assert khung_o(film, .05)[480 - 90, 270 - 130][2] < 120
    for t in (.8, 1.9):                                                            # qua chỗ nối hai cảnh vẫn liền
        assert khung_o(film, t)[480 - 90, 270 - 130][2] > 180


def test_tro_chuyen_nhieu_luot(xuong, cli_gia):
    st = them(xuong, "đỏ", "vàng")
    st["lop"] = [{"loai": "hinh", "clip": [{"id": "cu", "loai": "chu", "chu": "chữ cũ", "bat": .2, "dai": .5}, {"id": "bo", "loai": "chu", "chu": "bỏ đi", "bat": 1.2, "dai": .5}]}]
    xuong.luu(st)
    tra = lambda **k: [{"type": "result", "is_error": False, "usage": {}, "structured_output": {"doan": [], "lop": [], **k}}]
    cli_gia("claude", tra(noi="Đã sửa.", lop=[{"viec": "sua", "id": "cu", "chu": "chữ mới"}, {"viec": "xoa", "id": "bo"}, {"viec": "them", "canh": 2, "lech": .1, "the": "gia", "o": [{"k": "gia", "v": "35.000đ"}]}]))
    r = xuong.nho_ai("đổi chữ, thêm giá 35.000đ")
    assert r["doan"] == [] and [o["viec"] for o in r["lop"]] == ["sua", "xoa", "them"]
    assert r["lop"][0]["clip"]["chu"] == "chữ mới" and r["lop"][2]["clip"]["o"] == {"ten": "", "gia": "35.000đ", "cu": ""} and r["lop"][2]["canh"] == 2
    cli_gia("claude", tra(noi="Nên mở bằng câu hỏi."))
    r = xuong.nho_ai("mở đầu thế nào?")
    sent = cli_gia.goi("claude")[-1]["stdin"]
    assert "đổi chữ, thêm giá" in sent and "[cu]" in sent and r["lop"] == [] and len(r["tro_chuyen"]) == 4
    cli_gia("claude", tra(noi="x", lop=[{"viec": "xoa", "id": "khong-co"}]))
    with pytest.raises(Loi):
        xuong.nho_ai("xoá đi", tools=("claude",))
    assert len(xuong.tro_chuyen()) == 4                                            # lượt hỏng không ghi vào lịch sử


def test_hai_cua_so_khong_ghi_de_nhau(xuong):
    st = them(xuong, "đỏ")
    mot = xuong.luu({**st, "cua_so": "A"})
    xuong.luu({**mot, "cua_so": "B"})                                              # B mở sau, có bản mới nhất: được
    with pytest.raises(Loi, match="cửa sổ khác"):
        xuong.luu({**mot, "cua_so": "A"})
    moi = xuong.trang_thai()
    assert xuong.luu({**moi, "cua_so": "A"}) and xuong.luu({**moi, "cua_so": "A"})  # tải lại rồi thì sửa tiếp, lưu dồn dập vẫn được
