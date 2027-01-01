"""bent_spec.py - Clankz's BENT page: what goes on its board (drawn by tools/bent_board.py, the family's shared board;
this file only says what is on this plugin's board).

The board is the drive's insides: two clipper chips, the blend and the EQ. The bends:
  LOOSE RIVET  the drive cuts in and out       STARVE     the chip's supply starved, lopsided sputter
  RING LEAK    a carrier leaks into the drive  RAIL SAG   the rails give way under loud notes
  DEAD ZONE    crossover gap                   FOLD BACK  the wave folds back on itself
  CHATTER      a relay chattering              BEND       the toggle that switches all of it in
Gunmetal solder mask, a rivet robot in the copper, REV GC-220.

Q-Links in COLUMNS; bent_board.py stays byte-identical to the family's master (layout registered at run time).
MIT, (c) 2026 GreasyCratez.
"""
from PIL import Image, ImageDraw

import bent_board as bb

bb.MASKS["gunmetal"] = dict(sub=(24, 28, 33), pour=(46, 53, 61), hi=(66, 74, 84), hi2=(102, 112, 124), hatch=(86, 96, 108),
                            panel=(19, 22, 26), line=(228, 232, 236), dim=(192, 200, 210), edge=(8, 9, 11), bevel=(120, 170, 255))

_mascot = bb.mascot_mask


def _mascot_mask(kind, x, y, s=1.0):
    if kind != "rivetbot":
        return _mascot(kind, x, y, s)
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    at = lambda px, py: (bb.P(x + px * s), bb.P(y + py * s))  # noqa: E731
    box = lambda a, b, c, e, r=8, fill=255: d.rounded_rectangle([at(a, b), at(c, e)], radius=bb.P(r * s), fill=fill)  # noqa: E731
    oval = lambda cx, cy, r, fill=255: d.ellipse([at(cx - r, cy - r), at(cx + r, cy + r)], fill=fill)  # noqa: E731
    box(76, 4, 84, 28, 2)
    oval(80, 6, 8)
    box(34, 24, 126, 96, 16)                                                  # head
    for ex in (58, 102):
        oval(ex, 54, 15, 0)
        oval(ex, 54, 6)
    for k in range(5):
        box(56 + 11 * k, 76, 61 + 11 * k, 88, 2, 0)
    box(22, 46, 34, 74, 4)
    box(126, 46, 138, 74, 4)
    box(64, 96, 96, 106, 2)
    box(28, 106, 132, 158, 14)                                                # body
    for px, py in ((40, 118), (120, 118), (40, 146), (120, 146), (44, 36), (116, 36), (44, 86), (116, 86)):
        oval(px, py, 4.5, 0)
    oval(80, 132, 16, 0)
    oval(80, 132, 8)
    return m, [], []


bb.mascot_mask = _mascot_mask

# ---- the two-column layout -----------------------------------------------------------------------------------------
COL_X = (40, 962)
ROW_Y = (44, 186, 328, 470)


def _slot_box(row, col):
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


_layout = bb.control_layout


def _control_layout(ctl, row, col):
    out = _layout(ctl, row, col)
    for wd in out:
        if wd["kind"] == "bseg":
            wd.update(y=wd["y"] - 4, h=48)
    return out


