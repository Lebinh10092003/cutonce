"""Một việc (một video cần làm): dàn ý -> ứng viên -> AI xem ảnh ghép -> chọn MỘT lượt -> người duyệt -> khoá.
Mỗi bước ghi ra một tệp JSON đọc được, chạy lại thì chỉ làm phần chưa có."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .ai import hoi
from .chung import Loi, doc_json, dong_ho, ghi_json
from .kho import Kho
from .tam import MOI_TAM, ghep
from .tim import tim_hinh, tim_loi

CHU_CAI = "abcdefghijkl"
KHUON_DAN_Y = {"type": "object", "required": ["tieu_de", "nhip"], "properties": {
    "tieu_de": {"type": "string"},
    "nhip": {"type": "array", "items": {"type": "object", "required": ["giay", "y", "loai"], "properties": {
        "giay": {"type": "number"}, "y": {"type": "string"}, "loai": {"type": "string", "enum": ["hinh", "loi"]},
        "tim": {"type": "array", "items": {"type": "string"}}, "de_nham": {"type": "array", "items": {"type": "string"}}, "loi": {"type": "string"},
        "phai_co": {"type": "array", "items": {"type": "string"}}, "loai_tru": {"type": "array", "items": {"type": "string"}}}}}}}
KHUON_THE = {"type": "object", "required": ["the"], "properties": {"the": {"type": "array", "items": {
    "type": "object", "required": ["o", "mo_ta", "co_chu", "loi_hinh"], "properties": {
        "o": {"type": "integer"}, "mo_ta": {"type": "string"}, "co_chu": {"type": "boolean"}, "loi_hinh": {"type": "string"}}}}}}
KHUON_CHON = {"type": "object", "required": ["chon"], "properties": {"chon": {"type": "array", "items": {
    "type": "object", "required": ["nhip", "chinh", "ly_do"], "properties": {
        "nhip": {"type": "integer"}, "chinh": {"type": "string"}, "du_phong": {"type": "string"}, "ly_do": {"type": "string"}}}}}}

LUAT_CHON = """Chọn cảnh cho từng nhịp. Đi theo thứ tự này, làm một lần rồi trả lời:
1. Loại ứng viên vi phạm PHẢI CÓ / LOẠI, có lỗi hình, có chữ đè.
2. Trong số còn lại lấy cái đúng ý nhịp nhất; ngang nhau thì lấy cái khác bối cảnh với nhịp liền trước.
3. Không dùng một mã, một cảnh hai lần. Không ứng viên nào đạt thì để chinh = "" và nói thiếu cảnh gì.
chinh, du_phong = mã; ly_do = tối đa 15 từ, nêu tiêu chí đã khớp.
"""


def kiem_dan_y(data: dict) -> str:
    beats = data.get("nhip")
    if not isinstance(beats, list) or not beats:
        return "thiếu danh sách nhip"
    for i, b in enumerate(beats, 1):
        if not isinstance(b, dict) or not isinstance(b.get("giay"), (int, float)) or not 0.4 <= b["giay"] <= 60:
            return f"nhịp {i}: giay phải là số từ 0.4 đến 60"
        if b.get("loai") not in ("hinh", "loi"):
            return f"nhịp {i}: loai phải là hinh hoặc loi"
        if b["loai"] == "hinh" and not [t for t in b.get("tim") or [] if t.strip()]:
            return f"nhịp {i}: loại hinh phải có ít nhất một câu tả trong tim"
        if b["loai"] == "loi" and not (b.get("loi") or "").strip():
            return f"nhịp {i}: loại loi phải ghi từ cần nghe trong loi"
    return ""


class Viec:
    def __init__(self, kho: Kho, folder: Path, mat=None, bao=print):
        self.kho, self.folder, self.mat, self.bao = kho, Path(folder), mat, bao
        self.ten = self.folder.name

    def tep(self, name: str) -> Path:
        return self.folder / name

    def dan_y(self) -> dict:
        data = doc_json(self.tep("dan-y.json"))
        if wrong := kiem_dan_y(data):
            raise Loi(f"dan-y.json: {wrong}")
        return data

    def viet_dan_y(self, brief: str, seconds: float, tools: list[str], models: dict | None = None) -> dict:
        if self.tep("dan-y.json").exists():
            raise Loi(f"{self.tep('dan-y.json')} đã có. Sửa tệp đó, hoặc xoá nó nếu muốn viết lại.")
        c = self.kho.dem()
        folders = [r[0] for r in self.kho.db.execute("SELECT DISTINCT path FROM video WHERE status='xong' ORDER BY random() LIMIT 40")]
        names = sorted({"/".join(Path(p).parts[-3:-1]) for p in folders})[:25]
        prompt = f"""Viết dàn ý cho video dài khoảng {seconds:g} giây, dựng từ kho {c['video']} video ({c['gio']:.1f} giờ, {c['canh']} cảnh, {c['chep_loi']} video đã chép lời).
