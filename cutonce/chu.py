"""Chữ đè lên clip: vẽ thành ảnh trong suốt rồi để ffmpeg phủ lên. Sửa chữ chỉ làm lại đúng đoạn đó."""
from __future__ import annotations

import os
from pathlib import Path

from .chung import Loi

PHONG = ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"]


def ve_chu(text: str, size: tuple[int, int], out: Path) -> Path:
    from PIL import Image, ImageDraw, ImageFont
    path = os.environ.get("CUTONCE_FONT") or next((p for p in PHONG if Path(p).exists()), None)
    if not path:
        raise Loi("Không thấy phông chữ đậm nào. Đặt CUTONCE_FONT trỏ tới một tệp .ttf có dấu tiếng Việt.")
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
