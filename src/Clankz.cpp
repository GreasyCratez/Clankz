// Clankz - a modern metal bass drive: the parameters, programs and words. The sound is in cl_engine.h.
//
// in -> clean path  ---------------------------------------------\
//    -> gate -> Tight -> Grunt -> Attack -> clipper (4x) -> Level -> Blend / Keep Lows -> 4-band EQ -> cab -> Master
//
// MIT, (c) 2026 GreasyCratez.
#include "mpc_plugin.h"
#include "gc_preset_report.h"
#include "cl_engine.h"

#include <cstdio>
#include <initializer_list>
#include <utility>

namespace {
// Order and ids are permanent once released.
enum P { pMaster, pDrive, pLevel, pBlend, pBass, pLoMid, pHiMid, pTreble, pAttack, pGrunt, pLoFreq, pHiFreq, pDist, pEngage,
         pGate, pTight, pKeep, pCleanLp, pPhase, pCab, pTrim,
         bLoose, bStarve, bRing, bSag, bCross, bFold, bChatter, bBend, kCount };
}

class Clankz : public mpc::Plugin
{
    static mpc::PluginInfo infoForHost()
    {
        mpc::PluginInfo i;
        i.name = "Clankz"; i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('C', 'l', 'n', 'k');
        i.version = 1000; i.isInstrument = false;
        i.numInputs = i.numOutputs = 2; i.tailSamples = 44100;
        return i;
    }

public:
    cl::Engine engine;

    Clankz() : mpc::Plugin(infoForHost())
    {
        addParam(mpc::floatParam("master", "Master", -24, 12, 0, "", 1));          // harmless when the host nudges it
        addParam(mpc::intParam("drive", "Drive", 0, 100, 45, ""));
        addParam(mpc::intParam("level", "Level", 0, 100, 50, ""));
        addParam(mpc::intParam("blend", "Blend", 0, 100, 60, ""));
        addParam(mpc::floatParam("bass", "Bass", -12, 12, 0, "", 1));
        addParam(mpc::floatParam("lomids", "Lo Mids", -12, 12, 0, "", 1));
        addParam(mpc::floatParam("himids", "Hi Mids", -12, 12, 0, "", 1));
        addParam(mpc::floatParam("treble", "Treble", -12, 12, 0, "", 1));
        addParam(mpc::choiceParam("attack", "Attack", {"Cut", "Flat", "Boost"}, 1));
        addParam(mpc::choiceParam("grunt", "Grunt", {"Cut", "Flat", "Boost"}, 1));
        addParam(mpc::choiceParam("lofreq", "Lo Mid Freq", {"250 Hz", "500 Hz", "1 kHz"}, 1));
        addParam(mpc::choiceParam("hifreq", "Hi Mid Freq", {"750 Hz", "1.5 kHz", "3 kHz"}, 1));
        addParam(mpc::boolParam("dist", "Distortion", true));
        addParam(mpc::boolParam("engage", "Engage", true));
        addParam(mpc::intParam("gate", "Gate", 0, 100, 0, ""));
        addParam(mpc::intParam("tight", "Tight", 0, 100, 0, ""));
        addParam(mpc::boolParam("keeplows", "Keep Lows", true));
        addParam(mpc::intParam("cleanlp", "Clean LP", 0, 100, 0, ""));
        addParam(mpc::choiceParam("phase", "Clean Phase", {"Normal", "Flipped"}, 0));
        addParam(mpc::choiceParam("cab", "Cabinet", {"Off", "8x10", "4x10", "1x15"}, 0));
        addParam(mpc::floatParam("trim", "Input", -18, 18, 0, "", 1));
        static const char* const kId[7] = {"b_loose", "b_starve", "b_ring", "b_sag", "b_cross", "b_fold", "b_chatter"};
        static const char* const kName[7] = {"Loose Rivet", "Starve", "Ring Leak", "Rail Sag", "Dead Zone", "Fold Back", "Chatter"};
        for (int k = 0; k < 7; k++) addParam(mpc::intParam(kId[k], kName[k], 0, 100, 0, ""));
        addParam(mpc::boolParam("b_bend", "Bend", false));
        programs();
        setProgram(0);
    }

