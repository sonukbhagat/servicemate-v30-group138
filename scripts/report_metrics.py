import json
from collections import defaultdict
from pathlib import Path

log_path = Path("logs/final_eval_log.jsonl")
events = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]

groups = defaultdict(lambda: {"llm_calls": 0, "tool_calls": 0, "in_tok": 0, "out_tok": 0, "lat_ms": 0.0, "cost": 0.0, "sessions": set()})

for ev in events:
    sid = ev.get("session_id", "OTHER")
    key = sid.split("-TC")[0] if "-TC" in sid else sid
    g = groups[key]
    g["sessions"].add(sid)
    if ev.get("event_type") == "llm_call":
        g["llm_calls"] += 1
        g["in_tok"] += ev["prompt_tokens"]
        g["out_tok"] += ev["completion_tokens"]
        g["lat_ms"] += ev["latency_ms"]
        g["cost"] += ev["cost_usd"]
    elif ev.get("event_type") == "tool_call":
        g["tool_calls"] += 1

print("=== Exact Per-Experiment / Scenario Breakdown (from logs/final_eval_log.jsonl) ===")
print(f"{'Group':22s} | {'Sess':>4s} | {'LLM':>4s} | {'Tool':>4s} | {'InTok':>7s} | {'OutTok':>6s} | {'AvgLatMs':>8s} | {'CostUSD':>9s} | {'EstMo(20250t)':>13s}")
print("-" * 102)
for k, g in sorted(groups.items()):
    n_sess = max(1, len(g["sessions"]))
    avg_lat = g["lat_ms"] / max(1, g["llm_calls"])
    est_mo = (g["cost"] / n_sess) * 20250
    print(f"{k:22s} | {n_sess:4d} | {g['llm_calls']:4d} | {g['tool_calls']:4d} | {g['in_tok']:7d} | {g['out_tok']:6d} | {avg_lat:8.1f} | ${g['cost']:8.5f} | ${est_mo:12.2f}")

print("\n=== Sample Task 1(d) Multi-Step Lifecycle Trace (SES-MEM3) ===")
for ev in events:
    if ev.get("session_id") == "SES-MEM3":
        if ev["event_type"] == "llm_call":
            print(f"  [LLM step={ev.get('step')}] model={ev['model']} in={ev['prompt_tokens']} out={ev['completion_tokens']} total={ev['total_tokens']} lat={ev['latency_ms']}ms")
        elif ev["event_type"] == "tool_call":
            print(f"  [TOOL step={ev.get('step')}] {ev['tool_name']}({ev.get('args')}) -> status={ev.get('result', {}).get('status')}")
