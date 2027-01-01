#!/usr/bin/env python3
"""Clankz skin: writes the Plugin Skins folder (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

  PEDAL  the silver and black drive box (all of it live: knobs, toggles, footswitches) and four Q-Link columns beside it.
  MORE   clean path, cabinet, gate and output.
  BENT   the circuit-bent board (tools/bent_board.py + tools/bent_spec.py), two Q-Link columns.

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--scene <dir> [--page more]]
MIT, (c) 2026 GreasyCratez.
"""
import argparse
import os
import shutil
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, knob_overlay_data, menu_overlay_data, overlay_component,  # noqa: E402
                    knob_filmstrip_data)
import bent_board  # noqa: E402
import bent_spec   # noqa: E402
import face3d as F  # noqa: E402
import params as T  # noqa: E402
import stomp3d     # noqa: E402
import skin        # noqa: E402

P = {n: i for i, n in enumerate(T.NAMES)}
R = "%d %d %d %d"
BGC = "ff5e4330"                                       # the desk's brown, so a late picture never flashes grey
FRAMES = 64
DEMO_TEXT = {"Drive": "62 %", "Level": "50 %", "Blend": "70 %", "Bass": "+3.0 dB", "Lo Mids": "-4.0 dB", "Hi Mids": "+4.0 dB", "Treble": "+2.0 dB"}

PEDAL = [["Drive", "Level", "Blend", "Master"], ["Bass", "Lo Mids", "Hi Mids", "Treble"],
         ["Attack", "Grunt", "Lo Mid Freq", "Hi Mid Freq"], ["Distortion", "Engage", "Gate", "Tight"]]
MORE = [["Input", "Clean LP", "Clean Phase", "Keep Lows"], ["Cabinet", "Gate", "Tight"], ["Master", "Distortion", "Engage"]]
LABELS = {"Lo Mid Freq": "LO FREQ", "Hi Mid Freq": "HI FREQ", "Distortion": "DRIVE ON", "Engage": "EFFECT ON", "Clean LP": "LOW PASS"}
BUTTONS = ("Distortion", "Engage", "Keep Lows", "Clean Phase")


def H(name):
    return "Parameter %d" % P[name]


def slug(p):
    return p.lower().replace(" ", "_").replace("/", "_")


def cap(wg, p, cx, cy, d, pre, **kw):
    wg.append(dict(kind="button", id="%s %s" % (pre, p), param=p, cx=cx, cy=cy, size=d, draw=lambda dr, x, y, k, on: None,
                   color=(214, 216, 220), lit=(70, 150, 255), off="%s_%s_off.png" % (pre, slug(p)), on="%s_%s_on.png" % (pre, slug(p)),
                   pad=8, pad_y=8, pure=1.2, glow=.8, **kw))


def pedal_widgets():
    wg = []
    for p, x, y, _ in F.KNOBS:
        wg.append(dict(kind="chick", id="p " + p, param=p, cx=x, cy=y))
    for p, x, y, pos in F.TOGGLES:
        wg.append(dict(kind="lever", id=p, param=p, cx=x, cy=y, pos=pos, drag="Vertical"))
    for p, x, y in F.LAMPS:
        wg.append(dict(kind="led", id=p, param=p, cx=x, cy=y, frames=2, strip="led_%s.png" % slug(p)))
    for p, x, y, _ in F.FEET:
        wg.append(dict(kind="stomp", id=p, param=p, cx=x, cy=y, size=F.FOOT_D))
    for x, col in zip(F.COLX, PEDAL):
        for y, p in zip(F.ROWS, col):
            word = LABELS.get(p, p.upper())
            if p in BUTTONS:
                cap(wg, p, x, y - 8, F.DKEY, "d")
                wg[-1].update(label=word, label_at=(x, y - 45))
            else:
                wg.append(dict(kind="knob", id="d " + p, param=p, cx=x, cy=y, wx=x, wy=y + 51, size=F.DKNOB, style="deck", ww=88, wh=28,
                               label=word, label_at=(x, y - 49), frames=FRAMES))
    return wg