Vài thư mục trong kho: {'; '.join(names)}

Yêu cầu của chủ video:
{brief}

Quy tắc: tổng giay gần bằng {seconds:g}. Mỗi nhịp là MỘT cảnh nhìn thấy được, 1.5-5 giây. loai "hinh" = cảnh minh hoạ, tắt tiếng; "loi" = giữ tiếng người nói trong clip (chỉ dùng khi kho đã chép lời).
tim: 2 câu tả cùng một cảnh, một tiếng Việt một tiếng Anh, tả thứ camera THẤY (người, vật, hành động, nơi chốn), không tả cảm xúc hay ý nghĩa.
de_nham: chỉ ghi khi có một cảnh khác trông rất giống mà KHÔNG phải cảnh cần (tìm úp rổ thì ghi "người ném bóng rổ ở sân tập"); tả như tim, 1-2 câu. Không ghi lỗi hình ở đây.
phai_co / loai_tru: điều kiểm được bằng mắt trên một khung hình. Nhịp đầu là cảnh gây chú ý nhất."""
        data = hoi(self.kho, self.ten, "dan-y", tools, prompt, KHUON_DAN_Y, kiem_dan_y, self._san(), models=models)
        ghi_json(self.tep("dan-y.json"), {"de_bai": brief, "khung": "9:16", **data})
        return data

    def _san(self) -> Path:
        self.folder.mkdir(parents=True, exist_ok=True)
        return self.folder

    def ung_vien(self, so: int = 6) -> dict:
        beats, out = self.dan_y()["nhip"], []
        for i, b in enumerate(beats, 1):
            if b["loai"] == "loi":
                found = tim_loi(self.kho, b["loi"], b["giay"], so)
            else:
                found = tim_hinh(self.kho, self.mat, [t for t in b["tim"] if t.strip()], b["giay"], so, trong=b.get("thu_muc", ""),
                                 de_nham=[t for t in b.get("de_nham") or [] if t.strip()])
            out.append({"nhip": i, "ung_vien": [{"ma": f"{i}{CHU_CAI[k]}", **c} for k, c in enumerate(found)]})
        data = {"dan_y": self._bam("dan-y.json"), "nhip": out}
        ghi_json(self.tep("ung-vien.json"), data)
        return data

    def _bam(self, name: str) -> str:
        return hashlib.sha1(json.dumps(doc_json(self.tep(name)), sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]

    def _uv(self) -> dict:
        data = doc_json(self.tep("ung-vien.json"))
        if data["dan_y"] != self._bam("dan-y.json"):
            raise Loi("dan-y.json đã đổi sau khi tìm. Chạy lại: cutonce chon " + str(self.folder))
        return data

    def xem(self, tools: list[str], models: dict | None = None) -> int:
        """AI mô tả những cảnh ứng viên CHƯA có thẻ. Thẻ nằm trong kho nên các video sau dùng lại."""
        ids = list(dict.fromkeys(c["canh"] for b in self._uv()["nhip"] for c in b["ung_vien"]))
        rows = self.kho.canh(ids)
        need = [i for i in ids if not rows[i]["card"]]
        # 3 tấm một lần gọi: phần mở đầu cố định của mỗi lần gọi được chia cho 60 cảnh
        for start in range(0, len(need), MOI_TAM * 3):
            group = need[start:start + MOI_TAM * 3]
            sheets = []
            for s in range(0, len(group), MOI_TAM):
                name = f"tam-{(start + s) // MOI_TAM + 1:02d}.jpg"
                ghep([(f"{s + k + 1}", rows[i]["thumb"]) for k, i in enumerate(group[s:s + MOI_TAM])], self._san() / name)
                sheets.append(name)
            n = len(group)

            def kiem(data, n=n):
                seen = {c.get("o") for c in data.get("the") or [] if isinstance(c, dict)}
                lost = [k for k in range(1, n + 1) if k not in seen]
                return f"thiếu ô {lost[:10]}" if len(lost) > n * .1 else ""
            data = hoi(self.kho, self.ten, "xem", tools, f"""{n} ô ảnh, đánh số 1 đến {n} ở góc trên mỗi ô, mỗi ô là một khung của một cảnh khác nhau.
