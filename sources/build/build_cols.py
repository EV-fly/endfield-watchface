#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""终末地表盘 · 双列版：左侧时分秒竖排，右侧心率/卡路里/步数竖排。"""
import os, base64, io, json
from PIL import Image, ImageDraw

HERE = r"D:\米\face-build"
SHEET = Image.open(os.path.join(HERE, "sheet.png")).convert("RGBA")
RAW = Image.open(os.path.join(HERE, "bg.png")).convert("RGBA")

# 三档字号：t=44px  m=30px  v=23px
T = dict(cell=37, adv=26, h=44, row_y=0)
X = dict(cell=42, adv=30, h=50, row_y=170)
M = dict(cell=26, adv=20, h=30, row_y=52)
V = dict(cell=21, adv=15, h=23, row_y=90)
W_CELL, W_ROW, W_H = 38, 124, 15

DATE_Y = 88
DOTS = [99, 140]
BAR_Y = 448
PCT_POS = (121, 470)

ANCHORS = {
    "hour":   (89, 136, "x"),
    "minute": (89, 198, "x"),
    "second": (89, 260, "x"),
    "calc":   (201, 152, "v"),
    "kcal":   (201, 242, "v"),
    "steps":  (201, 330, "v"),
    "year":   (98,  DATE_Y, "v"),
    "month":  (139, DATE_Y, "v"),
    "day":    (180, DATE_Y, "v"),
    "week":   (164, 62, "w"),
    "bat":    (118, 470, "v"),
}


def chev_poly(x0, y0, w=9.2, h=14.4):
    pts = [(1.15,27),(1.15,23),(13.28,2),(16.74,0),(27.51,0),(30.97,6),
           (20.58,24),(20.58,26),(30.97,44),(27.51,50),(16.74,50),(13.28,48)]
    return [(x0 + px * w / 31.78, y0 + py * h / 50.0) for px, py in pts]


def assets():
    A = {}
    for i in range(10):
        A["x%d" % i] = SHEET.crop((i*X["cell"], X["row_y"], i*X["cell"] + X["cell"], X["row_y"] + X["h"]))
        A["t%d" % i] = SHEET.crop((i*T["cell"], 0, i*T["cell"] + T["cell"], T["h"]))
        A["m%d" % i] = SHEET.crop((i*M["cell"], M["row_y"], i*M["cell"] + M["cell"], M["row_y"] + M["h"]))
        A["v%d" % i] = SHEET.crop((i*V["cell"], V["row_y"], i*V["cell"] + V["cell"], V["row_y"] + V["h"]))
    for i in range(7):
        A["w%d" % i] = SHEET.crop((i*40, W_ROW, i*40 + W_CELL, W_ROW + W_H))
    A["pct"] = SHEET.crop((240, V["row_y"], 262, V["row_y"] + V["h"]))
    return A