    void prepare(double rate, int) override
    {
        const double r = rate > 0 ? rate : 44100;
        if (r != rate_) { rate_ = r; engine.prepare(r); }
    }
    void reset() override {}                       // nothing to clear: a program pick must not click

    bool formatValue(int i, float v, std::string& out) override
    {
        char s[32];
        const int n = int(std::floor(v + .5f));
        if (i == pMaster || i == pTrim || (i >= pBass && i <= pTreble))
            std::snprintf(s, sizeof s, v > .04f ? "+%.1f dB" : v < -.04f ? "%.1f dB" : "0.0 dB", double(v));
        else if (i == pDrive || i == pLevel) std::snprintf(s, sizeof s, "%d %%", n);
        else if (i == pBlend) { if (n == 0) std::snprintf(s, sizeof s, "Clean"); else if (n >= 100) std::snprintf(s, sizeof s, "Dirty"); else std::snprintf(s, sizeof s, "%d %%", n); }
        else if (i == pGate) { if (n == 0) std::snprintf(s, sizeof s, "Off"); else std::snprintf(s, sizeof s, "%.0f dB", double(-72 + n * .44f)); }
        else if (i == pTight) { if (n == 0) std::snprintf(s, sizeof s, "Off"); else std::snprintf(s, sizeof s, "%.0f Hz", 20 * std::pow(18.0, n * .01)); }
        else if (i == pCleanLp) { const double hz = 8000 * std::pow(.02, n * .01); if (n == 0) std::snprintf(s, sizeof s, "Full"); else if (hz >= 1000) std::snprintf(s, sizeof s, "%.1f kHz", hz * .001); else std::snprintf(s, sizeof s, "%.0f Hz", hz); }
        else if (i >= bLoose && i < bBend) std::snprintf(s, sizeof s, "%d %%", n);
        else return false;
        out = s;
        return true;
    }

