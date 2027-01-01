"""Clankz's pages as stomp3d scenes, in flat page positions: a light silver cast box with a black satin face inset, two rows of
four big pointer knobs, four up-and-down chrome toggles between them, two blue lamps, two chrome footswitches; beside it a
second silver box with the four Q-Link columns. make_skin.py --scene exports them, tools/stomp3d/bake.py bakes tools/chassis*/.
The arrangement follows the kind of pedal it is a study of; the name, the lettering, the gears and the rivets are our own.
MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "stomp3d"))
import stomp3d  # noqa: E402
import gc_mark  # noqa: E402
import skin     # noqa: E402

SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
WIDE = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")

SILVER = (194, 197, 201)
FACE = (17, 18, 20)
WHITE, DIM, INK = (238, 240, 243), (190, 195, 202), (16, 17, 19)
GHOST = (150, 160, 176)
GLASS = (8, 10, 13)
VALUE = (224, 236, 250)
BLUE = (60, 130, 255)

PEDAL = (20, 12, 728, 604)
PLATE = (36, 26, 696, 576)                                # the black face inside the silver rim
DECK = (766, 14, 494, 600)
# the pedal: (param, x, y, label)
KD = 120
KNOBS = (("Master", 118, 104, "MASTER"), ("Blend", 308, 104, "BLEND"), ("Level", 462, 104, "LEVEL"), ("Drive", 652, 104, "DRIVE"),
         ("Bass", 118, 290, "BASS"), ("Lo Mids", 308, 290, "LO MIDS"), ("Hi Mids", 460, 290, "HI MIDS"), ("Treble", 650, 290, "TREBLE"))
LAB = 80                                                  # label under its knob
# toggles: (param, x, y, pos per choice in the parameter's order, up = 1)
TOGGLES = (("Attack", 213, 182, (-1, 0, 1)), ("Lo Mid Freq", 213, 396, (-1, 1, 0)),
           ("Grunt", 557, 182, (-1, 0, 1)), ("Hi Mid Freq", 557, 396, (-1, 1, 0)))
LAMPS = (("Distortion", 140, 418), ("Engage", 628, 418))
FEET = (("Distortion", 120, 520, "DISTORTION"), ("Engage", 648, 520, "BYPASS"))
FOOT_D = 100
# the deck
COLX = (826, 942, 1058, 1174)
ROWS = (133, 264, 395, 526)
TITLES = ("DRIVE", "EQ", "VOICE", "SWITCH")
DKNOB, DKEY = 52, 52
# MORE
MCOLS = (230, 640, 1050)
MROWS = (226, 328, 430, 532)


def styles():
    return {"chick": dict(shape="chicken", height=.30, skirt=(30, 31, 35), rough=.12, coat=1.0),
            "deck": dict(shape="barrel", skirt=(10, 11, 13), cap_color=(17, 18, 21), rough=.26, coat=.55, flutes=34, depth=.07, height=.30)}


def _scene(slabs, tilt=None):
    cam = dict(zoom=.972, sy=-.008)
    if tilt:
        cam["tilt"] = tilt
    return stomp3d.Scene(slabs=slabs, styles=styles(), camera=cam)


def _slab(id, rect, height, radius, color, **kw):
    return dict(id=id, rect=list(rect), height=height, radius=radius, color=color, finish="satin",
                finish_opts=dict(spec=.30, coat=.10, rough=.46, bump=.22, scale=90), bevel=.07, collars=(), ink_glow=.05, **kw)


def plate(pr, x0, y0, x1, y1, color=FACE, r=14):
    pr.d.rounded_rectangle([x0, y0, x1, y1], radius=r, fill=color + (255,))


def gear(d, cx, cy, r, teeth, width, col, turn=0.0):
    pts = []
    for i in range(teeth * 4):
        a = turn + 2 * math.pi * i / (teeth * 4)
        rr = r if i % 4 in (0, 1) else r * .84
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.line(pts + pts[:2], fill=col, width=width)
    for k, w in ((.56, width), (.18, width)):
        d.ellipse([cx - r * k, cy - r * k, cx + r * k, cy + r * k], outline=col, width=w)
    for i in range(5):
        a = turn + 2 * math.pi * i / 5
        d.line([(cx + r * .18 * math.cos(a), cy + r * .18 * math.sin(a)), (cx + r * .56 * math.cos(a), cy + r * .56 * math.sin(a))], fill=col, width=width)


def rivet(d, x, y, r, col):
    d.ellipse([x - r, y - r, x + r, y + r], outline=col, width=2)
    d.line([(x - r * .5, y - r * .1), (x - r * .1, y - r * .5)], fill=col, width=2)


def ghost(pr):
    """Our own drawing behind the lettering: gears, rivet seams and a robot's head, very faint."""
    col = GHOST + (255,)
    with pr.layer(opacity=.17) as d:
        gear(d, 388, 196, 118, 18, 4, col, .1)
        gear(d, 236, 476, 72, 12, 3, col, .35)
        gear(d, 548, 470, 92, 14, 3, col)
        gear(d, 690, 190, 52, 10, 3, col, .2)
        gear(d, 70, 372, 60, 11, 3, col)
        for x in range(64, 720, 41):
            rivet(d, x, 42, 6, col)
            rivet(d, x, 589, 6, col)
        for y in range(72, 560, 41):
            rivet(d, 49, y, 6, col)
            rivet(d, 719, y, 6, col)
        # the rivet robot: a square head, two lens eyes, a grille mouth
        d.rounded_rectangle([338, 150, 438, 250], radius=16, outline=col, width=4)
        for x in (364, 412):
            d.ellipse([x - 14, 176, x + 14, 204], outline=col, width=4)
            d.ellipse([x - 4, 186, x + 4, 194], fill=col)
        for x in range(362, 420, 12):
            d.line([(x, 220), (x, 238)], fill=col, width=4)
        d.line([(388, 150), (388, 128)], fill=col, width=4)
        d.ellipse([380, 114, 396, 130], outline=col, width=4)
        for x in (330, 446):
            rivet(d, x, 200, 8, col)