def more_widgets():
    wg = []
    for c, col in enumerate(MORE):
        x = F.MCOLS[c]
        for r, p in enumerate(col):
            y = F.MROWS[r]
            word = LABELS.get(p, p.upper())
            if p in BUTTONS:
                cap(wg, p, x - 76, y, F.DKEY, "x")
                wg[-1].update(label=word, label_at=(x + 44, y))
            else:
                wg.append(dict(kind="knob", id="x " + p, param=p, cx=x - 76, cy=y, wx=x + 44, wy=y + 17, size=F.DKNOB, style="deck", ww=124, wh=30,
                               label=word, label_at=(x + 44, y - 19), frames=FRAMES))
    return wg


def place(ch, widgets):
    """skin.place for the house parts; the pointer slabs take their box from the baked strip."""
    out = []
    for w in widgets:
        if w["kind"] == "chick":
            c, a = ch.a["knobs"][w["param"]]["c"], ch.a["chick"]
            w = dict(w, kind="knob", chick=True, cell=[int(round(c[0] + a["dx"])), max(0, int(round(c[1] + a["dy"]))), a["w"], a["h"]],
                     knob=[0, 0, a["w"], a["h"]], value=None, strip="chick.png", frames=a["frames"], style="chick")
            out.append(w)
        else:
            out.extend(dict(q, src=w) for q in skin.place(ch, [w]))
    return out


ORDER = {"led": 0, "knob": 1, "lever": 2, "button": 3, "stomp": 4}


def page_children(face):
    return [skin.entry_for(w, H, [("Data", H(w["param"]))]) for w in sorted(face, key=lambda w_: ORDER[w_["kind"]])]


def rects(face, columns, pre, ch):
    """Each Q-Link column's live frame: round its controls and every word that belongs to them, under the column's title."""
    by = {w["param"]: w for w in face if w.get("id", "").startswith(pre + " ")}
    out = []
    for c, col in enumerate(columns):
        boxes = []
        for p in col:
            w = by[p]
            boxes.append(w.get("box") or w["cell"])
            size = 19 if pre == "d" else 21
            tw = ImageFont.truetype(F.SEMI, size).getlength(w["label"]) + 12
            lx, ly = w["src"]["label_at"]
            boxes.append(ch.rect(lx - tw / 2, ly - size * .5, tw, size))
            if w["src"].get("ww"):
                s = w["src"]
                boxes.append(ch.rect(s["wx"] - s["ww"] / 2, s["wy"] - s["wh"] / 2, s["ww"], s["wh"]))
        x0, y0 = min(v[0] for v in boxes) - 2, min(v[1] for v in boxes) - 2
        x1, y1 = max(v[0] + v[2] for v in boxes) + 2, max(v[1] + v[3] for v in boxes) + 2
        if pre == "d":                                          # never up into the title, never out of the box
            t = ch.rect(F.COLX[c] - 45, 32, 90, 24)
            y0 = max(y0, int(t[1] + t[3] + 2))
        else:
            x0, x1, y0, y1 = x0 - 5, x1 + 5, y0 - 5, y1 + 5
        out.append("%d %d %d %d" % (x0, y0, int(round(x1 - x0)), int(round(y1 - y0))))
    return out


def build_tui(pedal, more, cells, r1, r2):
    defs = list(cells.items())
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), BGC)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), BGC)))

    def tab(name, i, kids, bg, q):
        return obj(("version", 1), ("tabName", name), ("fnKeyIndex", i), ("fnKeySubIndex", 0),
                   ("componentDefinition", component_definition([], kids, BGC, bg_image=bg)), ("qlinkBoundsData", q))
    tabs = [tab("PEDAL", 0, page_children(pedal), "bg_pedal.png", r1), tab("MORE", 1, page_children(more), "bg_more.png", r2)]
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(tab("BENT", 2, bchildren, "bg_bent.png", brects))
    replacements = [obj(("key", H(n)), ("value", list(c))) for n, c in T.CHOICES.items()]
    replacements += [obj(("key", H(n)), ("value", ["Off", "On"])) for n in T.BOOLS]
    names = [k for k, _ in defs]
    if len(set(names)) != len(names):
        sys.exit("make_skin: a definition name is used twice")
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements), ("info", obj(("version", 1), ("type", "CompleteDescription"))), ("tabs", tabs))
    return obj(("pageData", page))


