import json
import subprocess

import pytest

from cutonce.ai import moi_truong
from cutonce.chung import Loi, doc_json, ghi_json
from cutonce.dung import dung
from cutonce.nap import nap
from cutonce.viec import Viec, ap_luat


def im(*_):
    pass


@pytest.fixture
def viec(kho, mat, nguon, tmp_path):
    nap(kho, nguon, mat, bao=im)
    v = Viec(kho, tmp_path / "việc 1", mat, bao=im)
    ghi_json(v.tep("dan-y.json"), {"tieu_de": "Thử", "khung": "9:16", "nhip": [
        {"giay": 1, "loai": "hinh", "y": "màu đỏ", "tim": ["đỏ"]},
        {"giay": 1.2, "loai": "hinh", "y": "màu vàng", "tim": ["vàng"]}]})
    return v


def the(n):
    return {"status": "SUCCESS", "structured_output": {"the": [{"o": i + 1, "mo_ta": f"cảnh {i + 1}", "co_chu": False, "loi_hinh": ""} for i in range(n)]},
            "usage": {"input_tokens": 900, "output_tokens": 80, "cache_read_tokens": 10}}


def chon(a, b):
    return {"type": "result", "is_error": False, "result": "", "usage": {"input_tokens": 500, "output_tokens": 60},
            "structured_output": {"chon": [{"nhip": 1, "chinh": a, "ly_do": "đúng màu"}, {"nhip": 2, "chinh": b, "ly_do": "đúng màu"}]}}


def test_khoa_api_khong_bao_gio_toi_duoc_ai():
    env = moi_truong({"ANTHROPIC_API_KEY": "x", "Gemini_Api_Key": "x", "OPENAI_API_KEY": "x", "GOOGLE_API_KEY": "x", "CLAUDE_CODE_USE_BEDROCK": "1",
                      "CLAUDE_CODE_OAUTH_TOKEN": "goi", "PATH": "/bin"})
    assert env == {"CLAUDE_CODE_OAUTH_TOKEN": "goi", "PATH": "/bin"}


def test_ca_quy_trinh_moi_buoc_goi_ai_mot_lan(viec, kho, cli_gia, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "bi-mat")
    viec.ung_vien()
    n = len({c["canh"] for b in viec._uv()["nhip"] for c in b["ung_vien"][:3]})  # AI chỉ xem 3 ứng viên đầu
    cli_gia("agy", [the(n)])
    cli_gia("claude", [chon("1a", "2a")])
    assert viec.xem(["agy", "claude"]) == n
    viec.chon(["claude", "agy"])
    assert len(cli_gia.goi("agy")) == len(cli_gia.goi("claude")) == 1
    call = cli_gia.goi("claude")[0]
    assert "ANTHROPIC_API_KEY" not in call["env"] and "--bare" not in call["args"]
    assert "NHỊP 1" in call["stdin"] and "cảnh 1" in call["stdin"]
    # thẻ đã có trong kho: làm lại (hay làm video khác trên cùng cảnh) không phải xem lần nữa
    assert viec.xem(["agy"]) == 0 and len(cli_gia.goi("agy")) == 1
    assert kho.db.execute("SELECT sum(tin) FROM ledger").fetchone()[0] == 1400


def test_tra_loi_sai_khuon_chi_hoi_lai_mot_lan_va_noi_ro_sai_gi(viec, cli_gia):
    viec.ung_vien()
    cli_gia("claude", [chon("9z", "2a"), chon("1a", "2a")])
    viec.chon(["claude"])
    calls = cli_gia.goi("claude")
    assert len(calls) == 2 and "9z" in calls[1]["stdin"]
    cli_gia("agy", [chon("9z", "2a")])
    with pytest.raises(Loi, match="9z"):
        viec.chon(["agy"])
    assert len(cli_gia.goi("agy")) == 2


def test_het_han_muc_thi_chuyen_cong_cu_ke(viec, cli_gia):
    viec.ung_vien()
    cli_gia("agy", [{"status": "ERROR", "error": "quota exhausted", "usage": {}}])
    cli_gia("claude", [chon("1a", "2a")])
    viec.chon(["agy", "claude"])
    assert len(cli_gia.goi("agy")) == 1 and len(cli_gia.goi("claude")) == 1


