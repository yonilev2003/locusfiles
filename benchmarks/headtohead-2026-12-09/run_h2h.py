#!/usr/bin/env python3
"""Head-to-head runner (see protocol.md). One fresh headless Claude Code session per
(question, arm); same model and prompt wording; built-in tools off; only the arm's MCP server allowed.
Usage: run_h2h.py CORPUS(demo|rfcs) OUTDIR [--arms A,B] [--ids Q1,Q2] [--workers 3] [--budget 1.5]"""
import argparse, json, os, subprocess, sys, time, concurrent.futures as cf
H = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("corpus"); ap.add_argument("out")
ap.add_argument("--arms", default="A,B"); ap.add_argument("--ids", default="")
ap.add_argument("--workers", type=int, default=3); ap.add_argument("--budget", default="1.5")
ap.add_argument("--model", default="claude-sonnet-5-5"); ap.add_argument("--max-turns", default="30")
a = ap.parse_args()
qs = json.load(open(f"{H}/questions-{a.corpus}.json"))
if a.ids: qs = [q for q in qs if q["id"] in a.ids.split(",")]
os.makedirs(a.out, exist_ok=True)
def one(q, arm):
    tag = f"{q['id']}-{arm}"; raw = f"{a.out}/{tag}.jsonl"
    cfg = f"{H}/arm{arm}-{a.corpus}.json"; server = "fs" if arm == "A" else "locus"
    cmd = ["claude", "-p", q["question"], "--model", a.model, "--tools", "", "--strict-mcp-config",
           "--mcp-config", cfg, "--allowedTools", f"mcp__{server}", "--setting-sources", "",
           "--disable-slash-commands", "--no-session-persistence", "--max-turns", a.max_turns,
           "--max-budget-usd", a.budget, "--output-format", "stream-json", "--verbose"]
    t0 = time.time()
    p = subprocess.run(cmd, cwd=f"{H}/corpus-{a.corpus}", capture_output=True, text=True, timeout=900)
    open(raw, "w").write(p.stdout)
    res = {"id": q["id"], "arm": arm, "wall_s": round(time.time() - t0, 1), "rc": p.returncode, "tool_calls": 0, "tools": []}
    for line in p.stdout.splitlines():
        try: e = json.loads(line)
        except Exception: continue
        if e.get("type") == "assistant":
            for c in e.get("message", {}).get("content", []):
                if c.get("type") == "tool_use": res["tool_calls"] += 1; res["tools"].append(c.get("name"))
        if e.get("type") == "result":
            res.update(answer=e.get("result"), cost_usd=e.get("total_cost_usd"), turns=e.get("num_turns"),
                       subtype=e.get("subtype"), is_error=e.get("is_error"))
    if p.stderr.strip(): res["stderr"] = p.stderr.strip()[:500]
    json.dump(res, open(f"{a.out}/{tag}.json", "w"), ensure_ascii=False, indent=1)
    print(tag, res.get("subtype"), res["tool_calls"], "calls", res.get("cost_usd"), "usd", res["wall_s"], "s", flush=True)
    return res
jobs = [(q, arm) for q in qs for arm in a.arms.split(",")]
with cf.ThreadPoolExecutor(a.workers) as ex:
    out = list(ex.map(lambda j: one(*j), jobs))
tot = sum((r.get("cost_usd") or 0) for r in out)
print("TOTAL cost_usd", round(tot, 3), "sessions", len(out))
