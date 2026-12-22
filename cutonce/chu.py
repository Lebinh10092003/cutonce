"""Chữ đè lên clip: vẽ thành ảnh trong suốt rồi để ffmpeg phủ lên. Sửa chữ chỉ làm lại đúng đoạn đó."""
from __future__ import annotations

import os
from pathlib import Path

from .chung import Loi

MAU_THU = "ệỗữĐ"
_DS: dict[str, str] | None = None
PHONG = ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"]


def _phong() -> str:
    path = os.environ.get("CUTONCE_FONT") or next((p for p in PHONG if Path(p).exists()), None)
    if not path:
        raise Loi("Không thấy phông chữ đậm nào. Đặt CUTONCE_FONT trỏ tới một tệp .ttf có dấu tiếng Việt.")
    return path


def vi_tri_phu_de(size: tuple[int, int], kieu: dict | None = None) -> tuple[int, int]:
    """(mép trên, chiều cao) của dải phụ đề: khung dọc tránh vùng nút của TikTok và Reels ở đáy."""
    W, H = size
    kieu = kieu or {}
    high = round(min(W, H) * .16 * kieu.get("co", 1) / 2) * 2
    return round(H * kieu.get("cao", .78 if H > W else .88) - high / 2), high


def ve_phu_de(text: str, size: tuple[int, int], out: Path, kieu: dict | None = None) -> Path:
    from PIL import Image, ImageDraw, ImageFont
    kieu = kieu or {}
    W, high = size[0], vi_tri_phu_de(size, kieu)[1]
    img = Image.new("RGBA", (W, high), (0, 0, 0, 0))
    if text:
        draw, px = ImageDraw.Draw(img), round(min(size) * .068 * kieu.get("co", 1))
        while draw.textlength(text, font=(font := ImageFont.truetype(ds_phong().get(kieu.get("phong", "")) or _phong(), px))) > W * .9 and px > 12:
            px -= 2
        draw.text((W / 2, high / 2), text, font=font, fill=kieu.get("mau", "white"), anchor="mm", stroke_width=max(2, px // 9), stroke_fill=(0, 0, 0, 235))
    img.save(out)
    return out


def ve_chu(text: str, size: tuple[int, int], out: Path) -> Path:
    from PIL import Image, ImageDraw, ImageFont
    path = _phong()
    W, H = size
    px, wide = round(min(W, H) * .075), round(W * .86)
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    while True:
        font, lines = ImageFont.truetype(path, px), []
        for para in text.strip().splitlines():
            line = ""
            for word in para.split():
                if line and draw.textlength(f"{line} {word}", font=font) > wide:
                    lines.append(line)
                    line = word
                else:
                    line = f"{line} {word}".strip()
            lines.append(line)
        if px <= 24 or (len(lines) <= 4 and all(draw.textlength(x, font=font) <= wide for x in lines)):
            break
        px = round(px * .9)
    # khung dọc: đặt ở phần trên, tránh vùng nút của TikTok/Reels ở đáy
    draw.multiline_text((W / 2, H * (.16 if H > W else .82)), "\n".join(lines), font=font, fill="white", anchor="mm", align="center",
                        spacing=px * .25, stroke_width=max(2, px // 12), stroke_fill=(0, 0, 0, 230))
    img.save(out)
    return out


def ds_phong() -> dict[str, str]:
    """Tên -> tệp của những phông đậm có đủ dấu tiếng Việt trên máy này. Thêm phông: bỏ tệp .ttf/.otf vào thư mục `phong` của kho."""
    global _DS
    if _DS is None:
        from PIL import ImageFont

        from .chung import thu_muc_du_lieu
        win, lin = "C:/Windows/Fonts/", "/usr/share/fonts/truetype/"
        known = {"Segoe UI": [win + "segoeuib.ttf"], "Segoe UI Đen": [win + "seguibl.ttf"], "Arial": [win + "arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"],
                 "Tahoma": [win + "tahomabd.ttf"], "Verdana": [win + "verdanab.ttf"], "Impact": [win + "impact.ttf", "/System/Library/Fonts/Supplemental/Impact.ttf"],
                 "Times New Roman": [win + "timesbd.ttf"], "Georgia": [win + "georgiab.ttf", "/System/Library/Fonts/Supplemental/Georgia Bold.ttf"],
                 "Consolas": [win + "consolab.ttf"], "DejaVu Sans": [lin + "dejavu/DejaVuSans-Bold.ttf"], "DejaVu Serif": [lin + "dejavu/DejaVuSerif-Bold.ttf"], "Noto Sans": [lin + "noto/NotoSans-Bold.ttf"]}
        found = {k: next((p for p in v if Path(p).exists()), None) for k, v in known.items()}
        for f in sorted((thu_muc_du_lieu() / "phong").glob("*.[to]tf")):
            found[f.stem] = str(f)
        if named := os.environ.get("CUTONCE_FONT"):
            found["Phông của bạn"] = named

        def du_dau(path):
            try:
                font = ImageFont.truetype(path, 40)
                empty = bytes(font.getmask("\uffff"))
                return all(bytes(font.getmask(ch)) != empty for ch in MAU_THU)
            except OSError:
                return False
        _DS = {k: p for k, p in found.items() if p and du_dau(p)}
    return _DS


def ve_lop_chu(c: dict, size: tuple[int, int], out: Path | None, hien: int | None = None) -> tuple[int, int]:
    """Vẽ một lớp chữ vào ảnh trong suốt vừa khít. `hien`: chỉ hiện chừng này từ đầu (hiệu ứng gõ), các từ sau vẫn giữ chỗ. Trả cỡ ảnh."""
    from PIL import Image, ImageDraw, ImageFont
    px = max(8, round(min(size) * c["cochu"]))
    font = ImageFont.truetype(ds_phong().get(c["phong"]) or _phong(), px)
    wide, line_h = size[0] * .9, round(px * 1.22)
    lines: list[list[str]] = []
    for para in (c["chu"].strip() or " ").splitlines():
        row: list[str] = []
        for word in para.split():
            if row and font.getlength(" ".join([*row, word])) > wide:
                lines.append(row)
                row = []
            row.append(word)
        lines.append(row)
    stroke = max(2, px // 11) if c["vien"] else 0
    pad = stroke + round(px * (.38 if c["nen"] else .12))
    inner = max(font.getlength(" ".join(r)) for r in lines)
    W, H = round((inner + pad * 2) / 2 + .5) * 2, round((line_h * len(lines) + pad * 2) / 2 + .5) * 2
    if out is None:
        return W, H
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    if c["nen"]:
        draw.rounded_rectangle((0, 0, W - 1, H - 1), radius=round(px * .22), fill=c["nen"])
    left = len(c["chu"].split()) if hien is None else hien
    for i, row in enumerate(lines):
        x = {"trai": pad, "giua": (W - font.getlength(" ".join(row))) / 2, "phai": W - pad - font.getlength(" ".join(row))}[c["canh"]]
        shown = " ".join(row[:max(0, left)])
        left -= len(row)
        if shown:
            draw.text((x, pad + line_h * (i + .5)), shown, font=font, fill=c["mau"], anchor="lm", stroke_width=stroke, stroke_fill=c["vien"] or None)
    img.save(out)
    return W, H
