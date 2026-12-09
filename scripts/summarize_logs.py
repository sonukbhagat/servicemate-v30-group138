import json
from collections import defaultdict
from pathlib import Path


def summarize(log_path: str = "logs/final_eval_log.jsonl", daily_chats: int = 150, turns_per_chat: float = 4.5) -> None:
    p = Path(log_path)
    if not p.exists():
        print(f"No log found at {log_path}")
        return

    by_model = defaultdict(lambda: {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "latency_ms": 0.0, "cost_usd": 0.0})
    tool_counts = defaultdict(int)
    unique_turns = set()

    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        ev = json.loads(line)
        if ev.get("event_type") == "llm_call":
            m = by_model[ev["model"]]
            m["calls"] += 1
            m["prompt_tokens"] += ev["prompt_tokens"]
            m["completion_tokens"] += ev["completion_tokens"]
            m["latency_ms"] += ev["latency_ms"]
            m["cost_usd"] += ev["cost_usd"]
            unique_turns.add((ev.get("session_id"), ev.get("turn")))
        elif ev.get("event_type") == "tool_call":
            tool_counts[ev["tool_name"]] += 1

    monthly_turns = daily_chats * turns_per_chat * 30
    print("=== LLM Usage Summary (directly from unedited JSONL log) ===")
    for model, stats in by_model.items():
        avg_lat = stats["latency_ms"] / max(1, stats["calls"])
        avg_cost_per_call = stats["cost_usd"] / max(1, stats["calls"])
        est_monthly = avg_cost_per_call * (stats["calls"] / max(1, len(unique_turns))) * monthly_turns
        print(
            f"Model={model} | Calls={stats['calls']} | InTok={stats['prompt_tokens']} | "
            f"OutTok={stats['completion_tokens']} | AvgLat={avg_lat:.1f}ms | "
            f"LoggedCost=${stats['cost_usd']:.5f} | EstMonthly({int(monthly_turns)} turns)=${est_monthly:.2f}"
        )

    print("\n=== Tool Call Counts ===")
    for name, count in sorted(tool_counts.items()):
        print(f"  {name}: {count}")


if __name__ == "__main__":
    summarize()