def test_luat_cung_khong_dung_mot_doan_hai_lan():
    c = lambda ma, video, tu: {"ma": ma, "video": video, "tu": tu, "den": tu + 2}
    cands = [{"nhip": 1, "ung_vien": [c("1a", "A", 0), c("1b", "B", 0)]}, {"nhip": 2, "ung_vien": [c("2a", "A", 1), c("2b", "C", 0)]},
             {"nhip": 3, "ung_vien": []}, {"nhip": 4, "ung_vien": [c("4a", "D", 0)]}]
    said = {1: {"chinh": "1a", "ly_do": ""}, 2: {"chinh": "2a", "du_phong": "2b", "ly_do": ""}, 4: {"chinh": "", "ly_do": "không đạt"}}
    picks = ap_luat(cands, said, True)
    assert [p["chinh"] for p in picks] == ["1a", "2b", "", ""]
    assert "thay 2a" in picks[1]["ly_do"] and picks[3]["ly_do"] == "không đạt"


def test_chua_duyet_thi_khong_dung(viec):
    viec.ung_vien()
    viec.chon(None)
    with pytest.raises(Loi, match="Chưa duyệt"):
        dung(viec)
    with pytest.raises(Loi, match="1a"):
        viec.duyet({1: "7x"})


def test_dan_y_doi_thi_phai_tim_lai(viec):
    viec.ung_vien()
    data = doc_json(viec.tep("dan-y.json"))
    data["nhip"][0]["tim"] = ["xanh lá"]
    ghi_json(viec.tep("dan-y.json"), data)
    with pytest.raises(Loi, match="đã đổi"):
        viec.chon(None)


def test_dung_dung_khung_dung_do_dai_va_chi_lam_lai_doan_doi(viec, kho, nguon):
    viec.ung_vien()
    viec.chon(None)
    viec.duyet({})
    first = dung(viec)
    assert first["lam_moi"] == 2 and first["loi"] == []
    out = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-of", "json", "-count_packets", "-show_entries", "stream=codec_type,width,height,nb_read_packets", viec.tep("ban-dung.mp4")]))
    video = next(s for s in out["streams"] if s["codec_type"] == "video")
    assert (video["width"], video["height"], int(video["nb_read_packets"])) == (1080, 1920, 30 + 36)
    other = next(c["ma"] for c in viec._uv()["nhip"][0]["ung_vien"] if c["ma"] != doc_json(viec.tep("chon.json"))["chon"][0]["chinh"])
    viec.duyet({1: other})
    second = dung(viec)
    assert (second["lam_moi"], second["dung_lai"]) == (1, 1)
    job = doc_json(viec.tep("cat-nhanh.json"))
    assert {"src", "out", "from", "to", "audio"} <= job[0].keys()


def test_nhip_loi_giu_tieng_nguoi_noi(viec, kho):
    vid = kho.db.execute("SELECT id FROM video ORDER BY path").fetchone()[0]
    kho.ghi_loi(vid, [(0.5, 1.8, "xin chào các bạn")])
    ghi_json(viec.tep("dan-y.json"), {"tieu_de": "Lời", "khung": "16:9", "nhip": [{"giay": 1.2, "loai": "loi", "y": "chào", "loi": "xin chào"}]})
    viec.ung_vien()
    viec.chon(None)
    lock = viec.duyet({})
    assert lock["doan"][0]["tu"] <= .5 and lock["doan"][0]["den"] >= 1.8
    done = dung(viec)
    assert done["loi"] == [] and doc_json(viec.tep("kiem.json"))["lufs"] > -20


def test_kiem_bat_duoc_man_den(viec, tmp_path, kho, mat):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=320x180:d=3", "-pix_fmt", "yuv420p", tmp_path / "den.mp4"], check=True)
    viec.ung_vien()
    viec.chon(None)
    lock = viec.duyet({})
    lock["doan"][1].update(tep=str(tmp_path / "den.mp4"), video="den", tu=0, den=1.2)
    ghi_json(viec.tep("duyet.json"), lock)
    assert any("nhịp 2: màn đen" in w for w in dung(viec)["loi"])


