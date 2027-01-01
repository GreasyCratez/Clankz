// cl_engine.h - Clankz: a bass drive with a clean path beside a CMOS-style clipper, then a four-band EQ. Ours.
//
// in -> [Input trim] -+-> clean (delayed to match) -> [clean low-pass / phase] ------------------------+
//                     |                                                                               |-> Blend / Keep Lows
//                     +-> [gate] -> [Tight HP] -> [Grunt low shelf] -> [Attack high shelf]             |
//                          -> 4x { clipper 1 (lopsided, two knees) -> LP 2 x 11k -> HP 45 -> clipper 2 -> LP 10k } -> LP 8.2k -> Level
// -> EQ (Bass 100 / Lo Mids / Hi Mids / Treble 5k) -> [cabinet] -> Master -> out          Engage off = the input, delayed
//
// All buffers are members (no allocation after construction). MIT, (c) 2026 GreasyCratez.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>

namespace cl {

static const double kPi = 3.14159265358979323846;
static const int kLatency = 26;                 // samples of the oversampler; the clean and bypass paths are delayed by it

// Left and right run through every linear filter together, as two lanes of one vector: half the work of two channels.
typedef float F2 __attribute__((vector_size(8)));
typedef double D2 __attribute__((vector_size(16)));
inline F2 both(float x) { F2 v = {x, x}; return v; }

struct Settings {
    float master = 1, trim = 1, drive = .5f, level = .5f, blend = .5f;       // master/trim linear gains; the rest 0..1
    float bass = 0, loMid = 0, hiMid = 0, treble = 0;                       // dB
    int attack = 1, grunt = 1, loFreq = 1, hiFreq = 1, cab = 0;             // 0 cut 1 flat 2 boost; freq index
    bool dist = true, engage = true, keepLows = true, flip = false;
    float gate = 0, tight = 0, cleanLp = 0;                                 // 0..1
    float bLoose = 0, bStarve = 0, bRing = 0, bSag = 0, bCross = 0, bFold = 0, bChatter = 0;
    bool bent = false;
};

// Simper's state variable filter: stays smooth while its settings move.
struct Svf {
    double g = .1, k = 1.4, a1 = 1, a2 = 0, a3 = 0, m0 = 1, m1 = 0, m2 = 0;
    D2 z1 = {0, 0}, z2 = {0, 0};
    void set(double g_, double k_, double m0_, double m1_, double m2_)
    {
        g = g_; k = k_; m0 = m0_; m1 = m1_; m2 = m2_;
        a1 = 1 / (1 + g * (g + k)); a2 = g * a1; a3 = g * a2;
    }
    static double warp(double f, double fs) { return std::tan(kPi * std::min(f, fs * .45) / fs); }
    void lowpass(double f, double q, double fs) { set(warp(f, fs), 1 / q, 0, 0, 1); }
    void highpass(double f, double q, double fs) { const double kk = 1 / q; set(warp(f, fs), kk, 1, -kk, -1); }
    void bell(double f, double q, double db, double fs)
    {
        const double A = std::pow(10.0, db / 40), kk = 1 / (q * A);
        set(warp(f, fs), kk, 1, kk * (A * A - 1), 0);
    }
    void lowShelf(double f, double q, double db, double fs)
    {
        const double A = std::pow(10.0, db / 40), kk = 1 / q;
        set(warp(f, fs) / std::sqrt(A), kk, 1, kk * (A - 1), A * A - 1);
    }
    void highShelf(double f, double q, double db, double fs)
    {
        const double A = std::pow(10.0, db / 40), kk = 1 / q;
        set(warp(f, fs) * std::sqrt(A), kk, A * A, kk * (1 - A) * A, 1 - A * A);
    }
    F2 run(F2 in)
    {
        const D2 v0 = __builtin_convertvector(in, D2), v3 = v0 - z2, v1 = a1 * z1 + a2 * v3, v2 = z2 + a2 * z1 + a3 * v3;
        z1 = 2.0 * v1 - z1; z2 = 2.0 * v2 - z2;
        return __builtin_convertvector(m0 * v0 + m1 * v1 + m2 * v2, F2);
    }
    void rest() { z1 = D2{0, 0}; z2 = D2{0, 0}; }
    void flush()
    {
        for (int k = 0; k < 2; ++k) { if (std::fabs(z1[k]) < 1e-20) z1[k] = 0; if (std::fabs(z2[k]) < 1e-20) z2[k] = 0; }
    }
};

struct One {                                    // one-pole low-pass; high = in - low
    float a = .1f;
    F2 z = {0, 0};
    void set(double f, double fs) { a = float(1 - std::exp(-2 * kPi * f / fs)); }
    F2 low(F2 x) { z += a * (x - z) + 1e-20f; z -= 1e-20f; return z; }
    F2 high(F2 x) { return x - low(x); }
};

// Linear-phase halfband, windowed sinc: N = 4M-1 taps, only the odd offsets (and the centre) are non-zero.
template <int M> struct Halfband {
    float c[M];
    Halfband()
    {
        const int half = 2 * M - 1;
        const double beta = 8.0;
        auto i0 = [](double x) { double s = 1, t = 1; for (int k = 1; k < 30; ++k) { t *= (x / 2 / k) * (x / 2 / k); s += t; } return s; };
        double sum = 0;
        for (int k = 0; k < M; ++k) {
            const int n = 2 * k + 1;
            const double r = double(n) / (half + 1);
            c[k] = float(std::sin(kPi * n / 2) / (kPi * n) * i0(beta * std::sqrt(1 - r * r)) / i0(beta));
            sum += c[k];
        }
        for (int k = 0; k < M; ++k) c[k] = float(c[k] * .25 / sum);      // unity at DC, a null at the old Nyquist
    }
    // one sample in, two out
    F2 ring[4 * M] = {};
    int w = 0;
    void up2(F2 x, F2* out)
    {
        ring[w] = ring[w + 2 * M] = x;
        const F2* h = ring + w;                                      // h[i] = x[n-i]
        F2 s = {0, 0};
        for (int k = 0; k < M; ++k) s += c[k] * (h[M - 1 - k] + h[M + k]);
        out[0] = 2 * s;
        out[1] = h[M - 1];
        w = w ? w - 1 : 2 * M - 1;
    }
    F2 dr[8 * M] = {};
    int dw = 0;
    F2 down2(F2 a, F2 b)
    {
        const int L = 4 * M;
        dr[dw] = dr[dw + L] = a; dw = dw ? dw - 1 : L - 1;
        dr[dw] = dr[dw + L] = b;
        const F2* h = dr + dw;                                       // h[i] = y[n-i], newest first
        const int mid = 2 * M - 1;
        F2 s = .5f * h[mid];
        for (int k = 0; k < M; ++k) s += c[k] * (h[mid - 2 * k - 1] + h[mid + 2 * k + 1]);
        dw = dw ? dw - 1 : L - 1;
        return s;
    }
    void clear() { std::memset(ring, 0, sizeof ring); std::memset(dr, 0, sizeof dr); w = dw = 0; }
};

struct Delay {
    F2 b[64] = {};
    int w = 0;
    F2 run(F2 x, int d) { b[w] = x; const F2 y = b[(w - d) & 63]; w = (w + 1) & 63; return y; }
};

// A rounded knee into flat rails, the shape of an unbuffered CMOS inverter used as an amplifier (our reading), lopsided.
inline double knee(double v) { return v >= 1.5 ? 1.0 : v <= -1.5 ? -1.0 : v - (4.0 / 27.0) * v * v * v; }
inline double kneeArea(double v)               // its integral
{
    const double a = std::fabs(v);
    if (a >= 1.5) return a - .5625;
    const double v2 = v * v;
    return v2 * (.5 - v2 * (1.0 / 27.0));
}
inline double shaped(double u) { return u >= 0 ? knee(u) : .78 * knee(u * (1 / .78)); }
inline double area(double u) { return u >= 0 ? kneeArea(u) : .78 * .78 * kneeArea(u * (1 / .78)); }

// The knee, taken as the average over the step between two samples (antiderivative anti-aliasing).
struct Clip {
    double u1 = 0, f1 = 0;
    float run(float v, double bias, double rest)                 // rest = shaped(bias)
    {
        const double u = double(v) + bias, f = area(u);
        double y;
        if (u >= 1.5 && u1 >= 1.5) y = 1.0;                      // both ends on a rail: no sum to do
        else if (u <= -1.17 && u1 <= -1.17) y = -.78;
        else { const double d = u - u1; y = std::fabs(d) > 1e-4 ? (f - f1) / d : shaped(.5 * (u + u1)); }
        u1 = u; f1 = f;
        return float(y - rest);
    }
};

struct Stereo {
    // drive path, base rate
    One dc, dcBent;
    Svf tight1, tight2, grunt, attack;
    Halfband<12> hbA;
    Halfband<4> hbB;
    Delay clean, dry;
    Clip clip1[2], clip2[2];              // the clippers work side by side
    // at 4x
    One lpMid, lpMid2, hpMid, lpTop;         // lpTop: a light roll-off ahead of the decimator
    // back at the base rate
    Svf lpOut;
    // clean path
    One clp1, clp2;
    Svf xap, xhp1, xhp2;             // the split: low + high of the clean is one all-pass
    // after the blend
    Svf eq[4];
    Svf cab[2][4];
};

class Engine {
public:
    void prepare(double rate)
    {
        fs = rate > 8000 ? rate : 44100;
        const double os = fs * 4;
        {
            c = Stereo();
            c.dc.set(18, fs); c.dcBent.set(8, fs);
            c.lpMid.set(11000, os); c.lpMid2.set(11000, os); c.lpTop.set(10000, os);
            c.hpMid.set(45, os);
            c.lpOut.lowpass(std::min(8200.0, fs * .4), .75, fs);
            c.xap.set(Svf::warp(kSplit, fs), std::sqrt(2.0), 1, -2 * std::sqrt(2.0), 0);
            c.xhp1.highpass(kSplit, .7071, fs); c.xhp2 = c.xhp1;
            for (int k = 0; k < 2; ++k) for (auto& f : c.cab[k]) f.lowpass(1000, .7, fs);
        }
        envA = float(1 - std::exp(-1 / (.0006 * fs)));
        envR = float(1 - std::exp(-1 / (.09 * fs)));
        gOpen = float(1 - std::exp(-1 / (.001 * fs)));
        gShut = float(1 - std::exp(-1 / (.05 * fs)));
        sm = float(1 - std::exp(-8 / (.007 * fs)));
        first = true; dirty = true;
        hitA = float(1 - std::exp(-1 / (.0003 * fs))); hitR = float(1 - std::exp(-1 / (.04 * fs))); hitS = float(1 - std::exp(-1 / (.025 * fs)));
        hitF = hitM = 0; hitG = 1;
        env = 0; gateG = 1; gateOpen = true; phase = 0; sag = 0; looseG = 1; chat = 0; chatG = 1; looseLeft = 0;
    }

