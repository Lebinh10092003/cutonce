"""Thẻ đồ hoạ động: con số chạy, danh sách, biểu đồ, thẻ giá... vẽ thẳng bằng Pillow, không cần trình duyệt hay Node.js.
Mỗi thẻ là một hàm: nhận nội dung, trả (rộng, cao, số giây chuyển động, hàm vẽ ở giây t). Hết chuyển động thì giữ khung cuối,
nên thẻ đứng 10 giây cũng chỉ phải vẽ một hai giây đầu. Thêm thẻ: viết một hàm và ghi @the(...)."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import subprocess
from functools import lru_cache
from pathlib import Path

from .ban import FPS
from .chung import FFMPEG, NO_WINDOW, Loi

BAN = 1
NET = 2   # vẽ to gấp đôi rồi thu lại cho nét mịn
MUC: dict[str, dict] = {}


def the(ma: str, ten: str, giay: float, *o: tuple[str, str, str, str]):
    """o: (mã, tên ô, kiểu, nội dung mẫu); kiểu là chu (một dòng) hoặc dong (nhiều dòng)."""
    def ghi(f):
        MUC[ma] = {"ma": ma, "ten": ten, "giay": giay, "o": [{"ma": a, "ten": b, "kieu": c, "mau": d} for a, b, c, d in o], "ve": f}
        return f
    return ghi


def ra(x: float) -> float:
    """Chậm dần về đích."""
    return 1 - (1 - min(1, max(0, x))) ** 3


def nay(x: float) -> float:
    """Vọt quá đích một chút rồi về."""
    x = min(1, max(0, x)) - 1
    return 1 + 2.7 * x ** 3 + 1.7 * x ** 2


def rgb(mau: str) -> tuple[int, int, int]:
    return int(mau[1:3], 16), int(mau[3:5], 16), int(mau[5:7], 16)


def tuong_phan(mau: str) -> str:
    r, g, b = rgb(mau)
    return "#14171a" if .299 * r + .587 * g + .114 * b > 150 else "#ffffff"


@lru_cache(256)
def _font(path: str, px: int):
    from PIL import ImageFont
    return ImageFont.truetype(path, max(6, px))


class But:
    """Bút vẽ: mọi nét đi qua một lớp riêng cùng màu rồi mới đè lên, nên mép chữ trên nền trong không bị viền tối."""

    def __init__(self, w: int, h: int, phong: str):
        from PIL import Image
        self.anh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        self.w, self.h, self.phong = w, h, phong

    def _de(self, box, mau, alpha, ve):
        from PIL import Image, ImageDraw
        a, b, c, d = max(0, math.floor(box[0])), max(0, math.floor(box[1])), min(self.w, math.ceil(box[2])), min(self.h, math.ceil(box[3]))
        if c <= a or d <= b or alpha <= 0:
            return
        lop = Image.new("RGBA", (c - a, d - b), (*rgb(mau), 0))
        ve(ImageDraw.Draw(lop), a, b)
        if alpha < 1:
            lop.putalpha(lop.getchannel("A").point(lambda v: int(v * alpha)))
        self.anh.alpha_composite(lop, (a, b))

    def hop(self, x, y, w, h, mau, bo=0.0, alpha=1.0, vien=0):
        if w < 1 or h < 1:
            return
        fill, line = (None, mau) if vien else (mau, None)
        self._de((x, y, x + w + 1, y + h + 1), mau, alpha, lambda d, a, b: d.rounded_rectangle((x - a, y - b, x - a + w, y - b + h), radius=min(bo, w / 2, h / 2), fill=fill, outline=line, width=int(vien) or 1))

    def chu(self, x, y, s, px, mau, neo="lm", alpha=1.0, cat=None, phong=None):
        """neo như Pillow; `cat` = (trên, dưới): chỉ hiện phần chữ nằm trong dải này (chữ trồi lên từ sau mép)."""
        if not s:
            return
        font = _font(phong or self.phong, round(px))
        box = font.getbbox(s, anchor=neo)
        top, bot = y + box[1] - 2, y + box[3] + 2
        if cat:
            top, bot = max(top, cat[0]), min(bot, cat[1])
        self._de((x + box[0] - 2, top, x + box[2] + 2, bot), mau, alpha, lambda d, a, b: d.text((x - a, y - b), s, font=font, fill=mau, anchor=neo))

    def cung(self, x, y, r, day, tu, den, mau, alpha=1.0):
        self._de((x - r, y - r, x + r + 1, y + r + 1), mau, alpha, lambda d, a, b: d.arc((x - r - a, y - r - b, x + r - a, y + r - b), tu, den, fill=mau, width=round(day)))

    def duong(self, diem, mau, day, alpha=1.0):
        if len(diem) < 2:
            return
        xs, ys = [p[0] for p in diem], [p[1] for p in diem]

        def ve(d, a, b):
            pts = [(x - a, y - b) for x, y in diem]
            d.line(pts, fill=mau, width=round(day), joint="curve")
            for x, y in (pts[0], pts[-1]):
                d.ellipse((x - day / 2, y - day / 2, x + day / 2, y + day / 2), fill=mau)
        self._de((min(xs) - day, min(ys) - day, max(xs) + day, max(ys) + day), mau, alpha, ve)


class Do:
    """Đo và xếp chữ: thước của các hàm thẻ."""

    def __init__(self, phong: str):
        self.phong = phong

    def rong(self, s: str, px: float, phong=None) -> float:
        return _font(phong or self.phong, round(px)).getlength(s)

    def dong(self, s: str, px: float, rong: float) -> list[str]:
        out = []
        for para in s.splitlines():
            row = ""
            for word in para.split():
                test = f"{row} {word}".strip()
                if row and self.rong(test, px) > rong:
                    out.append(row)
                    row = word
                else:
                    row = test
            out.append(row)
        return [x for x in out if x] or [""]

    def vua(self, s: str, px: float, rong: float) -> float:
        """Cỡ chữ lớn nhất không quá px mà một dòng còn vừa bề rộng."""
        return min(px, px * rong / max(1.0, self.rong(s, px)))


def so_viet(s: str) -> tuple[float, int] | None:
    """"1.250" -> 1250; "4,5" -> 4.5 với một số lẻ. Theo cách viết số tiếng Việt; "4.5" cũng hiểu là bốn phẩy năm."""
    s = s.strip().replace(" ", "")
    if not re.fullmatch(r"-?\d[\d.,]*", s):
        return None
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", s):
        s = s.replace(".", "")
    elif re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", s) and s.count(",") + s.count(".") > 1:
        s = s.replace(",", "").replace(".", ",")
    s = s.replace(",", ".")
    try:
        return float(s), len(s.partition(".")[2])
    except ValueError:
        return None


def viet_so(x: float, le: int) -> str:
    return f"{x:,.{le}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def _dong_so(s: str) -> list[tuple[str, float, str]]:
    """"Tháng 1: 25 triệu" -> (nhãn, 25, "25 triệu")."""
    out = []
    for line in s.splitlines():
        name, _, value = line.rpartition(":")
        m = re.search(r"-?\d[\d.,]*", value)
        num = so_viet(m[0].rstrip(".,")) if m else None
        if name.strip() and num:
            out.append((name.strip(), max(0.0, num[0]), value.strip()))
    return out[:8]


@the("so", "Con số chạy", 3, ("so", "Con số", "chu", "1.250"), ("sau", "Đứng sau số", "chu", "+"), ("nhan", "Chú thích", "chu", "học viên đã tham gia"))
def _so(p, u, d, m):
    num = so_viet(p["so"])
    full = p["so"] + p["sau"]
    px = d.vua(full, .26 * u, .8 * u)
    note = d.dong(p["nhan"], .055 * u, .8 * u) if p["nhan"] else []
    pad = .06 * u
    w = max(d.rong(full, px), *[d.rong(x, .055 * u) for x in note or [""]]) + pad * 2
    h = px * 1.1 + len(note) * .072 * u + pad * 2

    def ve(b, t):
        k = ra(t / 1.3)
        if m["nen"]:
            b.hop(0, 0, w, h, m["nen"], .04 * u, ra(t / .3))
        s = (viet_so(num[0] * k, num[1]) if num and k < 1 else p["so"]) + p["sau"]
        b.chu(w / 2, pad + px * .55, s, px, m["nhan"], "mm", ra(t / .3))
        for i, line in enumerate(note):
            b.chu(w / 2, pad + px * 1.1 + (i + .5) * .072 * u, line, .055 * u, m["mau"], "mm", ra((t - .4) / .4))
    return w, h, 1.4, ve


@the("ds", "Danh sách", 5, ("tieu", "Tiêu đề", "chu", "Ba việc cần làm"), ("dong", "Mỗi dòng một ý", "dong", "Chọn đúng cảnh\nCắt gọn, bỏ chỗ thừa\nThêm chữ và nhạc"))
def _ds(p, u, d, m):
    w, pad, px = .86 * u, .06 * u, .055 * u
    head = d.dong(p["tieu"], .07 * u, w - pad * 2) if p["tieu"] else []
    items = [d.dong(x, px, w - pad * 2 - .1 * u) for x in p["dong"].splitlines() if x.strip()][:9]
    line = .07 * u
    h = pad * 2 + len(head) * .09 * u + (.02 * u if head else 0) + sum(len(x) * line + .025 * u for x in items) - .025 * u

    def ve(b, t):
        if m["nen"]:
            b.hop(0, 0, w, h, m["nen"], .035 * u, ra(t / .3))
        y = pad
        for i, s in enumerate(head):
            b.chu(pad, y + .045 * u, s, .07 * u, m["nhan"], "lm", ra(t / .4))
            y += .09 * u
        y += .02 * u if head else 0
        for i, rows in enumerate(items):
            k = ra((t - .35 - i * .35) / .4)
            r = .036 * u * nay((t - .35 - i * .35) / .4) if k > 0 else 0
            b.hop(pad + .036 * u - r, y + line / 2 - r, r * 2, r * 2, m["nhan"], r, k)
            b.chu(pad + .036 * u, y + line / 2, str(i + 1), .043 * u, tuong_phan(m["nhan"]), "mm", k)
            for s in rows:
                b.chu(pad + .1 * u + (1 - k) * .05 * u, y + line / 2, s, px, m["mau"], "lm", k)
                y += line
            y += .025 * u
    return w, h, .8 + len(items) * .35, ve


@the("ten", "Tên và chức danh", 4, ("ten", "Tên", "chu", "Nguyễn Văn An"), ("vai", "Chức danh", "chu", "Giáo viên STEM"))
def _ten(p, u, d, m):
    a, c, pad = d.vua(p["ten"], .075 * u, .78 * u), .048 * u, .035 * u
    w = max(d.rong(p["ten"], a), d.rong(p["vai"], c)) + pad * 3
    h1, h2 = a * 1.5, c * 1.7 if p["vai"] else 0

    def ve(b, t):
        k, q = ra(t / .45), ra((t - .2) / .45)
        b.hop(0, 0, w * k, h1, m["nen"] or "#14171a", 0)
        b.hop(0, 0, .014 * u, h1 * k, m["nhan"])
        b.chu(pad * 1.4, h1 / 2 + (1 - q) * h1, p["ten"], a, m["mau"], "lm", 1, (0, h1))
        if h2:
            z = ra((t - .3) / .4)
            wide = d.rong(p["vai"], c) + pad * 2.4
            b.hop(0, h1, wide * z, h2, m["nhan"])
            b.chu(pad * 1.4, h1 + h2 / 2, p["vai"], c, tuong_phan(m["nhan"]), "lm", ra((t - .55) / .3))
    return w, h1 + h2, 1.0, ve


@the("tieu", "Tiêu đề lớn", 3, ("tren", "Dòng nhỏ phía trên", "chu", "Phần 1"), ("chinh", "Tiêu đề", "dong", "Bắt đầu từ con số không"))
def _tieu(p, u, d, m):
    px = .115 * u
    rows = d.dong(p["chinh"], px, .84 * u)[:5]
    px = min([px, *[d.vua(x, px, .84 * u) for x in rows]])
    pad = .05 * u if m["nen"] else .01 * u
    w = max([d.rong(x, px) for x in rows] + [d.rong(p["tren"], .055 * u)]) + pad * 2 + .01 * u
    top = .09 * u if p["tren"] else 0
    h = pad * 2 + top + len(rows) * px * 1.22 + .045 * u

    def ve(b, t):
        if m["nen"]:
            b.hop(0, 0, w * ra(t / .4), h, m["nen"])
        b.chu(pad, pad + .035 * u, p["tren"], .055 * u, m["nhan"], "lm", ra((t - .1) / .4))
        for i, s in enumerate(rows):
            y = pad + top + i * px * 1.22
            k = ra((t - .2 - i * .14) / .5)
            b.chu(pad, y + px * .61 + (1 - k) * px * 1.2, s, px, m["mau"], "lm", 1, (y, y + px * 1.22))
        b.hop(pad, h - pad - .018 * u, .2 * u * ra((t - .5) / .5), .014 * u, m["nhan"])
    return w, h, 1.2 + len(rows) * .14, ve


@the("ss", "So sánh hai bên", 5, ("trai", "Tên bên trái", "chu", "Làm tay"), ("dt", "Ý bên trái", "dong", "3 giờ mỗi video\nDễ sót cảnh hay"),
     ("phai", "Tên bên phải", "chu", "Có kho cảnh"), ("dp", "Ý bên phải", "dong", "20 phút mỗi video\nTìm bằng một câu"))
def _ss(p, u, d, m):
    w, gap = .92 * u, .02 * u
    col, pad, px, line = (w - gap) / 2, .035 * u, .044 * u, .058 * u
    sides = [(p["trai"], [x for s in p["dt"].splitlines() for x in [*d.dong(s, px, col - pad * 2), None] if s.strip()]), (p["phai"], [x for s in p["dp"].splitlines() for x in [*d.dong(s, px, col - pad * 2), None] if s.strip()])]
    high = lambda rows: sum(line if x is not None else .018 * u for x in rows)
    head = .1 * u
    h = head + pad * 2 + max(high(s[1]) for s in sides)

    def ve(b, t):
        for i, (name, rows) in enumerate(sides):
            k = ra((t - i * .45) / .45)
            x = i * (col + gap) + (1 - k) * (.08 * u if i else -.08 * u)
            b.hop(x, 0, col, h, m["nen"] or "#14171a", .025 * u, k * (1 if i else .88))
            b.hop(x, 0, col, head, m["nhan"] if i else "#6b7075", .025 * u, k)
            b.hop(x, head / 2, col, head / 2, m["nhan"] if i else "#6b7075", 0, k)
            b.chu(x + col / 2, head / 2, name, d.vua(name, .05 * u, col - pad), tuong_phan(m["nhan"]) if i else "#ffffff", "mm", k)
            y = head + pad
            for j, s in enumerate(rows):
                if s is None:
                    y += .018 * u
                    continue
                b.chu(x + pad, y + line / 2, s, px, m["mau"], "lm", ra((t - .3 - i * .45 - j * .1) / .35))
                y += line
    return w, h, 1.6 + .1 * max(len(s[1]) for s in sides), ve


@the("cot", "Biểu đồ thanh", 5, ("tieu", "Tiêu đề", "chu", "Lượt xem theo tuần"), ("dong", "Mỗi dòng: nhãn: số", "dong", "Tuần 1: 1.200\nTuần 2: 2.800\nTuần 3: 5.400"))
def _cot(p, u, d, m):
    rows = _dong_so(p["dong"]) or [("Nhãn: số", 1.0, "?")]
    w, pad, px = .88 * u, .055 * u, .043 * u
    head = d.dong(p["tieu"], .06 * u, w - pad * 2) if p["tieu"] else []
    each, top = .12 * u, pad + len(head) * .08 * u + (.015 * u if head else 0)
    h, big = top + each * len(rows) + pad * .5, max(r[1] for r in rows) or 1
    wide = w - pad * 2 - max(d.rong(r[2], px) for r in rows) - .025 * u

    def ve(b, t):
        if m["nen"]:
            b.hop(0, 0, w, h, m["nen"], .035 * u, ra(t / .3))
        for i, s in enumerate(head):
            b.chu(pad, pad + (i + .5) * .08 * u, s, .06 * u, m["mau"], "lm", ra(t / .4))
        for i, (name, value, text) in enumerate(rows):
            k, y = ra((t - .3 - i * .15) / .8), top + i * each
            b.chu(pad, y + .025 * u, name, px * .92, m["mau"], "lm", ra((t - .2 - i * .15) / .3))
            long = max(.006 * u, wide * value / big * k)
            b.hop(pad, y + .053 * u, long, .042 * u, m["nhan"], .008 * u, 1 if t > .3 + i * .15 else 0)
            b.chu(pad + long + .015 * u, y + .074 * u, text, px, m["mau"], "lm", ra((t - .7 - i * .15) / .4))
    return w, h, 1.3 + len(rows) * .15, ve


@the("vong", "Vòng phần trăm", 4, ("so", "Phần trăm", "chu", "86"), ("nhan", "Chú thích", "chu", "người xem hết video"))
def _vong(p, u, d, m):
    num = (so_viet(p["so"].rstrip("% ")) or (0, 0))
    r, pad = .21 * u, .05 * u
    note = d.dong(p["nhan"], .052 * u, .62 * u) if p["nhan"] else []
    w = max(r * 2, *[d.rong(x, .052 * u) for x in note or [""]]) + pad * 2
    h = r * 2 + pad * 2 + (len(note) * .068 * u + .02 * u if note else 0)

    def ve(b, t):
        if m["nen"]:
            b.hop(0, 0, w, h, m["nen"], .04 * u, ra(t / .3))
        k = ra((t - .1) / 1.2)
        b.cung(w / 2, pad + r, r, .05 * u, 0, 360, m["mau"], .18 * ra(t / .3))
        b.cung(w / 2, pad + r, r, .05 * u, -90, -90 + 3.6 * min(100, max(0, num[0])) * k, m["nhan"])
        b.chu(w / 2, pad + r, viet_so(num[0] * k, num[1]) + "%", .115 * u, m["mau"], "mm", ra(t / .3))
        for i, s in enumerate(note):
            b.chu(w / 2, pad + r * 2 + .02 * u + (i + .5) * .068 * u, s, .052 * u, m["mau"], "mm", ra((t - .4) / .4))
    return w, h, 1.4, ve


@the("trich", "Câu trích dẫn", 5, ("cau", "Câu nói", "dong", "Làm được một lần thì lần sau sẽ dễ hơn."), ("nguoi", "Người nói", "chu", "Một học viên"))
def _trich(p, u, d, m):
    w, pad, px = .86 * u, .065 * u, .068 * u
    rows = d.dong(p["cau"], px, w - pad * 2)[:9]
    h = pad * 2 + .09 * u + len(rows) * px * 1.35 + (.085 * u if p["nguoi"] else 0)

    def ve(b, t):
        if m["nen"]:
            b.hop(0, 0, w, h, m["nen"], .035 * u, ra(t / .3))
        b.chu(pad - .01 * u, pad - .02 * u, "“", .26 * u, m["nhan"], "lt", ra(t / .4))
        for i, s in enumerate(rows):
            k = ra((t - .25 - i * .18) / .5)
            b.chu(pad, pad + .09 * u + (i + .5) * px * 1.35 + (1 - k) * .03 * u, s, px, m["mau"], "lm", k)
        b.chu(pad, h - pad - .015 * u, p["nguoi"], .046 * u, m["nhan"], "lm", ra((t - .4 - len(rows) * .18) / .4))
    return w, h, 1.0 + len(rows) * .18, ve


@the("buoc", "Bước hướng dẫn", 4, ("so", "Số bước", "chu", "1"), ("chinh", "Việc cần làm", "dong", "Mở kho cảnh"), ("duoi", "Giải thích thêm", "dong", "Gõ một câu tả cảnh bạn cần"))
def _buoc(p, u, d, m):
    w, pad, r = .88 * u, .045 * u, .085 * u
    x0 = pad + r * 2 + .04 * u
    big, small = d.dong(p["chinh"], .064 * u, w - x0 - pad)[:4], (d.dong(p["duoi"], .044 * u, w - x0 - pad)[:4] if p["duoi"] else [])
    body = len(big) * .08 * u + len(small) * .058 * u
    h = max(r * 2, body) + pad * 2

    def ve(b, t):
        if m["nen"]:
            b.hop(0, 0, w * ra(t / .4), h, m["nen"], .035 * u)
        q = r * max(0, nay((t - .15) / .45)) if t > .15 else 0
        b.hop(pad + r - q, h / 2 - q, q * 2, q * 2, m["nhan"], q)
        b.chu(pad + r, h / 2, p["so"], d.vua(p["so"], .11 * u, r * 1.5), tuong_phan(m["nhan"]), "mm", ra((t - .3) / .25))
        y = (h - body) / 2
        for i, s in enumerate(big):
            k = ra((t - .35 - i * .1) / .4)
            b.chu(x0 + (1 - k) * .04 * u, y + .04 * u, s, .064 * u, m["mau"], "lm", k)
            y += .08 * u
        for s in small:
            b.chu(x0, y + .029 * u, s, .044 * u, m["mau"], "lm", .75 * ra((t - .7) / .4))
            y += .058 * u
    return w, h, 1.2, ve


@the("nut", "Nút kêu gọi", 3, ("chinh", "Chữ trên nút", "chu", "Theo dõi kênh"), ("duoi", "Dòng nhỏ bên dưới", "chu", "để xem phần tiếp theo"))
def _nut(p, u, d, m):
    px = d.vua(p["chinh"], .078 * u, .74 * u)
    bw, bh = d.rong(p["chinh"], px) + .14 * u, px * 2
    w = max(bw, d.rong(p["duoi"], .048 * u)) + .06 * u
    h = bh * 1.12 + (.085 * u if p["duoi"] else 0)

    def ve(b, t):
        k = (nay(t / .45) if t < .45 else 1 + .05 * math.sin(min(1, max(0, (t - .9) / .45)) * math.pi)) if t > 0 else 0
        a, c = bw * k, bh * k
        b.hop((w - a) / 2, bh * .56 - c / 2, a, c, m["nhan"], c)
        b.chu(w / 2, bh * .56, p["chinh"], px * max(.05, k), tuong_phan(m["nhan"]), "mm", ra(t / .3))
        b.chu(w / 2, h - .04 * u, p["duoi"], .048 * u, m["mau"], "mm", ra((t - .4) / .4))
    return w, h, 1.45, ve


@the("lenh", "Cửa sổ lệnh", 5, ("tieu", "Tên cửa sổ", "chu", "PowerShell"), ("dong", "Dòng lệnh và kết quả", "dong", "> cutonce tim \"chợ hoa ngày Tết\"\nTìm thấy 12 cảnh"))
def _lenh(p, u, d, m):
    from .chu import ds_phong
    names = ds_phong()
    mono = next((names[k] for k in ("Consolas", "DejaVu Sans Mono", "Menlo") if k in names), None)
    w, pad, px = .9 * u, .04 * u, .04 * u
    rows = []
    for line in p["dong"].splitlines()[:14]:
        while d.rong(line, px, mono) > w - pad * 2 and len(line) > 1:
            k = next(k for k in range(len(line) - 1, 0, -1) if d.rong(line[:k], px, mono) <= w - pad * 2 or k == 1)
            rows.append(line[:k])
            line = line[k:]
        rows.append(line)
    bar, line_h = .075 * u, .06 * u
    h = bar + pad * 1.6 + len(rows) * line_h
    speed, at, start = 38, .4, []
    for s in rows:
        typed = s.lstrip()[:1] in (">", "$")
        start.append((at, typed))
        at += len(s) / speed + .25 if typed else .15

    def ve(b, t):
        k = ra(t / .3)
        b.hop(0, 0, w, h, m["nen"] or "#14171a", .025 * u, k)
        for i, c in enumerate(("#ff5f57", "#febc2e", "#28c840")):
            b.hop(pad + i * .036 * u, bar / 2 - .011 * u, .022 * u, .022 * u, c, .011 * u, k)
        b.chu(w / 2, bar / 2, p["tieu"], .034 * u, m["mau"], "mm", .7 * k)
        for i, (s, (a, typed)) in enumerate(zip(rows, start)):
            if t < a:
                break
            show = s[:int((t - a) * speed) + 1] if typed else s
            y = bar + pad * .8 + (i + .5) * line_h
            b.chu(pad, y, show, px, m["nhan"] if typed else m["mau"], "lm", 1, None, mono)
            if typed and len(show) < len(s):
                b.hop(pad + d.rong(show, px, mono) + .004 * u, y - px * .5, px * .5, px, m["mau"])
    return w, h, at + .2, ve


@the("dem", "Đếm ngược", 3, ("so", "Đếm từ", "chu", "3"))
def _dem(p, u, d, m):
    n = min(60, max(1, int((so_viet(p["so"]) or (3, 0))[0])))
    r = .2 * u
    w = h = r * 2 + .04 * u

    def ve(b, t):
        left, part = n - int(t), t % 1
        if left < 1:
            left, part = 1, .999
        if m["nen"]:
            b.hop(w / 2 - r, h / 2 - r, r * 2, r * 2, m["nen"], r)
        b.cung(w / 2, h / 2, r, .024 * u, -90, 270 - 360 * part, m["nhan"])
        b.chu(w / 2, h / 2, str(left), .2 * u * (1 + .35 * (1 - ra(part / .3))), m["mau"], "mm", min(1, part / .1 + .2))
    return w, h, float(n), ve


@the("khoanh", "Khoanh tròn", 2.5, ("chu", "Chữ bên dưới", "chu", ""))
def _khoanh(p, u, d, m):
    a, c, day = .24 * u, .15 * u, .014 * u
    w = max(a * 2, d.rong(p["chu"], .055 * u)) + .06 * u
    h = c * 2 + .06 * u + (.08 * u if p["chu"] else 0)

    def ve(b, t):
        k = ra(t / .7)
        n = max(2, int(90 * k))
        # một nét tay: đi hơn một vòng, đuôi lệch khỏi đầu
        b.duong([(w / 2 + (a - i * .0006 * u) * math.cos(math.radians(-110 + i * 4.3)), c + .03 * u + (c - i * .0004 * u) * math.sin(math.radians(-110 + i * 4.3))) for i in range(n)] if k > .02 else [], m["nhan"], day)
        b.chu(w / 2, h - .04 * u, p["chu"], .055 * u, m["mau"], "mm", ra((t - .6) / .3))
    return w, h, 1.0, ve


@the("mui", "Mũi tên chỉ", 2.5, ("chu", "Chữ ở đuôi mũi tên", "chu", "Nhìn chỗ này"))
def _mui(p, u, d, m):
    px = .06 * u
    w, h = max(.36 * u, d.rong(p["chu"], px) + .04 * u), .34 * u + (.09 * u if p["chu"] else 0)
    x0, y0, x1, y1 = w * .5, h - (.1 * u if p["chu"] else .02 * u), w * .5 + .12 * u, .03 * u

    def ve(b, t):
        k = ra((t - .15) / .5)
        cong = [((1 - s) ** 2 * x0 + 2 * s * (1 - s) * (x0 - .1 * u) + s * s * x1, (1 - s) ** 2 * y0 + 2 * s * (1 - s) * (y0 - .2 * u) + s * s * y1) for s in [i / 40 * k for i in range(41)]]
        if k > .02:
            b.duong(cong, m["nhan"], .016 * u)
        if t > .5:
            (ax, ay), (bx, by) = cong[-6], cong[-1]
            g, q = math.atan2(by - ay, bx - ax), .075 * u * ra((t - .5) / .2)
            for s in (2.55, -2.55):
                b.duong([(bx, by), (bx + q * math.cos(g + s), by + q * math.sin(g + s))], m["nhan"], .016 * u)
        b.chu(w / 2, h - .045 * u, p["chu"], px, m["mau"], "mm", ra(t / .3))
    return w, h, .9, ve


@the("gia", "Thẻ giá", 4, ("ten", "Tên sản phẩm", "dong", "Móc khoá in 3D"), ("gia", "Giá", "chu", "35.000đ"), ("cu", "Giá cũ (nếu có)", "chu", ""))
def _gia(p, u, d, m):
    w, pad = .62 * u, .045 * u
    rows = d.dong(p["ten"], .052 * u, w - pad * 2)[:3]
    px = d.vua(p["gia"], .12 * u, w - pad * 2)
    h = pad * 2 + len(rows) * .066 * u + px * 1.35 + (.06 * u if p["cu"] else 0)

    def ve(b, t):
        k = nay(t / .45) if t > 0 else 0
        b.hop(w * (1 - k) / 2, h * (1 - k) / 2, w * k, h * k, m["nen"] or "#14171a", .035 * u, ra(t / .2))
        for i, s in enumerate(rows):
            b.chu(w / 2, pad + (i + .5) * .066 * u, s, .052 * u, m["mau"], "mm", ra((t - .25) / .3))
        y = pad + len(rows) * .066 * u
        if p["cu"]:
            b.chu(w / 2, y + .03 * u, p["cu"], .046 * u, m["mau"], "mm", .65 * ra((t - .35) / .3))
            half = d.rong(p["cu"], .046 * u) / 2 + .01 * u
            q = ra((t - .6) / .25)
            if q > .02:
                b.duong([(w / 2 - half, y + .032 * u), (w / 2 - half + half * 2 * q, y + .032 * u)], m["nhan"], .006 * u)
            y += .06 * u
        z = ra((t - .5) / .35)
        b.chu(w / 2, y + px * .72, p["gia"], px * (1 + .25 * (1 - z)), m["nhan"], "mm", z)
    return w, h, 1.0, ve


@the("ket", "Màn kết", 4, ("chinh", "Tên kênh", "dong", "Tên kênh của bạn"), ("duoi", "Lời nhắn", "dong", "Cảm ơn bạn đã xem"), ("nut", "Chữ trên nút", "chu", "Theo dõi"))
def _ket(p, u, d, m):
    w, h = p["_khung"]
    rows, small = d.dong(p["chinh"], .11 * u, .84 * u)[:3], d.dong(p["duoi"], .055 * u, .8 * u)[:3] if p["duoi"] else []
    body = len(rows) * .135 * u + len(small) * .075 * u + (.19 * u if p["nut"] else 0)

    def ve(b, t):
        b.hop(0, 0, w + 1, h + 1, m["nen"] or "#14171a", 0, ra(t / .3))
        y = (h - body) / 2
        for i, s in enumerate(rows):
            k = ra((t - .2 - i * .12) / .5)
            b.chu(w / 2, y + .067 * u + (1 - k) * .12 * u, s, d.vua(s, .11 * u, .88 * u), m["mau"], "mm", 1, (y, y + .135 * u))
            y += .135 * u
        for s in small:
            b.chu(w / 2, y + .037 * u, s, .055 * u, m["mau"], "mm", .8 * ra((t - .6) / .4))
            y += .075 * u
        if p["nut"]:
            k = nay((t - .8) / .4) if t > .8 else 0
            bw, bh = d.rong(p["nut"], .06 * u) + .13 * u, .12 * u
            b.hop(w / 2 - bw * k / 2, y + .12 * u - bh * k / 2, bw * k, bh * k, m["nhan"], bh)
            b.chu(w / 2, y + .12 * u, p["nut"], .06 * u * max(.05, k), tuong_phan(m["nhan"]), "mm", ra((t - .85) / .2))
    return w, h, 1.5, ve


def chuan(x: dict) -> dict:
    """Nội dung thẻ từ trang hoặc từ AI, đã kiểm. Màu nền để trống là không có nền."""
    kind = str(x.get("the", ""))
    if kind not in MUC:
        raise Loi(f"Không có thẻ “{kind[:30]}”.")
    given, mau = x.get("o") if isinstance(x.get("o"), dict) else {}, re.compile(r"#[0-9a-fA-F]{6}")
    pick = lambda k, base: x[k] if isinstance(x.get(k), str) and (mau.fullmatch(x[k]) or (k == "nen" and x[k] == "")) else base
    return {"the": kind, "o": {f["ma"]: str(given.get(f["ma"], f["mau"]))[:800] for f in MUC[kind]["o"]}, "nen": pick("nen", "#14171a"), "mau": pick("mau", "#ffffff"), "nhan": pick("nhan", "#35c878"),
            "phong": str(x.get("phong", ""))[:80]}


def _sap(c: dict, size: tuple[int, int], co: float):
    from .chu import _phong, ds_phong
    font = ds_phong().get(c["phong"]) or _phong()
    u = min(size) * co * NET
    w, h, move, ve = MUC[c["the"]]["ve"]({**c["o"], "_khung": (size[0] * co * NET, size[1] * co * NET)}, u, Do(font), c)
    return math.ceil(w / NET / 2) * 2, math.ceil(h / NET / 2) * 2, move, ve, font


def co_the(c: dict, size: tuple[int, int]) -> tuple[int, int]:
    return _sap(c, size, 1.0)[:2]


def khung_the(sap, t: float):
    w, h, _, ve, font = sap
    pen = But(w * NET, h * NET, font)
    ve(pen, t)
    return pen.anh.reduce(NET)


def dung_the(c: dict, size: tuple[int, int], co: float, frames: int, folder: Path) -> tuple[Path, int]:
    """Phần có chuyển động của thẻ thành một video nền trong suốt được nhớ lại. Trả (tệp, số khung); sau đó giữ khung cuối."""
    sap = _sap(c, size, co)
    n = max(1, min(frames, math.ceil(sap[2] * FPS) + 1))
    out = folder / f"the-{hashlib.sha1(json.dumps([BAN, c, size, round(co, 4), n]).encode()).hexdigest()[:16]}.mov"
    if out.exists():
        os.utime(out)
        return out, n
    part = out.with_suffix(f".{os.getpid()}-{id(sap)}.tam.mov")
    child = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{sap[0]}x{sap[1]}", "-r", str(FPS), "-i", "-", "-c:v", "qtrle", "-g", "15", str(part)],
                             stdin=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    try:
        for i in range(n):
            child.stdin.write(khung_the(sap, i / FPS if i < n - 1 or n < sap[2] * FPS else max(i / FPS, sap[2])).tobytes())
        child.stdin.close()
    except OSError:
        pass
    if child.wait() or not part.exists():
        part.unlink(missing_ok=True)
        raise Loi(f"Không dựng được thẻ {MUC[c['the']]['ten']}.")
    os.replace(part, out)
    return out, n


def anh_mau(ma: str) -> bytes | None:
    """Ảnh nhỏ của thẻ cho kho thẻ trong xưởng: khung giữa lúc chuyển động gần xong."""
    if ma not in MUC:
        return None
    import io

    from PIL import Image
    c = chuan({"the": ma, **({"nen": ""} if ma in ("khoanh", "mui", "nut") else {})})
    if ma == "khoanh":
        c["o"]["chu"] = "Chỗ này"
    sap = _sap(c, (540, 540), .8)
    img = khung_the(sap, sap[2] * (.35 if ma == "dem" else 1))
    img.thumbnail((250, 160))
    back = Image.new("RGB", (270, 176), "#59636b")
    back.paste(img, ((270 - img.width) // 2, (176 - img.height) // 2), img)
    out = io.BytesIO()
    back.save(out, "PNG")
    return out.getvalue()


def cho_trang() -> list[dict]:
    return [{k: v for k, v in m.items() if k != "ve"} for m in MUC.values()]