def build_qlinks():
    def qmap(cols):
        m = {}
        for c, params in enumerate(cols):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    pages = [(1, 1, PEDAL), (2, 1, MORE), (3, 1, bent_spec.qlink_columns(bent_spec.SPEC))]
    entries = [obj(("Tab", t), ("SubTab", s), ("Bank Direction", "Column"), ("Q-Links", qmap(c))) for t, s, c in pages]
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))), ("Program Mode Q-Links", qmap(PEDAL)))


def render_preview(bg, face, assets, demo=None, frames=()):
    """demo: name -> position 0..1 of the control (params.json's defaults are already positions)."""
    norm = {**T.DEFAULTS, **(demo or {})}
    text = dict(T.TEXTS)
    if demo:
        for n, v in demo.items():
            if n in T.CHOICES:
                text[n] = T.CHOICES[n][int(round(v * (len(T.CHOICES[n]) - 1)))]
            else:
                text[n] = DEMO_TEXT.get(n, text.get(n, ""))
    im = bg.convert("RGBA")
    font = ImageFont.truetype(F.SEMI, 21)
    for w in sorted(face, key=lambda w_: ORDER[w_["kind"]]):
        skin.preview(im, w, assets, lambda p: norm[p], text.get(w["param"], ""), font, F.VALUE)
    for q in frames:
        x, y, w_, h = map(int, q.split())
        ImageDraw.Draw(im).rounded_rectangle([x, y, x + w_, y + h], radius=10, outline=(255, 138, 0, 255), width=3)
    return im


PAGES = {"": (pedal_widgets, "build_pedal"), "more": (more_widgets, "build_more")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--scene")
    ap.add_argument("--page", default="")
    a = ap.parse_args()
    if a.scene:
        widgets, build = PAGES[a.page or ""]
        getattr(F, build)(widgets()).export(a.scene)
        return
    chp = stomp3d.Chassis(os.path.join(HERE, "chassis"))
    chm = stomp3d.Chassis(os.path.join(HERE, "chassis_more"))
    pedal = place(chp, pedal_widgets())
    more = place(chm, more_widgets())
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    pointers = {"deck": dict(color=(255, 255, 255), edge=(0, 0, 0, 90), width=4.6, r0=.10, r1=.76, frames=FRAMES)}
    save("chick.png", chp.img("chick.png"))
    for pre, wg, ch in (("p_", pedal, chp), ("x_", more, chm)):
        for w in wg:                                        # each page's parts get their own names
            if w["kind"] in ("knob", "stomp") and not w.get("chick") and w.get("strip"):
                w["strip"] = pre + w["strip"]
            if w["kind"] == "button":
                w["on"], w["off"] = pre + w["on"], pre + w["off"]
        skin.save_parts(ch, [w for w in wg if not w.get("chick")], save, pointers, F.SEMI)
    bgs = {"pedal": chp.background(), "more": chm.background()}
    for n, im in bgs.items():
        im.convert("RGB").save(os.path.join(a.out, "bg_%s.png" % n), optimize=True)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cells = {}
    for wg in (pedal, more):
        cells.update(skin.defs(wg, F.VALUE, height=25.0, toggle_overlay=""))
    r1, r2 = rects(pedal, PEDAL, "d", chp), rects(more, MORE, "x", chm)
    tui = build_tui(pedal, more, cells, r1, r2)
    for name, data in (("TUI.json", tui), ("Q-Links.json", build_qlinks())):
        with open(os.path.join(a.out, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(dump_json(data) + "\n")

    if a.preview:
        if os.path.isdir(a.preview):
            shutil.rmtree(a.preview)
        os.makedirs(a.preview)
        demo = {"Drive": .62, "Level": .5, "Blend": .7, "Bass": .625, "Lo Mids": .333, "Hi Mids": .667, "Treble": .583,
                "Attack": 1.0, "Grunt": .5, "Lo Mid Freq": .5, "Hi Mid Freq": 1.0}
        shots = [("PEDAL", render_preview(bgs["pedal"], pedal, assets, demo)), ("PEDAL (Q-Links)", render_preview(bgs["pedal"], pedal, assets, demo, r1)),
                 ("MORE", render_preview(bgs["more"], more, assets)), ("MORE (Q-Links)", render_preview(bgs["more"], more, assets, frames=r2)),
                 ("BENT", bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO))]
        for name, im in shots:
            im.convert("RGB").save(os.path.join(a.preview, "Clankz - %s.png" % name))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