bb.control_layout = _control_layout
bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14
RPAD = -14


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -----------------------------------------------------------------------------------------------------
def parts(d, lyr):
    _ = lyr
    ink = (228, 232, 236, 255)
    for i, t in enumerate(("CLIP A", "CLIP B", "BLEND", "EQ")):
        bb.dip(d, 500 + 92 * i, 116, 14, 66, 40, ("4049" if i < 2 else "072", t), socket=False, print_size=13)
    for xy, t in (((640, 172), "BEHIND THE BLACK PLATE"), ((452, 74), "loose?"), ((440, 510), "too far"), ((800, 512), "rattles"), ((862, 290), "leaks")):
        bb.silk_text(d, xy, t, 17, fill=ink, bold=True, anchor="mm")
    for i in range(16):                                                          # a row of rivet heads
        d.ellipse([bb.P(468 + 28 * i - 8), bb.P(214), bb.P(468 + 28 * i + 8), bb.P(230)], outline=(150, 160, 176, 255), width=int(bb.P(2.4)))
        d.line([bb.P(468 + 28 * i - 3), bb.P(220), bb.P(468 + 28 * i + 1), bb.P(216)], fill=(230, 236, 244, 255), width=int(bb.P(2)))
    bb.dip(d, 494, 470, 8, 80, 34, ("GATE",), socket=False, print_size=13)
    bb.dip(d, 800, 470, 8, 80, 34, ("RELAY",), socket=False, print_size=13)
    bb.trimpot(d, 806, 260, 28, 65)
    bb.ceramic(d, 472, 300, 13, "1n")
    bb.glass_diode(d, 470, 380, (200, 90, 60), (30, 30, 30))
    bb.film_box(d, 788, 350, 50, 26, "22n")


SPEC = dict(
    mask="gunmetal",
    title="CLANKZ",
    rev="REV GC-220",
    mascot=("rivetbot", 560, 256, 1.0),
    seed=220,
    top=[
        dict(kind="knob", param="Loose Rivet", name="Loose Rivet", pad_dx=LPAD, to=(470, 116), path=[lpad(0), (384, lpad(0)[1]), (384, 132), (400, 116), (470, 116)]),
        dict(kind="knob", param="Starve", name="Starve", pad_dx=LPAD, to=(452, 470), path=[lpad(1), (366, lpad(1)[1]), (366, 450), (386, 470), (452, 470)]),
        dict(kind="knob", param="Ring Leak", name="Ring Leak", pad_dx=LPAD, to=(459, 300), path=[lpad(2), (366, lpad(2)[1]), (402, 300), (459, 300)]),
        dict(kind="knob", param="Rail Sag", name="Rail Sag", pad_dx=LPAD, to=(452, 380), path=[lpad(3), (366, lpad(3)[1]), (400, 380), (452, 380)]),
    ],
    bottom=[
        dict(kind="knob", param="Dead Zone", name="Dead Zone", pad_dx=RPAD, to=(806, 246), path=[rpad(0), (906, rpad(0)[1]), (906, 230), (890, 246), (806, 246)]),
        dict(kind="knob", param="Fold Back", name="Fold Back", pad_dx=RPAD, to=(813, 350), path=[rpad(1), (920, rpad(1)[1]), (920, 334), (904, 350), (813, 350)]),
        dict(kind="knob", param="Chatter", name="Chatter", pad_dx=RPAD, to=(838, 470), path=[rpad(2), (936, rpad(2)[1]), (936, 454), (920, 470), (838, 470)]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(532, 116), (560, 116)], [(624, 116), (652, 116)], [(716, 116), (744, 116)],
        [(534, 470), (760, 470)],
        [(486, 300), (540, 300), (560, 320)],
        [(792, 260), (760, 260), (730, 290)],
        [(762, 350), (720, 350)],
    ],
    vias=[(560, 320), (730, 290)],
    parts=parts,
    tape=[],
    wires=[((494, 500), (620, 540), (720, 420), (788, 366), (60, 110, 190))],
    leads=[],
    glue=[],
    kapton=[],
    sticker=(706, 50, 5),
    notes=[],
    arrows=[],
    skulls=[(650, 514, 11)],
    stars=[(560, 52), (930, 560)],
    tag=(744, 512),
    legend=(574, 566),
)

PRODUCT = "Clankz"
TABS = ["PEDAL", "MORE", "BENT"]
ACTIVE = 2
DEMO = {"Loose Rivet": (0.35, "35 %"), "Starve": (0.5, "50 %"), "Ring Leak": (0.15, "15 %"), "Rail Sag": (0.0, "0 %"),
        "Dead Zone": (0.6, "60 %"), "Fold Back": (0.45, "45 %"), "Chatter": (0.2, "20 %"), "Bend": (1, "")}