    void process(mpc::ProcessContext& ctx) override
    {
        const int n = ctx.numFrames;
        if (n <= 0 || ctx.numOutputs < 1 || !ctx.outputs) return;
        float v[kCount];
        for (int i = 0; i < kCount; i++) v[i] = get(i);
        auto on = [&](int i) { return v[i] > .5f; };
        auto whole = [&](int i) { return int(v[i] + .5f); };

        cl::Settings s;
        s.master = std::pow(10.f, v[pMaster] * .05f);
        s.trim = std::pow(10.f, v[pTrim] * .05f);
        s.drive = v[pDrive] * .01f; s.level = v[pLevel] * .01f; s.blend = v[pBlend] * .01f;
        s.bass = v[pBass]; s.loMid = v[pLoMid]; s.hiMid = v[pHiMid]; s.treble = v[pTreble];
        s.attack = whole(pAttack); s.grunt = whole(pGrunt); s.loFreq = whole(pLoFreq); s.hiFreq = whole(pHiFreq);
        s.dist = on(pDist); s.engage = on(pEngage); s.keepLows = on(pKeep); s.flip = on(pPhase); s.cab = whole(pCab);
        s.gate = v[pGate] * .01f; s.tight = v[pTight] * .01f; s.cleanLp = v[pCleanLp] * .01f;
        s.bent = on(bBend);
        s.bLoose = v[bLoose] * .01f; s.bStarve = v[bStarve] * .01f; s.bRing = v[bRing] * .01f; s.bSag = v[bSag] * .01f;
        s.bCross = v[bCross] * .01f; s.bFold = v[bFold] * .01f; s.bChatter = v[bChatter] * .01f;

        const float* in[2] = {nullptr, nullptr};
        for (int ch = 0; ch < 2; ch++) if (ctx.inputs && ctx.numInputs > 0) in[ch] = ctx.inputs[std::min(ch, ctx.numInputs - 1)];
        float spare[64], zero[64] = {};
        for (int at = 0; at < n;) {
            const int m = std::min(n - at, 64);
            float* outR = ctx.numOutputs > 1 && ctx.outputs[1] ? ctx.outputs[1] + at : spare;
            engine.process(s, in[0] ? in[0] + at : zero, in[1] ? in[1] + at : zero, ctx.outputs[0] + at, outR, m);
            at += m;
        }
    }

private:
    using Set = std::initializer_list<std::pair<int, float>>;
    void prog(const char* name, int drive, int level, int blend, Set set = {})
    {
        std::vector<float> v((size_t)kCount, 0.f);
        for (int i = 0; i < kCount; i++) v[(size_t)i] = param(i).def;
        v[pDrive] = float(drive); v[pLevel] = float(level); v[pBlend] = float(blend);
        for (auto& p : set) v[(size_t)p.first] = p.second;
        addProgram(name, v);
    }
    void programs()
    {
        // Attack / Grunt: 0 cut, 1 flat, 2 boost. Lo freq: 250 500 1k. Hi freq: 750 1.5k 3k.
        prog("Init", 45, 50, 60, {{pAttack, 2}});
        // bass
        prog("Clank The Pick", 55, 50, 70, {{pAttack, 2}, {pHiFreq, 2}, {pHiMid, 3}, {pTreble, 2}, {pBass, 2}});
        prog("Fingers With Teeth", 40, 50, 55, {{pAttack, 2}, {pLoFreq, 1}, {pLoMid, -2}, {pHiMid, 2}, {pBass, 2}});
        prog("Slap And Snap", 30, 50, 50, {{pAttack, 2}, {pGrunt, 1}, {pLoFreq, 1}, {pLoMid, -5}, {pTreble, 4}, {pBass, 3}});
        prog("Five String Tight", 62, 46, 50, {{pMaster, 2.0f}, {pAttack, 2}, {pGrunt, 0}, {pTight, 30}, {pLoFreq, 2}, {pLoMid, 1}, {pHiFreq, 2}, {pHiMid, 3}, {pBass, 1}});
        prog("Drop Tune Wall", 85, 50, 80, {{pMaster, 0.0f}, {pAttack, 1}, {pGrunt, 0}, {pTight, 25}, {pGate, 30}, {pHiMid, 2}, {pBass, 3}});
        prog("Djent Machine", 72, 56, 78, {{pMaster, 0.5f}, {pAttack, 2}, {pGrunt, 0}, {pTight, 42}, {pGate, 45}, {pLoFreq, 1}, {pLoMid, -6}, {pHiFreq, 1}, {pHiMid, 4}, {pTreble, 2}});
        prog("Light Grind", 18, 49, 55, {{pMaster, -0.5f}, {pAttack, 2}, {pHiFreq, 2}, {pHiMid, 2}});
        prog("Warm Push", 30, 49, 50, {{pMaster, -1.0f}, {pAttack, 0}, {pGrunt, 2}, {pLoFreq, 0}, {pLoMid, 2}, {pTreble, -3}});
        prog("Grunt All The Way", 70, 46, 72, {{pMaster, -0.5f}, {pGrunt, 2}, {pAttack, 1}, {pHiMid, 1}});
        prog("Snarl At The Top", 100, 44, 75, {{pAttack, 2}, {pGrunt, 2}, {pHiFreq, 2}, {pHiMid, 2}, {pGate, 25}});
        prog("Full Drive Keeps Pick", 100, 45, 85, {{pAttack, 2}, {pGrunt, 0}, {pHiMid, 3}, {pTreble, 1}, {pGate, 35}});
        prog("Scooped Thrash", 68, 52, 75, {{pMaster, -0.4f}, {pAttack, 2}, {pLoFreq, 1}, {pLoMid, -6}, {pHiFreq, 1}, {pHiMid, -2}, {pBass, 4}, {pTreble, 4}, {pGate, 25}});
        prog("Mid Forward Cut", 55, 40, 65, {{pLoFreq, 2}, {pLoMid, 4}, {pHiFreq, 0}, {pHiMid, 4}, {pTreble, -2}});
        prog("Studio Parallel", 60, 50, 35, {{pAttack, 2}, {pGrunt, 1}, {pHiMid, 2}, {pBass, 1}});
        prog("Clean EQ Only", 40, 50, 50, {{pDist, 0}, {pBass, 3}, {pLoFreq, 1}, {pLoMid, -3}, {pHiFreq, 2}, {pHiMid, 2}, {pTreble, 2}});
        prog("Clean And Polite", 45, 50, 50, {{pDist, 0}});
        prog("Through The Eight Ten", 55, 47, 65, {{pAttack, 2}, {pCab, 1}, {pBass, 2}, {pHiMid, 2}, {pTreble, 3}});
        prog("Four Ten Punch", 48, 50, 60, {{pAttack, 2}, {pCab, 2}, {pBass, 2}, {pTreble, 2}});
        prog("Old Fifteen", 40, 42, 60, {{pMaster, 0.5f}, {pAttack, 1}, {pGrunt, 2}, {pCab, 3}, {pTreble, 3}});
        prog("Split Low Clean", 80, 46, 90, {{pMaster, 0.5f}, {pCleanLp, 62}, {pAttack, 2}, {pGrunt, 0}, {pHiMid, 2}});
        prog("Fuzzy Low B", 90, 44, 70, {{pMaster, 0.5f}, {pAttack, 0}, {pGrunt, 2}, {pTight, 10}, {pTreble, -3}, {pGate, 30}});
        // 808, kick, synth bass, drums
        prog("Eight Oh Eight Teeth", 48, 45, 55, {{pAttack, 1}, {pGrunt, 2}, {pLoFreq, 2}, {pLoMid, 2}, {pBass, 1}});
        prog("Eight Oh Eight Crush", 80, 45, 70, {{pMaster, -0.5f}, {pGrunt, 2}, {pHiMid, 2}, {pTreble, -2}, {pGate, 20}});
        prog("Kick With Click", 35, 52, 45, {{pAttack, 2}, {pGrunt, 1}, {pHiFreq, 2}, {pHiMid, 4}, {pLoFreq, 1}, {pLoMid, -4}, {pBass, 2}});
        prog("Kick Under Rivets", 62, 45, 55, {{pMaster, -0.5f}, {pAttack, 0}, {pGrunt, 2}, {pBass, 2}, {pTreble, -2}});
        prog("Synth Bass Grind", 58, 45, 62, {{pAttack, 1}, {pGrunt, 2}, {pHiFreq, 1}, {pHiMid, 3}});
        prog("Reese Sharpener", 66, 46, 66, {{pAttack, 2}, {pLoFreq, 0}, {pLoMid, -2}, {pHiMid, 3}, {pTreble, 2}});
        prog("Drum Bus Smack", 28, 52, 35, {{pAttack, 2}, {pGrunt, 1}, {pBass, 2}, {pLoMid, -3}, {pTreble, 2}});
        prog("Break Crusher", 76, 46, 60, {{pAttack, 1}, {pGrunt, 1}, {pTreble, -1}, {pGate, 15}});
        // bent
        prog("Bent: Loose Rivet", 65, 48, 75, {{pMaster, 0.5f}, {bBend, 1}, {bLoose, 65}, {pAttack, 2}});
        prog("Bent: Starved Robot", 75, 50, 70, {{bBend, 1}, {bStarve, 80}, {bSag, 55}});
        prog("Bent: Ring In The Seam", 45, 48, 60, {{pMaster, 3.0f}, {bBend, 1}, {bRing, 45}, {bFold, 30}});
        prog("Bent: Dead Zone Chatter", 70, 52, 80, {{pMaster, 1.5f}, {bBend, 1}, {bCross, 55}, {bChatter, 45}});
    }

    double rate_ = 0;
};
static_assert(kCount == 29, "parameter order is permanent");
#ifndef CLANKZ_NO_ENTRY
GC_PLUGIN_ENTRY(Clankz)
#endif