def test_bang_duyet_khong_vo_vi_ten_tep(viec, nguon):
    viec.ung_vien()
    data = doc_json(viec.tep("dan-y.json"))
    data["tieu_de"] = "</script><b>x"
    ghi_json(viec.tep("dan-y.json"), data)
    viec.ung_vien()
    viec.chon(None)
    page = viec.tep("bang-chon.html").read_text(encoding="utf-8")
    assert "</script><b>" not in page and page.count("data:image/jpeg") == sum(len(b["ung_vien"]) for b in viec._uv()["nhip"])


def test_ban_xem_thu_nua_co_va_khong_dung_vao_ban_chinh(viec):
    viec.ung_vien()
    viec.chon(None)
    viec.duyet({})
    done = dung(viec, thu=True)
    assert done["tep"].endswith("ban-thu.mp4") and done["loi"] == [] and not viec.tep("ban-dung.mp4").exists()
    size = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height", "-of", "csv=p=0", done["tep"]], text=True).strip()
    assert size == "540,960"
    assert dung(viec)["lam_moi"] == 2  # bản chính không lấy nhầm đoạn nửa cỡ


def test_sua_chu_chi_lam_lai_doan_co_chu(viec):
    import cv2
    data = doc_json(viec.tep("dan-y.json"))
    viec.ung_vien()
    viec.chon(None)
    viec.duyet({})
    dung(viec, thu=True)
    data["nhip"][0]["chu"] = "Chợ hoa ngày Tết"
    ghi_json(viec.tep("dan-y.json"), data)
    viec.ung_vien()
    viec.chon(None)
    viec.duyet({})
    done = dung(viec, thu=True)
    assert (done["lam_moi"], done["dung_lai"]) == (1, 1)
    ok, frame = cv2.VideoCapture(done["tep"]).read()
    band = frame[int(960 * .1):int(960 * .22)]
    assert ok and (band.min(axis=2) > 230).sum() > 500  # có chữ trắng ở dải trên


def test_doan_html_dung_mot_lan_va_chi_nhan_tep_trong_viec(viec, monkeypatch):
    import cutonce.hinh as D
    calls = []

    def gia(page, size, fps, secs, out):
        calls.append(size)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=green:s={size[0]}x{size[1]}:r={fps}:d={secs}", "-pix_fmt", "yuv420p", str(out)], check=True)
    monkeypatch.setattr(D, "dung_trang", gia)
    (viec.folder / "the").mkdir()
    (viec.folder / "the" / "gia.html").write_text("<h1>1</h1>", encoding="utf-8")
    data = doc_json(viec.tep("dan-y.json"))
    data["nhip"].append({"giay": 1, "loai": "html", "y": "thẻ", "trang": "the/gia.html"})
    ghi_json(viec.tep("dan-y.json"), data)
    viec.ung_vien()
    viec.chon(None)
    viec.duyet({})
    assert dung(viec, thu=True)["loi"] == [] and dung(viec)["loi"] == []
    assert calls == [(1080, 1920)]  # xem thử và bản chính dùng chung một lần dựng trang
    assert all(j["src"].endswith(".mp4") for j in doc_json(viec.tep("cat-nhanh.json")))
    (viec.folder / "the" / "gia.html").write_text("<h1>2</h1>", encoding="utf-8")
    again = dung(viec)
    assert len(calls) == 2 and again["lam_moi"] == 1
    for bad in ("../ngoai.html", "https://vi-du.com/a.html", "/etc/passwd"):
        data["nhip"][-1]["trang"] = bad
        ghi_json(viec.tep("dan-y.json"), data)
        with pytest.raises(Loi, match="trang phải là"):
            viec.ung_vien()


def test_hdr_duoc_doi_ve_mau_thuong(tmp_path):
    from cutonce.dung import loc_hinh, mau
    from cutonce.quet import do
    src = tmp_path / "hlg.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:d=0.5:r=30", "-vf", "format=yuv420p10le", "-c:v", "libx265",
                    "-x265-params", "log-level=none:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc", src], check=True)
    info = do(src)
    assert info["hdr"] == "arib-std-b67" and mau("") == ""
    done = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-filter_complex", loc_hinh(320, 180, 270, 480, "tu-dong", mau(info["hdr"])) + ",format=yuv420p[v]",
                           "-map", "[v]", tmp_path / "ra.mp4"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