Mỗi ô trả: o = số ô; mo_ta = tối đa 18 từ tiếng Việt, thứ nhìn thấy (ai, làm gì, ở đâu, cỡ cảnh); co_chu = có chữ hoặc logo dán đè lên hình; loi_hinh = "" hoặc lỗi thấy rõ (mờ, tối, cháy sáng, quay lưng, cắt mặt, bị che).""",
                       KHUON_THE, kiem, self.folder, sheets, models)
            self.kho.ghi_the({group[c["o"] - 1]: {k: c.get(k) for k in ("mo_ta", "co_chu", "loi_hinh")}
                              for c in data["the"] if isinstance(c.get("o"), int) and 1 <= c["o"] <= n}, "ai")
            self.bao(f"Đã xem {min(start + n, len(need))}/{len(need)} cảnh mới")
        return len(need)

    def de_chon(self) -> str:
        """Đề chọn cảnh dạng chữ: mọi ứng viên, thẻ đã có, và các tấm ảnh của cảnh chưa có thẻ."""
        beats, cands = self.dan_y()["nhip"], self._uv()["nhip"]
        rows = self.kho.canh([c["canh"] for b in cands for c in b["ung_vien"]])
        lines = []
        for b, found in zip(beats, cands):
            rule = "".join(f" | {n}: {', '.join(b[k])}" for k, n in (("phai_co", "PHẢI CÓ"), ("loai_tru", "LOẠI")) if b.get(k))
            lines.append(f"\nNHỊP {found['nhip']} ({b['giay']:g}s, {b['loai']}): {b['y']}{rule}")
            for c in found["ung_vien"]:
                card = json.loads(rows[c["canh"]]["card"] or "{}")
                parts = [Path(c["tep"]).stem[:32], card.get("mo_ta") or "chưa xem", "có chữ đè" if card.get("co_chu") else "",
                         f"lỗi: {card['loi_hinh']}" if card.get("loi_hinh") else "", f"lời: \"{c['loi'][:120]}\"" if c["loi"] else "", f"máy {c['diem']:g}"]
                lines.append(f"- {c['ma']}: " + " | ".join(p for p in parts if p))
        text = LUAT_CHON + "\n".join(lines)
        unseen = [(c["ma"], rows[c["canh"]]["thumb"]) for b in cands for c in b["ung_vien"] if not rows[c["canh"]]["card"]]
        for s in range(0, len(unseen), MOI_TAM):
            name = f"ung-vien-{s // MOI_TAM + 1:02d}.jpg"
            ghep(unseen[s:s + MOI_TAM], self._san() / name)
            text += f"\nẢNH: {self.tep(name)}"
        return text

    def _kiem_chon(self, data: dict) -> str:
        cands = self._uv()["nhip"]
        known = {c["ma"]: b["nhip"] for b in cands for c in b["ung_vien"]}
        got = set()
        for p in data.get("chon") or []:
            if not isinstance(p, dict):
                return "mỗi mục của chon phải là một đối tượng"
            if p.get("chinh") and known.get(p["chinh"]) != p.get("nhip"):
                return f"nhịp {p.get('nhip')} chọn mã {p['chinh']} không có trong danh sách của nhịp đó"
            got.add(p.get("nhip"))
        lost = [b["nhip"] for b in cands if b["ung_vien"] and b["nhip"] not in got]
        return f"thiếu nhịp {lost}" if lost else ""

    def nhan_chon(self, file: Path) -> dict:
        data = doc_json(file)
        if wrong := self._kiem_chon(data):
            raise Loi(f"{file}: {wrong}")
        # người (hay AI trong phiên chat) vừa nhìn ảnh có thể ghi luôn mô tả: {"the": {"2a": "..."}}; lần sau khỏi xem lại
        code = {c["ma"]: c["canh"] for b in self._uv()["nhip"] for c in b["ung_vien"]}
        notes = data.get("the") if isinstance(data.get("the"), dict) else {}
        self.kho.ghi_the({code[m]: {"mo_ta": str(t)[:200], "co_chu": False, "loi_hinh": ""} for m, t in notes.items() if m in code}, "phien-chat")
        return self._ghi_chon({p["nhip"]: p for p in data["chon"]}, True)

    def chon(self, tools: list[str] | None, models: dict | None = None) -> dict:
        answer = {}
        if tools:
            data = hoi(self.kho, self.ten, "chon", tools, self.de_chon().split("\nẢNH: ")[0], KHUON_CHON, self._kiem_chon, self._san(), models=models)
            answer = {p["nhip"]: p for p in data["chon"]}
        return self._ghi_chon(answer, bool(tools))

    def _ghi_chon(self, answer: dict, by_ai: bool) -> dict:
        picks = ap_luat(self._uv()["nhip"], answer, by_ai)
        ghi_json(self.tep("chon.json"), {"cach": "ai" if by_ai else "may", "chon": picks})
        self.tep("duyet.json").unlink(missing_ok=True)
        self.bang()
        return {"chon": picks}

    def bang(self) -> Path:
        from .bang import viet_bang
        return viet_bang(self)

    def duyet(self, doi: dict[int, str]) -> dict:
        cands = {b["nhip"]: {c["ma"]: c for c in b["ung_vien"]} for b in self._uv()["nhip"]}
        data = doc_json(self.tep("chon.json"))
        for beat, code in doi.items():
            pick = next((p for p in data["chon"] if p["nhip"] == beat), None)
            if pick is None or (code != "bo" and code not in cands[beat]):
                raise Loi(f"Không có {beat}={code}. Nhịp {beat} có: {', '.join(cands.get(beat, {})) or 'không có ứng viên nào'}, hoặc 'bo' để bỏ nhịp.")
            pick.update(chinh="" if code == "bo" else code, ly_do="người duyệt đổi", bo=code == "bo")
        empty = [p["nhip"] for p in data["chon"] if not p["chinh"] and not p.get("bo")]
        if empty:
            raise Loi(f"Nhịp {', '.join(map(str, empty))} chưa có cảnh. Đổi bằng --doi {empty[0]}=<mã>, bỏ bằng --doi {empty[0]}=bo, hoặc sửa dan-y.json rồi tìm lại.")
        beats = self.dan_y()["nhip"]
        # bản khoá chứa đủ mọi con số để dựng: sau bước này không còn gì phải quyết nữa
        lock = {"khung": self.dan_y().get("khung", "9:16"), "vua": self.dan_y().get("vua", "tu-dong"), "doan": [
            {"nhip": p["nhip"], "loai": beats[p["nhip"] - 1]["loai"], "ly_do": p["ly_do"],
             **{k: cands[p["nhip"]][p["chinh"]][k] for k in ("ma", "canh", "video", "tep", "tu", "den", "loi")}} for p in data["chon"] if p["chinh"]]}
        ghi_json(self.tep("chon.json"), data)
        ghi_json(self.tep("duyet.json"), lock)
        ghi_json(self.tep("cat-nhanh.json"), [
            {"src": d["tep"], "out": f"public/media/cutonce/{d['nhip']:02d}-{d['ma']}.mp4", "from": d["tu"], "to": d["den"],
             "audio": d["loai"] == "loi", **({"loudnorm": True} if d["loai"] == "loi" else {})} for d in lock["doan"]])
        return lock

    def tom_tat(self) -> str:
        cands = {c["ma"]: c for b in self._uv()["nhip"] for c in b["ung_vien"]}
        lines = []
        for p, b in zip(doc_json(self.tep("chon.json"))["chon"], self.dan_y()["nhip"]):
            c = cands.get(p["chinh"])
            at = f"{p['chinh']} {Path(c['tep']).name} {dong_ho(c['tu'])}-{dong_ho(c['den'])}" if c else "THIẾU CẢNH"
            lines.append(f"{p['nhip']:>2}. {b['giay']:g}s {b['y'][:50]} -> {at} ({p['ly_do']})")
        return "\n".join(lines)


def ap_luat(cands: list[dict], answer: dict[int, dict], by_ai: bool) -> list[dict]:
    """Luật cứng do code giữ, không hỏi lại AI: không dùng một đoạn hai lần, không để hai nhịp liền nhau cùng một video khi còn lựa chọn."""
    used: list[dict] = []
    picks = []

    def trung(c):
        return any(u["video"] == c["video"] and u["tu"] < c["den"] - .05 and u["den"] > c["tu"] + .05 for u in used)
    for b in cands:
        by = {c["ma"]: c for c in b["ung_vien"]}
        said = answer.get(b["nhip"], {})
        if by_ai and by and not said.get("chinh"):
            picks.append({"nhip": b["nhip"], "chinh": "", "du_phong": "", "ly_do": said.get("ly_do") or "AI thấy không cảnh nào đạt"})
            continue
        order = [m for m in (said.get("chinh"), said.get("du_phong")) if m in by]
        asked = order[0] if order else None
        # AI đã nêu lựa chọn thì chỉ thay trong hai mã đó trước, rồi mới tới thứ hạng của máy
        order += [m for m in by if m not in order]
        free = [m for m in order if not trung(by[m])]
        prev = used[-1]["video"] if used else None
        best = next((m for m in free if by[m]["video"] != prev), free[0] if free else None)
        if asked and asked in free and best != asked and best != said.get("du_phong"):
            best = asked  # chỉ tránh cùng video khi cái thay là dự phòng AI đã chấp nhận
        if best is None:
            picks.append({"nhip": b["nhip"], "chinh": "", "du_phong": "", "ly_do": "kho không có cảnh nào đủ dài và chưa dùng" if by else "kho không có cảnh khớp"})
            continue
        why = said.get("ly_do") or "điểm máy cao nhất"
        if asked and best != asked:
            why = f"thay {asked} vì trùng hoặc cùng video với nhịp trước; {why}"
        used.append(by[best])
        picks.append({"nhip": b["nhip"], "chinh": best, "du_phong": next((m for m in order if m != best and m in free), ""), "ly_do": why})
    return picks
