"""Bảng chọn cảnh để người duyệt nhìn một lần: mỗi nhịp một hàng, bấm ảnh khác để đổi, cuối trang có sẵn lệnh duyệt."""
from __future__ import annotations

import base64
import html
import json
from pathlib import Path

from .chung import doc_json, dong_ho

CSS = """*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,"Segoe UI",sans-serif;background:#f4f4f1;color:#1b1b1a}
main{max-width:1240px;margin:0 auto;padding:24px 20px 150px}h1{font-size:24px;margin:0 0 4px}p{margin:0 0 20px;color:#55554f}
section{border-top:1px solid #c9c9c2;padding:16px 0}h2{font-size:16px;margin:0}h2 span{font-weight:400;color:#55554f}.why{margin:2px 0 10px;color:#55554f}
.row{display:flex;gap:10px;flex-wrap:wrap}button.c{display:flex;flex-direction:column;justify-content:flex-start;align-items:stretch;width:186px;padding:0;border:3px solid transparent;background:#fff;text-align:left;cursor:pointer;font:inherit;color:inherit}
button.c[aria-pressed=true]{border-color:#0a7d3c}button.c:focus-visible{outline:3px solid #1b1b1a}.c img{width:100%;height:120px;object-fit:contain;background:#1b1b1a;display:block}
.c div{padding:6px 8px;font-size:12.5px;line-height:1.4;overflow-wrap:anywhere}.none{color:#a32017;font-weight:600}
footer{position:fixed;inset:auto 0 0;background:#1b1b1a;color:#fff;padding:14px 20px}footer div{max-width:1240px;margin:auto;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
code{flex:1;min-width:260px;font:13px/1.5 ui-monospace,Consolas,monospace;overflow-wrap:anywhere;user-select:all}footer button{font:inherit;padding:8px 16px;border:0;background:#fff;color:#1b1b1a;cursor:pointer}
@media(max-width:560px){button.c{width:calc(50% - 5px)}}"""
JS = """const goc=JSON.parse(document.getElementById('goc').textContent),lenh=document.getElementById('lenh');
function viet(){const d=[];document.querySelectorAll('section').forEach(s=>{const n=s.dataset.n,b=s.querySelector('[aria-pressed=true]'),m=b?b.dataset.m:'';if(m!==goc.chon[n])d.push(n+'='+(m||'bo'))});
lenh.textContent='cutonce duyet "'+goc.viec+'"'+(d.length?' --doi '+d.join(' '):'')}
document.addEventListener('click',e=>{const b=e.target.closest('button.c');if(b){const on=b.getAttribute('aria-pressed')==='true';b.closest('section').querySelectorAll('button.c').forEach(x=>x.setAttribute('aria-pressed','false'));b.setAttribute('aria-pressed',String(!on));viet()}
if(e.target.id==='chep'){const r=document.createRange();r.selectNodeContents(lenh);getSelection().removeAllRanges();getSelection().addRange(r);if(navigator.clipboard)navigator.clipboard.writeText(lenh.textContent).then(()=>e.target.textContent='Đã chép',()=>{})}});viet()"""


def viet_bang(viec) -> Path:
    plan, cands = viec.dan_y(), viec._uv()["nhip"]
    picks = {p["nhip"]: p for p in doc_json(viec.tep("chon.json"))["chon"]}
    rows = viec.kho.canh([c["canh"] for b in cands for c in b["ung_vien"]])
    e = html.escape
    parts = []
    for beat, found in zip(plan["nhip"], cands):
        n = found["nhip"]
        pick = picks[n]
        cells = []
        for c in found["ung_vien"]:
            if c["canh"] is None:
                cells.append(f'<button class="c" data-m="{c["ma"]}" aria-pressed="true"><div><b>{c["ma"]}</b><br>Đồ hoạ HTML: {e(Path(c["tep"]).name)}</div></button>')
                continue
            row = rows[c["canh"]]
            card = json.loads(row["card"] or "{}")
            note = " · ".join(x for x in (card.get("mo_ta"), "có chữ đè" if card.get("co_chu") else "", card.get("loi_hinh")) if x)
            mark = " · dự phòng" if c["ma"] == pick["du_phong"] else ""
            cells.append(f"""<button class="c" data-m="{c['ma']}" aria-pressed="{'true' if c['ma'] == pick['chinh'] else 'false'}"><img alt="{e(note or 'cảnh ' + c['ma'])}" src="data:image/jpeg;base64,{base64.b64encode(row['thumb']).decode()}">
<div><b>{c['ma']}</b>{mark} · {dong_ho(c['tu'])}–{dong_ho(c['den'])}<br>{e(Path(c['tep']).name)}{'<br>' + e(note) if note else ''}{'<br>“' + e(c['loi'][:110]) + '”' if c['loi'] else ''}</div></button>""")
        why = e(pick["ly_do"]) if pick["chinh"] else f'<span class="none">Thiếu cảnh: {e(pick["ly_do"])}</span>'
        if found.get("kho_thieu"):
            why += ' <span class="none">Kho nhiều khả năng không có cảnh này.</span>'
        parts.append(f'<section data-n="{n}"><h2>{n}. {e(beat["y"])} <span>{beat["giay"]:g} giây{", giữ lời" if beat["loai"] == "loi" else ""}</span></h2><div class="why">{why}</div><div class="row">{"".join(cells)}</div></section>')
    goc = json.dumps({"viec": str(viec.folder), "chon": {n: p["chinh"] for n, p in picks.items()}}, ensure_ascii=False).replace("<", "\\u003c")
    out = viec.tep("bang-chon.html")
    out.write_text(f"""<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Chọn cảnh: {e(plan.get('tieu_de', viec.ten))}</title><style>{CSS}</style>
<main><h1>{e(plan.get('tieu_de', viec.ten))}</h1><p>Viền xanh là cảnh sẽ dùng. Bấm ảnh khác để đổi, bấm lại ảnh đang chọn để bỏ nhịp. Xong thì chạy lệnh ở cuối trang.</p>{''.join(parts)}</main>
<footer><div><code id="lenh"></code><button id="chep">Chép lệnh</button></div></footer><script type="application/json" id="goc">{goc}</script><script>{JS}</script></html>""", encoding="utf-8")
    return out