    static constexpr double kSplit = 110.0;      // under this the clean low end stays whole (Keep Lows)

    void process(const Settings& s, const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        for (int at = 0; at < n; at += 8) block(s, inL + at, inR + at, outL + at, outR + at, std::min(8, n - at));
    }

    float gateState() const { return gateG; }

private:
    struct V { float master, trim, g1, lvl, blend, bass, lo, hi, tre, loF, hiF, grunt, attack, tight, keep, flip, clp, dist, engage, bent, loose, starve, ring, sag, cross, fold, chat; };
    V v{}, t{};
    double fs = 44100;
    Stereo c;
    float envA = 0, envR = 0, gOpen = 0, gShut = 0, sm = .1f;
    bool first = true, gateOpen = true, dirty = true;
    V mid{}, set_{};
    float tightF = 20, clpF = 8000;
    float hitA = 0, hitR = 0, hitS = 0, hitF = 0, hitM = 0, hitG = 1;
    float env = 0, gateG = 1, sag = 0, looseG = 1, chat = 0, chatG = 1;
    double phase = 0;
    int cabNow = 0, cabSlot = 0, looseLeft = 0;
    float cabMix = 1;
    uint32_t rng = 0x4c414e4bu;

    float rnd() { rng = rng * 1664525u + 1013904223u; return float(rng >> 8) * (1.f / 16777216.f); }

