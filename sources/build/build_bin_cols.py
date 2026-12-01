#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把双列布局打包成 .bin。与 build_cols.py 使用同一套素材与坐标。"""
import os, json, shutil, subprocess
import build_cols as B
from PIL import Image

FACE_ID = os.environ.get("FACE_ID", "741699100")
OUT_TAG = os.environ.get("OUT_TAG", "v10")

TIME_Y = 136
ROW = 62

ANCHORS = {
    "hour":   (89, TIME_Y,        "0000", "x", 2, "081102"),
    "minute": (89, TIME_Y + ROW,  "0000", "x", 2, "101102"),
    "second": (89, TIME_Y + 2*ROW,"0000", "x", 2, "181102"),
    "calc":   (201, 152, "0002", "v", 3, "082203"),
    "kcal":   (201, 242, "0002", "v", 4, "082304"),
    "steps":  (201, 330, "0002", "v", 5, "082105"),
    "year":   (98,  88, "0002", "v", 4, "081202"),
    "month":  (139, 88, "0002", "v", 2, "101202"),
    "day":    (180, 88, "0002", "v", 2, "181202"),
    "bat":    (118, 470, "0002", "v", 3, "084103"),
}


def main():
    A = B.assets()
    bg = B.build_bg(A)
    W = os.path.join(r"D:\米", "bin-" + OUT_TAG)
    shutil.rmtree(W, ignore_errors=True)
    di = os.path.join(W, "images")
    os.makedirs(di)

    bg.convert("RGB").save(os.path.join(di, "image_0001.png"))
    bg.convert("RGB").save(os.path.join(di, "preview.png"))
    for i in range(10):
        A["x%d" % i].save(os.path.join(di, "imagelist_0000_%04d.png" % i))
        A["m%d" % i].save(os.path.join(di, "imagelist_0001_%04d.png" % i))
        A["v%d" % i].save(os.path.join(di, "imagelist_0002_%04d.png" % i))
    for i in range(7):
        A["w%d" % i].save(os.path.join(di, "imagelist_0003_%04d.png" % i))

    def num(x, y, lst, count, src, zero=False):
        cell = {"0000": B.X["cell"], "0001": B.M["cell"], "0002": B.V["cell"]}[lst]
        adv = {"0000": B.X["adv"], "0001": B.M["adv"], "0002": B.V["adv"]}[lst]
        return {"type": "widge_dignum", "x": x, "y": y, "dataSrc": src,
                "showCount": count, "spacing": adv - cell, "align": 0,
                "showZero": zero,
                "imageList": ["imagelist_%s_%04d" % (lst, i) for i in range(10)]}

    els = [{"type": "element", "x": 0, "y": 0, "image": "image_0001"}]
    for k in ("hour", "minute", "second", "calc", "kcal", "steps",
              "year", "month", "day", "bat"):
        x, y, lst, _, cnt, src = ANCHORS[k]
        els.append(num(x, y, lst, cnt, src, zero=(k in ("hour", "minute", "second"))))
    els.append({"type": "widge_imagelist", "x": 164, "y": 62, "dataSrc": "2012",
                "imageList": ["imagelist_0003_%04d" % i for i in range(7)],
                "imageIndexList": []})

    wf = {"name": "Endfield", "id": FACE_ID, "previewImg": "preview", "faceStyleCount": 1,
          "faces": [{"name": "样式1", "imageDir": "images", "elements": els,
                     "imageDefs": [1], "imageListDefs": [0, 1, 2, 3], "extraProp9": []}]}
    json.dump(wf, open(os.path.join(W, "wfDef.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

    out = os.path.join(r"D:\米", OUT_TAG + ".bin")
    r = subprocess.run(["java", "-Xmx512m", "-cp", r"D:\米\bintool", "Mi8WfBinTool",
                        "pack", W, out, "o66"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    b = bytearray(open(out, "rb").read())
    b[5], b[6], b[22] = 4, 2, 1
    open(out, "wb").write(b)
    print(r.stdout.strip()[-120:], os.path.getsize(out))


if __name__ == "__main__":
    main()
