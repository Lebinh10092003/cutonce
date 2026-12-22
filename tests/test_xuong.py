"""Xưởng: máy chủ thật trên cổng tạm, giọng giả. Thử đúng những gì trang gửi lên."""
import http.client
import json
import re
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
    assert Path(out["o_dau"]).is_file() and abs(do(Path(out["o_dau"]))["dur"] - 2) < .1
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
    assert d["tu"] == 0 and d["den"] <= d["dai"]
    for bad in ("../../etc/passwd", "c999999", "h/etc/passwd"):
        with pytest.raises(Loi):
            xuong.luu({**st, "doan": [{**good, "nguon": bad}]})
    assert xuong.luu({**st, "doan": [good], "nhac": {"tep": "../../bi-mat.mp3", "to": 1}})["nhac"] is None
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
        assert goi("GET", "/anh/" + json.loads(body)["canh"][0]["nguon"][1:])[1][:2] == b"\xff\xd8"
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
        "noi": "Đã đảo cảnh và thêm cảnh xanh.", "doan": [{"goc": 2, "giay": 0.6, "chu": "Mở đầu", "doc": ""}, {"goc": 1, "giay": 1.0, "chu": "-", "doc": "giữ câu này"},
                                                       {"goc": 0, "giay": 1, "chu": "", "doc": "", "tim": ["xanh dương"]}]}}])
    r = xuong.nho_ai("đảo hai cảnh, thêm cảnh màu xanh")
    assert len(cli_gia.goi("claude")) == 1 and "giữ câu này" in cli_gia.goi("claude")[0]["stdin"]
    assert [d["nguon"] for d in r["doan"][:2]] == [st["doan"][1]["nguon"], st["doan"][0]["nguon"]] and len(r["doan"]) == 3
    assert abs(r["doan"][0]["den"] - r["doan"][0]["tu"] - .6) < .01 and r["doan"][1]["chu"] == "" and r["doan"][1]["doc"] == "giữ câu này"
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