def _side_marks(pr, x, y, up):
    """The little three-position legend beside a toggle: ticks and a bent line, our own drawing."""
    d = pr.d
    for k, dy in enumerate((-13, 0, 13)):
        d.ellipse([x - 24, y + dy - 2, x - 20, y + dy + 2], fill=DIM + (255,))
    pts = [(x - 12, y - 12), (x + 2, y - 12), (x + 10, y - 20), (x + 26, y - 20)] if up else [(x - 12, y + 12), (x + 2, y + 12), (x + 10, y + 20), (x + 26, y + 20)]
    d.line(pts, fill=DIM + (255,), width=2)
    d.line([(x - 12, y), (x + 26, y)], fill=DIM + (255,), width=2)


def build_pedal(widgets):
    sc = _scene([_slab("pedal", PEDAL, 1.20, 30, SILVER, jacks=[[-1, 452], [-1, 540], [1, 452]]), _slab("deck", DECK, .42, 18, SILVER)], tilt=23.0)
    pr = sc.print
    x, y, w, h = PLATE
    plate(pr, x, y, x + w, y + h, FACE, 16)
    ghost(pr)

    def word(xy, s, size, fill=WHITE, track=1.2, weight="Medium"):
        pr.text(xy, s, WIDE, size, fill, track=track, variation=weight)

    for p, x, y, lab in KNOBS:
        word((x, y + LAB), lab, 19)
        sc.knob(p, x, y, KD, "chick")
    for p, x, y, pos in TOGGLES:
        sc.toggle(p, x, y, pos, s=1.12, axis="y")
    for t, x, y in (("ATTACK", 213, 229), ("GRUNT", 557, 229), ("LO MIDS", 213, 322), ("HI MIDS", 555, 322)):
        word((x, y), t, 16.6, DIM, track=.1)
    _side_marks(pr, 213, 263, True)
    _side_marks(pr, 557, 263, False)
    for x, names in ((228, ("500 Hz", "1 kHz", "250 Hz")), (542, ("1.5 kHz", "3 kHz", "750 Hz"))):
        for i, t in enumerate(names):
            word((x, 434 + 18 * i), t, 16.6, WHITE, track=.2)
    for p, x, y in LAMPS:
        sc.led(p, x, y, [BLUE], 9.5, off=(30, 44, 92))
    for p, x, y, lab in FEET:
        word((x, 456), lab, 18.5)
        sc.stomp(p, x, y, FOOT_D, cap=(204, 206, 212), cap_metal=1.0, dome=True)
    # the name, bottom middle, and the mark where the maker's line sits
    pr.text((384, 514), "CLANKZ", WIDE, 48, WHITE, track=9.0, variation="Light", wide=True)
    pr.text((384, 547), "BASS DRIVE ENGINE", WIDE, 18, WHITE, track=3.4, variation="SemiBold", wide=True)
    pr.mark(gc_mark, 384, 577, 70, DIM)
    # the deck: the same black face, four ruled columns
    plate(pr, DECK[0] + 8, DECK[1] + 8, DECK[0] + DECK[2] - 8, DECK[1] + DECK[3] - 8, FACE, 12)
    for x, t in zip(COLX, TITLES):
        pr.d.rounded_rectangle([x - 55, 24, x + 55, 601], radius=9, outline=(70, 75, 84, 255), width=1.4)
        pr.d.rounded_rectangle([x - 45, 32, x + 45, 56], radius=6, fill=(196, 201, 208, 255))
        pr.text((x, 44), t, WIDE, 18, INK, track=1.6, variation="Bold")
    for c in widgets:
        if c.get("label"):
            pr.text(c["label_at"], c["label"], SEMI, c.get("label_size", 19), WHITE, track=.3)
    skin.scene(sc, [c for c in widgets if c["kind"] not in ("chick", "lever", "led", "stomp")], SEMI, window=GLASS, rim=(120, 128, 142), key=(214, 216, 220))
    sc.j["chick_ref"] = "Blend"
    sc.j["chick_frames"] = 64
    sc.j["chick_demo"] = {p: a for (p, _, _, _), a in zip(KNOBS, (0, 30, 0, -15, 25, -45, 45, -25))}
    return sc


