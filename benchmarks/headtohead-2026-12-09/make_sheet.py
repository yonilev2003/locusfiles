#!/usr/bin/env python3
"""make_sheet.py CORPUS RUNDIR LABEL -> blind/scoring-sheet-LABEL.md and arm-map-LABEL.json (sealed)."""
import json, random, sys, os
H = os.path.dirname(os.path.abspath(__file__)); corpus, rundir, label = sys.argv[1:4]
qs = json.load(open(f"{H}/questions-{corpus}.json")); rng = random.SystemRandom(); amap = {}
out = [f"# Head-to-head {label}, anonymous answer sheet", "Each question has two answers, labelled X and Y in random order. Arm identity is not shown.", ""]
for q in qs:
    arms = ["A", "B"]; rng.shuffle(arms); amap[q["id"]] = {"X": arms[0], "Y": arms[1]}
    out += [f"## {q['id']} ({q.get('type','')})", f"**Question:** {q['question']}", ""]
    for lab, arm in zip("XY", arms):
        r = json.load(open(f"{rundir}/{q['id']}-{arm}.json"))
        out += [f"### {q['id']}-{lab}", (r.get("answer") or "(no answer)").strip(), ""]
os.makedirs(f"{H}/blind", exist_ok=True)
open(f"{H}/blind/scoring-sheet-{label}.md", "w").write("\n".join(out))
json.dump(amap, open(f"{H}/arm-map-{label}.json", "w"))
print("sheet written; map sealed")