def build_bg(A):
    bg = RAW.copy()
    d = ImageDraw.Draw(bg)
    for x in DOTS:
        d.rectangle([x, DATE_Y + 16, x + 1, DATE_Y + 17], fill=(92, 92, 92))
    bg.alpha_composite(A["pct"], PCT_POS)
    for i in range(20):
        d.polygon(chev_poly(14 + i * 9.2, BAR_Y), fill=(22, 22, 22, 255))

    # 秒下方的装饰符号：与秒同宽（72），下沿对齐「步数」下沿 373
    g = Image.open(os.path.join(HERE, "glyph34.png")).convert("RGBA")
    g = g.resize((50, 50), Image.LANCZOS)
    r0, g0, b0, a0 = g.split()
    a0 = a0.point(lambda a: int(a * 0.16))
    bg.alpha_composite(Image.merge("RGBA", (r0, g0, b0, a0)), (28, 322))

    # 中间竖向频谱：右端对齐 x=112，向左伸展，顶部对齐 BPM(136)，底部对齐步数(373)
    import math, random
    random.seed(23)
    top, bottom, pitch, right = 136, 373, 4, 112
    yellows = set(random.sample(range((bottom - top) // pitch), 11))
    y, i = top, 0
    while y < bottom:
        env = 0.5 + 0.5 * math.sin(i * 0.22)
        ln = int(5 + 14 * env * (0.45 + random.random()))
        ln = max(5, min(19, ln))
        col = (255, 250, 0) if i in yellows else (203, 203, 199)
        d.rectangle([right - ln, y, right, y + 1], fill=col)
        y += pitch
        i += 1
    return bg


def uri(im):
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


HTML = """<!doctype html>
<html lang="zh"><head><meta charset="utf-8"><title>终末地表盘 · 双列版</title>
<style>
  html,body{{margin:0;background:#111;color:#ddd;font:13px/1.6 "Segoe UI",system-ui;
             display:flex;gap:32px;padding:24px;align-items:flex-start}}
  .device{{position:relative;width:212px;height:520px;border-radius:106px;overflow:hidden;
           background:#F4F4F2;box-shadow:0 0 0 6px #222,0 0 0 8px #3a3a3a}}
  .device img{{position:absolute;display:block}}
  .cap{{font-size:11px;color:#888;text-align:center;margin-top:8px}}
</style></head><body>
<div><div class="device" id="d1"></div><div class="cap">1:1（212×520）</div></div>
<div><div class="device" id="d2" style="transform:scale(1.6);transform-origin:top left;margin:0 128px 320px 0"></div><div class="cap">1.6×</div></div>
<script>
const BG = "{bg}";
const IMG = {imgs};
const META = {meta};
const A = {anchors};

function el(host, src, x, y){{
  const i = new Image(); i.src = src; i.style.left = x+'px'; i.style.top = y+'px';
  host.appendChild(i); return i;
}}
function digits(host, kind, text, right, y){{
  const k = META[kind];
  const total = k.cell + (text.length-1)*k.adv;
  let x = right - total;
  for (const ch of text) {{
    if (ch !== ' ') el(host, IMG[kind + ch], x, y);
    x += k.adv;
  }}
}}
const pad = (n,w) => String(n).padStart(w,'0');
function render(host){{
  host.innerHTML = '';
  el(host, BG, 0, 0);
  const d = new Date();
  digits(host, A.hour[2],   pad(d.getHours(),2),   A.hour[0],   A.hour[1]);
  digits(host, A.minute[2], pad(d.getMinutes(),2), A.minute[0], A.minute[1]);
  digits(host, A.second[2], pad(d.getSeconds(),2), A.second[0], A.second[1]);
  digits(host, A.calc[2],   '72',   A.calc[0],   A.calc[1]);
  digits(host, A.kcal[2],   '231',  A.kcal[0],   A.kcal[1]);
  digits(host, A.steps[2],  '12847', A.steps[0],  A.steps[1]);
  digits(host, 'v', String(d.getFullYear()), A.year[0], A.year[1]);
  digits(host, 'v', pad(d.getMonth()+1,2), A.month[0], A.month[1]);
  digits(host, 'v', pad(d.getDate(),2), A.day[0], A.day[1]);
  el(host, IMG['w' + ((d.getDay()+6) % 7)], A.week[0], A.week[1]);
  digits(host, 'v', '66', A.bat[0], A.bat[1]);
}}
const h1 = document.getElementById('d1'), h2 = document.getElementById('d2');
function tick(){{ render(h1); render(h2); }}
tick(); setInterval(tick, 1000);
</script>
</body></html>
"""


def main():
    A = assets()
    bg = build_bg(A)
    bg.save(os.path.join(HERE, "bg_static.png"))
    meta = {"t": T, "m": M, "v": V, "x": X}
    html = HTML.format(bg=uri(bg), imgs=json.dumps({k: uri(v) for k, v in A.items()}),
                       meta=json.dumps(meta), anchors=json.dumps(ANCHORS))
    p = os.path.join(HERE, "preview.html")
    open(p, "w", encoding="utf-8").write(html)
    print(p)


if __name__ == "__main__":
    main()
