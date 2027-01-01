#!/usr/bin/env python3
"""Clankz, measured through the built plugin.  python tests/check.py lows|sum|tone|alias|clicks|extreme|level|cpu|demo|all
MIT, (c) 2026 GreasyCratez."""
import os
import shutil
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import vst  # noqa: E402

SR = vst.SR
B = os.path.join(PROJ, "build")
FAIL = []


def plug():
    dll = os.path.join(B, "check_%d.dll" % os.getpid())
    if not os.path.exists(dll):
        shutil.copy(os.path.join(B, "native", "clankz.dll"), dll)
    return vst.Plug(dll)


def idx(p):
    return {n: i for i, n in enumerate(p.names())}


RANGE = {"Master": (-24, 12), "Bass": (-12, 12), "Lo Mids": (-12, 12), "Hi Mids": (-12, 12), "Treble": (-12, 12), "Input": (-18, 18),
         "Attack": (0, 2), "Grunt": (0, 2), "Lo Mid Freq": (0, 2), "Hi Mid Freq": (0, 2), "Cabinet": (0, 3),
         "Clean Phase": (0, 1), "Distortion": (0, 1), "Engage": (0, 1), "Keep Lows": (0, 1), "Bend": (0, 1)}


def sets(p, I, **kw):
    for n, v in kw.items():
        n = n.replace("_", " ")
        lo, hi = RANGE.get(n, (0, 100))
        p.set(I[n], (v - lo) / (hi - lo))


def settle(p, sec=.5):
    p.run(np.zeros((2, int(SR * sec))))


def mono(x):
    return np.vstack([x, x]).astype(np.float32)


def pluck(f, dur, kind="finger", amp=.5):
    n = int(SR * dur)
    t = np.arange(n) / SR
    bright = dict(finger=1.6, pick=1.0, slap=.75)[kind]
    y = sum(np.sin(2 * np.pi * f * k * t * (1 + .00004 * k * k)) * np.exp(-t * (.8 + .35 * k * bright)) / k ** bright for k in range(1, 40) if f * k < 9000)
    y *= np.minimum(1, t / .002)
    if kind != "finger":
        rng = np.random.default_rng(int(f))
        y += rng.standard_normal(n) * np.exp(-t / .004) * (.5 if kind == "slap" else .3)
    return (y / np.abs(y).max() * amp).astype(np.float32)


def bassline():
    out = []
    for kind in ("finger", "pick", "slap"):
        for f in (41.2, 30.87, 55.0, 41.2, 73.4, 49.0):
            out.append(pluck(f, .45, kind))
    return np.concatenate(out)


def eight():
    t = np.arange(int(SR * .9)) / SR
    f = 46 + 90 * np.exp(-t / .03)
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / .5) * .7 * np.minimum(1, t / .001)
    return np.concatenate([y] * 4).astype(np.float32)


def band(x, lo=40, hi=100):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    return np.sqrt(np.sum(np.abs(X[(f >= lo) & (f < hi)]) ** 2) / len(x))


def db(a):
    return 20 * np.log10(a + 1e-12)


def lows():
    p = plug()
    src = {"bass": bassline(), "808": eight()}
    rows = []
    for k in range(p.x.n and 64):
        name = p.progname(k)
        if not name:
            break
        p.prog(k)
        settle(p, .4)
        vals = []
        for s in src.values():
            y = p.run(mono(np.concatenate([s, np.zeros(1024)])))[0][26:26 + len(s)]
            vals.append(db(band(y)) - db(band(s[:len(y)])))
        rows.append((min(vals), vals[0], vals[1], name, k))
        if k > 40:
            break
    for r in rows:
        print("  %2d %-26s 40-100 Hz  bass %+5.1f dB  808 %+5.1f dB" % (r[4], r[3], r[1], r[2]))
    w = min(rows)
    print("lows: program 0 %+.1f / %+.1f dB; worst %s %+.1f dB; %d programs" % (rows[0][1], rows[0][2], w[3], w[0], len(rows)))
    if w[0] < -3:
        FAIL.append("lows")


def response(p, freqs, amp=.02):
    out = []
    for f in freqs:
        t = np.arange(int(SR * .35)) / SR
        x = np.sin(2 * np.pi * f * t) * amp
        y = p.run(mono(x))[0]
        m = slice(int(SR * .15), len(y))
        out.append(db(np.sqrt(np.mean(y[m] ** 2)) / (amp / np.sqrt(2))))
    return np.array(out)


FREQS = [31, 41, 60, 80, 100, 110, 130, 180, 300, 700, 1500, 3000, 6000, 12000]