    void setCab(int slot, int type)
    {
        Svf* f = c.cab[slot];
        switch (type) {                                    // our own curves; no borrowed impulse responses
        case 1:  f[0].highpass(38, .85, fs); f[1].bell(105, .9, 2.0, fs); f[2].bell(650, .8, -2.5, fs); f[3].lowpass(4200, .75, fs); break;   // 8x10
        case 2:  f[0].highpass(40, .9, fs); f[1].bell(1600, 1.1, 3.5, fs); f[2].bell(380, .9, -3.0, fs); f[3].lowpass(5800, .8, fs); break;   // 4x10
        case 3:  f[0].highpass(34, 1.0, fs); f[1].bell(85, .9, 2.5, fs); f[2].bell(900, .7, -1.5, fs); f[3].lowpass(2900, .7, fs); break;     // 1x15
        default: break;
        }
    }

    static float ramp(float from, float to, int i, int n) { return from + (to - from) * float(i + 1) / float(n); }

    void block(const Settings& s, const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        t.master = s.master; t.trim = s.trim;
        t.g1 = s.drive; t.lvl = 4.f * s.level * s.level; t.blend = s.blend;
        t.bass = s.bass; t.lo = s.loMid; t.hi = s.hiMid; t.tre = s.treble;
        static const float kLo[3] = {250, 500, 1000}, kHi[3] = {750, 1500, 3000};
        t.loF = std::log(kLo[std::max(0, std::min(2, s.loFreq))]); t.hiF = std::log(kHi[std::max(0, std::min(2, s.hiFreq))]);
        static const float kGrunt[3] = {-17, -8, 0}, kAttack[3] = {-9, 0, 9};
        t.grunt = kGrunt[std::max(0, std::min(2, s.grunt))]; t.attack = kAttack[std::max(0, std::min(2, s.attack))];
        t.tight = s.tight; t.keep = s.keepLows ? 1.f : 0.f; t.flip = s.flip ? -1.f : 1.f; t.clp = s.cleanLp;
        t.dist = s.dist ? 1.f : 0.f; t.engage = s.engage ? 1.f : 0.f; t.bent = s.bent ? 1.f : 0.f;
        t.loose = s.bLoose; t.starve = s.bStarve; t.ring = s.bRing; t.sag = s.bSag; t.cross = s.bCross; t.fold = s.bFold; t.chat = s.bChatter;
        const bool jump = first;
        if (jump) { v = t; mid = t; first = false; cabNow = s.cab; setCab(cabSlot, cabNow); cabMix = 1; }
        V o = v;
        // the slow glide, one step per 32 samples (scaled for shorter blocks)
        // two one-poles in a row: a glide with no corner at its start, so nothing ticks
        const float a = sm * float(n) / 8.f;
        auto step = [a](float& x, float to) { x += a * (to - x); if (std::fabs(to - x) < 1e-4f) x = to; };
        auto glide = [&](float V::* f) { step(mid.*f, t.*f); step(v.*f, mid.*f); };
        for (float V::* f : {&V::master, &V::trim, &V::g1, &V::lvl, &V::blend, &V::bass, &V::lo, &V::hi, &V::tre, &V::loF, &V::hiF, &V::grunt, &V::attack, &V::tight, &V::keep, &V::flip, &V::clp, &V::dist, &V::engage, &V::bent,
                          &V::loose, &V::starve, &V::ring, &V::sag, &V::cross, &V::fold, &V::chat}) glide(f);

        const float tightMix = std::min(1.f, v.tight * 8.f);
        const float clpMix = std::min(1.f, v.clp * 8.f);
        // filters are worked out only when their settings moved
        const bool moved = dirty || v.tight != set_.tight || v.grunt != set_.grunt || v.attack != set_.attack || v.clp != set_.clp || v.bass != set_.bass ||
                           v.lo != set_.lo || v.hi != set_.hi || v.tre != set_.tre || v.loF != set_.loF || v.hiF != set_.hiF;
        if (moved) {
            dirty = false; set_ = v;
            tightF = 20.f * std::pow(18.f, v.tight);                              // 20 .. 360 Hz
            clpF = 8000.f * std::pow(.02f, v.clp);                                // 8 kHz .. 160 Hz
            const float loF = std::exp(v.loF), hiF = std::exp(v.hiF);
            {
                c.tight1.highpass(tightF, .54, fs); c.tight2.highpass(tightF, 1.3, fs);
                c.grunt.lowShelf(260, .6, v.grunt, fs);
                c.attack.highShelf(1900, .6, v.attack, fs);
                c.clp1.set(clpF, fs); c.clp2.set(clpF, fs);
                c.eq[0].lowShelf(100, .71, v.bass, fs);
                c.eq[1].bell(loF, .9, v.lo, fs);
                c.eq[2].bell(hiF, 1.0, v.hi, fs);
                c.eq[3].highShelf(std::min(5000.0, fs * .4), .71, v.tre, fs);
            }
        }
        if (cabMix >= 1.f && s.cab != cabNow) {                     // bring the new cabinet in beside the old one
            cabSlot ^= 1; cabNow = s.cab;
            for (auto& f : c.cab[cabSlot]) f.rest();
            setCab(cabSlot, cabNow);
            cabMix = 0;
        }
        const int cabOld = cabType[cabSlot ^ 1];
        cabType[cabSlot] = cabNow;

        // Drive knob: 0..40 dB ahead of the first clipper
        const float g1a = std::pow(10.f, o.g1 * 2.0f), g1b = std::pow(10.f, v.g1 * 2.0f);
        const float ma = makeup(o.g1), mb = makeup(v.g1);
        const float gateThr = s.gate > .001f ? std::pow(10.f, (-72.f + s.gate * 44.f) / 20.f) : 0.f;

        const float bentA = o.bent, bentB = v.bent;
        const bool bentOn = bentA > 0 || bentB > 0;

        // stages with nothing to do are skipped and wake from rest
        const bool driveOn = o.dist > 0 || v.dist > 0;
        const bool tightOn = tightMix > 0;
        const float eqNow[4] = {v.bass, v.lo, v.hi, v.tre};
        bool eqOn[4];
        for (int b = 0; b < 4; ++b) eqOn[b] = std::fabs(eqNow[b]) > 1e-3f;
        {
            if (!tightOn) { c.tight1.rest(); c.tight2.rest(); }
            for (int b = 0; b < 4; ++b) if (!eqOn[b]) c.eq[b].rest();
            if (!driveOn) { c.hbA.clear(); c.hbB.clear(); c.clip1[0] = c.clip1[1] = c.clip2[0] = c.clip2[1] = Clip(); c.lpOut.rest(); c.lpMid.z = c.lpMid2.z = c.hpMid.z = c.lpTop.z = F2{0, 0}; }
        }

        for (int i = 0; i < n; ++i) {
            float ql = inL[i], qr = inR[i];
            if (!(std::fabs(ql) < 100.f)) ql = 0;
            if (!(std::fabs(qr) < 100.f)) qr = 0;
            const F2 raw = {ql, qr};
            const F2 x = raw * ramp(o.trim, v.trim, i, n);
            // gate: follows the louder side, 6 dB of hysteresis
            const float peak = std::max(std::fabs(x[0]), std::fabs(x[1]));
            env += (peak > env ? envA : envR) * (peak - env);
            if (env < 1e-12f) env = 0;
            if (gateThr <= 0) gateOpen = true;
            else if (env > gateThr) gateOpen = true;
            else if (env < gateThr * .5f) gateOpen = false;
            const float want = gateOpen ? 1.f : 0.f;
            gateG += (want > gateG ? gOpen : gShut) * (want - gateG);
            if (gateG < 1e-6f) gateG = 0;

            // pick keeper (ours): the front of a note is lifted a little on the driven side, more as Drive goes up,
            // so it stays readable when the clippers flatten everything
            hitF += (peak > hitF ? hitA : hitR) * (peak - hitF) + 1e-18f;
            hitM += hitS * (hitF - hitM);
            const float front = std::max(0.f, std::min(1.f, hitF / (hitM + 1e-4f) - 1.35f));
            hitG += .04f * (1.f + .75f * v.g1 * front - hitG);
            // bent wiring
            float bm = 0, ringW = 1, bias = .16f, sagG = 1;
            if (bentOn) {
                bm = ramp(bentA, bentB, i, n);
                if (v.loose > 0) {                               // a loose rivet: the drive cuts in and out
                    if (--looseLeft <= 0) { looseLeft = int(fs * (.004 + .09 * rnd())); looseOn = rnd() > v.loose * .6f; }
                }
                looseG += .006f * ((looseOn || v.loose <= 0 ? 1.f : .06f) - looseG);
                if (v.ring > 0) {
                    phase += (30.0 + 900.0 * v.ring * v.ring) / fs;
                    if (phase >= 1) phase -= 1;
                    const float tri = float(4 * std::fabs(phase - .5) - 1);
                    ringW = 1 + bm * std::min(1.f, v.ring * 1.5f) * (tri * (1.5f - .5f * tri * tri) - 1);
                }
                sag += .0015f * (std::min(1.f, env * 4) - sag);
                sagG = 1 - bm * v.sag * .85f * sag;
                bias += bm * v.starve * 1.05f;
                if (v.chat > 0) {
                    chat += float((8.0 + 60.0 * v.chat) / fs);
                    if (chat >= 1) chat -= 1;
                    chatG += .006f * ((chat < 1 - .6f * v.chat ? 1.f : 0.f) - chatG);
                }
            }

            const float g = ramp(g1a, g1b, i, n), mk = ramp(ma, mb, i, n), lvl = ramp(o.lvl, v.lvl, i, n);
            const float tm = tightMix, blend = ramp(o.blend, v.blend, i, n) * ramp(o.dist, v.dist, i, n);
            const float dist = ramp(o.dist, v.dist, i, n), keep = ramp(o.keep, v.keep, i, n), flip = ramp(o.flip, v.flip, i, n);
            const float master = ramp(o.master, v.master, i, n), eng = ramp(o.engage, v.engage, i, n);
            if (cabMix < 1.f) cabMix = std::min(1.f, cabMix + float(1 / (.012 * fs)));

            const double rest1 = shaped(bias), rest2 = shaped(.05), drive1 = g * 1.6f * sagG;

            {
                // ---- drive path ----
                F2 wet = {0, 0};
                if (driveOn) {
                    F2 d = c.dc.high(x) * gateG;
                    if (tightOn) { const F2 th = c.tight2.run(c.tight1.run(d)); d += tm * (th - d); }
                    d = c.attack.run(c.grunt.run(d));
                    F2 two[2], four[4];
                    c.hbA.up2(d, two);
                    c.hbB.up2(two[0], four);
                    c.hbB.up2(two[1], four + 2);
                    for (int j = 0; j < 4; ++j) {
                        const F2 in = four[j] * float(drive1);
                        F2 y = {c.clip1[0].run(in[0], bias, rest1), c.clip1[1].run(in[1], bias, rest1)};
                        y = c.hpMid.high(c.lpMid2.low(c.lpMid.low(y)));
                        y *= 2.4f;
                        const F2 z = {c.clip2[0].run(y[0], .05, rest2), c.clip2[1].run(y[1], .05, rest2)};
                        four[j] = c.lpTop.low(z);   // with the two clippers' half steps the chain is exactly 26
                    }
                    const F2 da = c.hbB.down2(four[0], four[1]), db = c.hbB.down2(four[2], four[3]);
                    wet = c.lpOut.run(c.hbA.down2(da, db)) * mk * hitG;
                }
                if (bentOn) {
                    F2 b = wet;
                    for (int k = 0; k < 2; ++k) {
                        float q = b[k];
                        if (v.cross > 0) { const float dz = v.cross * .2f; q = q > dz ? q - dz : q < -dz ? q + dz : 0.f; q *= 1 + v.cross * .8f; }
                        if (v.fold > 0) q += v.fold * (std::fabs(q) * 1.6f - q);
                        b[k] = q;
                    }
                    b *= ringW;
                    b *= 1 + std::min(1.f, v.loose * 20) * (looseG - 1);
                    b *= 1 + std::min(1.f, v.chat * 20) * (chatG - 1);
                    b = c.dcBent.high(b);                        // no standing offset from the folds
                    wet += bm * (b - wet);
                }
                wet *= lvl;
                // ---- clean path ----
                const F2 cd = c.clean.run(x, kLatency);
                F2 cl_ = cd;
                const F2 low = c.clp2.low(c.clp1.low(cd));
                cl_ += clpMix * (low - cl_);
                cl_ *= flip;
                cl_ = cd + dist * (cl_ - cd);                       // the clean trimmings belong to the drive mode
                // ---- blend ----
                const F2 straight = cl_ + blend * (wet - cl_);
                const F2 split = c.xap.run(cl_) + c.xhp2.run(c.xhp1.run(blend * (wet - cl_)));
                F2 y = straight + keep * (split - straight);
                // ---- EQ, cabinet, master ----
                for (int b = 0; b < 4; ++b) if (eqOn[b]) y = c.eq[b].run(y);
                F2 a1 = y;
                if (cabNow) for (auto& f : c.cab[cabSlot]) a1 = f.run(a1);
                if (cabMix < 1.f) {
                    F2 a0 = y;
                    if (cabOld) for (auto& f : c.cab[cabSlot ^ 1]) a0 = f.run(a0);
                    a1 = a0 + cabMix * (a1 - a0);
                }
                y = a1 * master;
                for (int k = 0; k < 2; ++k) {                       // a soft ceiling, out of the way under -1 dBFS
                    const float ay = std::fabs(y[k]);
                    if (ay > .89f) { const float e = (ay - .89f) / .11f; y[k] = std::copysign(.89f + .11f * e / (1 + e), y[k]); }
                }
                const F2 dry = c.dry.run(raw, kLatency);
                const F2 res = dry + eng * (y - dry);
                outL[i] = res[0]; outR[i] = res[1];
            }
        }
        {
            for (auto* f : {&c.tight1, &c.tight2, &c.grunt, &c.attack, &c.lpOut, &c.xap, &c.xhp1, &c.xhp2}) f->flush();
            for (auto& f : c.eq) f.flush();
            for (int k = 0; k < 2; ++k) for (auto& f : c.cab[k]) f.flush();
        }
    }

    // loudness make-up over the Drive knob, so that Level at noon sits near the dry sound (measured, tests/engine_test.cpp)
    static float makeup(float d)
    {
        static const float m[5] = {.52f, .31f, .265f, .24f, .225f};
        const float p = std::max(0.f, std::min(1.f, d)) * 4;
        const int i = std::min(3, int(p));
        return m[i] + (m[i + 1] - m[i]) * (p - i);
    }

    bool looseOn = true;
    int cabType[2] = {0, 0};
};

}  // namespace cl