def build_more(widgets):
    sc = _scene([_slab("page", (24, 14, 1232, 600), .46, 24, SILVER)])
    pr = sc.print
    plate(pr, 40, 30, 1240, 598, FACE, 16)
    with pr.layer(opacity=.14) as d:
        for cx, cy, r, n in ((1180, 100, 64, 12), (96, 560, 76, 13), (640, 86, 44, 9)):
            gear(d, cx, cy, r, n, 3, GHOST + (255,))
        for x in range(72, 1220, 44):
            rivet(d, x, 582, 6, GHOST + (255,))
    for x, t in zip(MCOLS, ("CLEAN PATH AND INPUT", "CABINET AND GATE", "OUTPUT")):
        pr.d.rounded_rectangle([x - 180, 142, x + 180, 578], radius=10, outline=(70, 75, 84, 255), width=1.4)
        pr.d.rounded_rectangle([x - 160, 150, x + 160, 178], radius=6, fill=(196, 201, 208, 255))
        pr.text((x, 164), t, WIDE, 19, INK, track=1.2, variation="Bold")
    for c in widgets:
        if c.get("label"):
            pr.text(c["label_at"], c["label"], SEMI, 21, WHITE, track=.3)
    pr.text((300, 70), "CLANKZ", WIDE, 46, WHITE, track=8.0, variation="Light")
    pr.text((300, 111), "BEHIND THE PLATE", WIDE, 19, DIM, track=3.0, variation="Medium")
    pr.text((808, 72), "KEEP LOWS HOLDS EVERYTHING UNDER 110 Hz CLEAN", SEMI, 21, WHITE, track=.3)
    pr.text((808, 102), "TIGHT AND GATE ACT ON THE DRIVE PATH ONLY", SEMI, 21, DIM, track=.8)
    pr.mark(gc_mark, 1166, 88, 86, DIM)
    skin.scene(sc, widgets, SEMI, window=GLASS, rim=(120, 128, 142), key=(214, 216, 220))
    return sc
