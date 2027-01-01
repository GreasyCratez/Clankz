"""params.py - the parameter list for the skin, read from the plugin's own dump (build/params.json, written by the SDK build)."""
import json
import os

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "params.json")
with open(PATH, encoding="utf-8") as f:
    DUMP = json.load(f)
PARAMS = DUMP["params"]
NAMES = [p["name"] for p in PARAMS]
CHOICES = {p["name"]: p["choices"] for p in PARAMS if p["kind"] == "choice"}
BOOLS = [p["name"] for p in PARAMS if p["kind"] == "bool"]
DEFAULTS = {p["name"]: p["default"] for p in PARAMS}
TEXTS = {p["name"]: p["display"] for p in PARAMS}
IDS = [p["id"] for p in PARAMS]

# Q-Link columns, top to bottom (BENT's are in bent_spec)
MEMORY = [["Coarse", "Fine", "Feedback", "Blend"], ["Speed", "Depth", "Clix Rate", "Clix Level"],
          ["Slow/Fast", "Reverse", "Infinite", "Effect"], ["Output", "Mode", "Repeat", "Sync"]]
BARS = [["Length", "Tempo", "Feedback", "Blend"], ["Speed", "Depth", "Clix Level", "Reverse"],
        ["Record", "Play", "Loop Style", "Fine Mode"], ["Count In", "Tempo From", "Mode", "Effect"]]
MORE = [["Tone", "Low Keep", "Duck", "Width"], ["Bits", "Memory", "Clix To Memory", "Clear"], ["Sync", "Repeat", "Output", "Mode"]]