def sumcheck():
    p = plug()
    I = idx(p)
    # both paths neutral: distortion off (the clean path through the split), EQ flat
    for label, kw in (("dist off", dict(Distortion=0)), ("blend clean, split on", dict(Blend=0, Attack=1)), ("blend clean, split off", dict(Blend=0, Keep_Lows=0))):
        p.prog(0)
        sets(p, I, **kw)
        settle(p)
        r = response(p, FREQS)
        print("sum, %-22s worst %.2f dB" % (label, np.abs(r).max()))
        if np.abs(r).max() > .5:
            FAIL.append("sum " + label)
    p.prog(0)
    sets(p, I, Engage=0)
    settle(p)
    x = mono(bassline())
    y = p.run(x)
    n = y.shape[1]
    d = np.abs(y[:, 26:] - x[:, :n - 26]).max()
    print("bypass: input delayed 26 samples, difference %.2g" % d)
    if d > 1e-6:
        FAIL.append("bypass")


def tone():
    p = plug()
    I = idx(p)
    for nm in ("Grunt", "Attack"):
        for k, w in enumerate(("Cut", "Flat", "Boost")):
            p.prog(0)
            sets(p, I, Blend=100, Keep_Lows=0, Drive=0, Level=50, **{nm: k, ("Attack" if nm == "Grunt" else "Grunt"): 1})
            settle(p)
            r = response(p, [41, 100, 250, 1000, 3000, 6000], .003)
            print("%-6s %-5s drive path at 41/100/250/1k/3k/6k: %s" % (nm, w, " ".join("%+.0f" % v for v in r)))
    for nm, fr in (("Bass", 40), ("Treble", 12000)):
        p.prog(0)
        sets(p, I, Distortion=0, **{nm: 12})
        settle(p)
        print("%s +12: %.1f dB at %d Hz" % (nm, response(p, [fr])[0], fr))
    for nm, sel, fr in (("Lo Mids", "Lo Mid Freq", (250, 500, 1000)), ("Hi Mids", "Hi Mid Freq", (750, 1500, 3000))):
        for k in range(3):
            p.prog(0)
            sets(p, I, Distortion=0, **{nm.replace(" ", "_"): 12, sel.replace(" ", "_"): k})
            settle(p)
            print("%s +12 at %d Hz: %.1f dB" % (nm, fr[k], response(p, [fr[k]])[0]))
    print("drive loudness (bass line, program 0, Level 50): ", end="")
    s = bassline()
    for d in (0, 25, 50, 75, 100):
        p.prog(0)
        sets(p, I, Drive=d, Blend=100)
        settle(p)
        y = p.run(mono(s))[0]
        print("Drive %d %+.1f dB" % (d, db(np.std(y)) - db(np.std(s))), end="; ")
    print()
    # pick attack at full Drive: the first 8 ms against the next 150 ms
    s = pluck(55, .5, "pick")
    for d in (0, 100):
        p.prog(0)
        sets(p, I, Drive=d, Blend=85, Attack=2, Grunt=0)
        settle(p)
        y = p.run(mono(np.concatenate([np.zeros(2048), s])))[0][2048 + 26:]
        hp = np.diff(y)
        a, b = np.abs(hp[:int(.008 * SR)]).max(), np.abs(hp[int(.05 * SR):int(.2 * SR)]).max()
        print("pick edge over body at Drive %d: %+.1f dB" % (d, db(a) - db(b)))
    # THD at 41 Hz (program 0)
    p.prog(0)
    settle(p)
    f = 41.2
    t = np.arange(SR * 2) / SR
    y = p.run(mono(.25 * np.sin(2 * np.pi * f * t)))[0][SR // 2:]
    print("program 0 at 41 Hz: fundamental %+.1f dB" % db(2 * np.abs(np.dot(y, np.exp(-2j * np.pi * f * np.arange(len(y)) / SR))) / len(y) / .25))


def alias():
    p = plug()
    I = idx(p)
    for f in (1000, 5000, 1111, 4999):
        p.prog(0)
        sets(p, I, Drive=100, Blend=100, Keep_Lows=0, Attack=2, Grunt=2, Level=50)
        settle(p)
        n = SR
        t = np.arange(n + SR // 2) / SR
        y = p.run(mono(.5 * np.sin(2 * np.pi * f * t)))[0][SR // 2 - 200:][:n]
        w = np.blackman(len(y)) * np.blackman(len(y))
        X = np.abs(np.fft.rfft(y * w))
        fr = np.fft.rfftfreq(len(y), 1 / SR)
        bin_ = SR / len(y)
        harm = np.zeros(len(X), bool)
        for k in range(0, int(SR / 2 / f) + 1):
            harm |= np.abs(fr - k * f) < 8 * bin_
        ref = X[np.abs(fr - f) < 8 * bin_].max()
        other = np.where(~harm & (fr > 20) & (fr < 20000), X, 0)
        j = other.argmax()
        print("alias %d Hz sine, full Drive: worst non-harmonic %.1f dB under the fundamental (at %.0f Hz)" % (f, db(other[j] / ref), fr[j]))
        if db(other[j] / ref) > -60:
            FAIL.append("alias %d" % f)


def clicks():
    p = plug()
    I = idx(p)
    t = np.arange(SR) / SR                                    # 1 s = 82 whole cycles and whole blocks: no step in the loop
    x = mono(.3 * np.sin(2 * np.pi * 82 * t))
    worst = []
    moves = [(n, a, b) for n, (a, b) in dict(Distortion=(0, 1), Engage=(0, 1), Keep_Lows=(0, 1), Clean_Phase=(0, 1), Cabinet=(0, 1), Attack=(0, 2), Grunt=(0, 2),
                                             Lo_Mid_Freq=(0, 2), Hi_Mid_Freq=(0, 2), Drive=(0, 100), Level=(10, 90), Blend=(0, 100), Bass=(-12, 12),
                                             Lo_Mids=(-12, 12), Hi_Mids=(-12, 12), Treble=(-12, 12), Master=(-12, 6), Input=(-9, 9), Gate=(0, 60),
                                             Tight=(0, 80), Clean_LP=(0, 80), Bend=(0, 1)).items()]
    moves += [("Cabinet", 1, 2), ("Cabinet", 2, 3), ("Cabinet", 3, 0)]
    for n, a, b in moves:
        for u, v in ((a, b), (b, a)):
            p.prog(0)
            kw = {n: u}
            if n == "Bend":
                sets(p, I, Loose_Rivet=40, Dead_Zone=30, Fold_Back=30)
            sets(p, I, **kw)
            settle(p, .8)
            y0 = p.run(x)[0]
            sets(p, I, **{n: v})
            y1 = p.run(x)[0]
            y2 = p.run(x)[0]
            steady = max(np.abs(np.diff(y0, 2)).max(), np.abs(np.diff(y2, 2)).max())
            move = np.abs(np.diff(np.concatenate([y0[-2:], y1]), 2)).max()
            worst.append((move / max(steady, .004), n, u, v, move))
    worst.sort(reverse=True)
    print("clicks: %d moves; worst second difference against the settled sound either side: %s" % (len(worst), "; ".join("%s %s>%s x%.2f (%.3f)" % (n, u, v, r, m) for r, n, u, v, m in worst[:4])))
    if worst[0][0] > 1.8 and worst[0][4] > .02:
        FAIL.append("clicks")
    # program picks with sound running
    w = 0
    p.prog(0)
    settle(p)
    prev = p.run(x)[0]
    for k in range(1, 35):
        p.d(2, v=k)
        y = p.run(x)[0]
        y2 = p.run(x)[0]
        steady = max(np.abs(np.diff(prev, 2)).max(), np.abs(np.diff(y2, 2)).max(), .004)
        r = np.abs(np.diff(np.concatenate([prev[-2:], y]), 2)).max() / steady
        if r > w:
            w, wk = r, p.progname(k)
        prev = y2
    print("clicks: program picks while playing, worst x%.2f (%s)" % (w, wk))


def extreme():
    p = plug()
    I = idx(p)
    rng = np.random.default_rng(1)
    noise = mono(rng.uniform(-1, 1, SR * 4))
    pk = 0
    for trial in range(15):
        for name, i in I.items():
            p.set(i, float(rng.integers(0, 2)) if trial else 1.0)
        y = p.run(noise)
        if not np.isfinite(y).all():
            FAIL.append("nan")
        pk = max(pk, np.abs(y).max())
        if trial % 5 == 0:
            tail = p.run(np.zeros((2, SR)))[:, -4800:]
            print("  silence after extreme %d: %.1f dB" % (trial, db(np.abs(tail).max())))
    bad = np.zeros((2, 512), np.float32)
    bad[:, 5] = np.nan
    bad[:, 9] = np.inf
    p.prog(0)
    y = p.run(np.concatenate([bad, mono(bassline())], 1))
    print("extreme: 60 s of noise at random extremes, peak %.2f, finite %s; after a NaN input finite %s" % (pk, "yes" if "nan" not in FAIL else "NO", np.isfinite(y).all()))
    if not np.isfinite(y).all():
        FAIL.append("nan in")


def level():
    p = plug()
    s = mono(bassline())
    out = []
    for k in range(64):
        name = p.progname(k)
        if not name:
            break
        p.prog(k)
        settle(p, .4)
        y = p.run(s)
        out.append((db(np.std(y)) - db(np.std(s)), db(np.abs(y).max()), name))
        if k > 40:
            break
    for r in out:
        print("  %-26s rms %+5.1f dB  peak %+5.1f dBFS" % (r[2], r[0], r[1]))
    print("level: %+.1f .. %+.1f dB against the bass line" % (min(out)[0], max(out)[0]))


def cpu():
    """Only the plugin's own process calls are timed: the block pointers are made beforehand."""
    p = plug()
    s = np.ascontiguousarray(mono(bassline()[:SR]))           # about 1 s a run: short enough to slip between other work
    n = s.shape[1] // 128 * 128
    out = np.zeros((2, n), np.float32)
    F = vst.C.POINTER(vst.C.c_float)
    blocks = [((F * 2)(*[s[c, k:].ctypes.data_as(F) for c in (0, 1)]), (F * 2)(*[out[c, k:].ctypes.data_as(F) for c in (0, 1)])) for k in range(0, n, 128)]
    rep, e = p.x.rep, p.e
    def timed(reps):
        best = 1e9
        for _ in range(reps):
            t = time.perf_counter()
            for i, o in blocks:
                rep(e, i, o, 128)
            best = min(best, time.perf_counter() - t)
        return 100 * best / (n / SR)

    I = idx(p)
    every = []
    for k in range(34):
        p.prog(k)
        every.append((timed(15), k, p.progname(k)))
    w = max(every)
    p.prog(w[1])
    print("cpu Init: %.2f %% of one PC core at 48 kHz stereo (best of 100)" % (p.prog(0) or timed(100)))
    p.prog(w[1])
    print("cpu worst program (%s): %.2f %% (best of 100)" % (w[2], timed(100)))
    p.prog(0)
    sets(p, I, Cabinet=1, Bass=3, Lo_Mids=-3, Hi_Mids=3, Treble=2, Tight=30, Gate=30, Clean_LP=40, Bend=1, Loose_Rivet=40, Starve=30,
         Ring_Leak=30, Rail_Sag=30, Dead_Zone=30, Fold_Back=30, Chatter=30)
    print("cpu everything switched on: %.2f %% (best of 100)" % timed(100))


def demo():
    import wave
    p = plug()
    os.makedirs(os.path.join(B, "demos"), exist_ok=True)
    drums = []
    rng = np.random.default_rng(3)
    for i in range(16):
        n = int(SR * .125)
        t = np.arange(n) / SR
        x = np.zeros(n)
        if i % 4 == 0:
            x += np.sin(2 * np.pi * np.cumsum(50 + 120 * np.exp(-t / .02)) / SR) * np.exp(-t / .08) * .7
        if i % 8 == 4:
            x += rng.standard_normal(n) * np.exp(-t / .03) * .18
        x += np.diff(rng.standard_normal(n + 1)) * np.exp(-t / .01) * .05
        drums.append(x)
    chord = sum(pluck(f, 2.0, "pick", .2) for f in (55, 82.4, 110))
    src = np.concatenate([bassline(), eight(), np.concatenate(drums * 2).astype(np.float32), chord])
    for k in (0, 1, 6, 11, 16, 22):
        p.prog(k)
        settle(p, .3)
        y = p.run(mono(src))
        nm = "%02d_%s.wav" % (k, p.progname(k).replace(" ", "_").replace(":", ""))
        with wave.open(os.path.join(B, "demos", nm), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((np.clip(y.T, -1, 1) * 32767).astype("<i2").tobytes())
    print("demos: build/demos/")


ALL = dict(lows=lows, sum=sumcheck, tone=tone, alias=alias, clicks=clicks, extreme=extreme, level=level, cpu=cpu, demo=demo)
for a in (sys.argv[1:] or ["all"]):
    for k, f in ALL.items():
        if a in (k, "all"):
            f()
for f in os.listdir(B):
    if f == "check_%d.dll" % os.getpid():
        try:
            os.remove(os.path.join(B, f))
        except OSError:
            pass
print("FAILED: " + ", ".join(FAIL) if FAIL else "checks passed")
sys.exit(1 if FAIL else 0)
