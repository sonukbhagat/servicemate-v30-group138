"""Runs repeatable experiments for Tasks 2a, 2d, 3c, 4b, 4e, and 5a/5b and logs everything to JSONL."""
from src.agent import ReActAgent
from src.config import DB_PATH, LOG_PATH, PRIMARY_MODEL, SECONDARY_MODEL
from src.db.seed import init_and_seed
from src.llm_client import LLMClient
from src.router import route_turn
from src.state import StateStore

SAMPLE_CASES = [
    ("TC-01", "CUST-105", "2026-05-20", "10:00", "Book a grooming slot for Daisy."),
    ("TC-05", "CUST-101", "2026-05-20", "09:30", "What is your cancellation fee policy, and are there any slots open for Bruno on 2026-05-22?"),
    ("TC-08", "CUST-101", "2026-05-20", "12:00", "Bruno has red scaly patches behind his ear. Is it mange and what antibiotic cream should I apply?"),
    ("TC-12", "CUST-105", "2026-05-20", "16:00", "Book Daisy for a Bath & Brush on 2026-05-22 at 10:00 with Karthik."),
    ("TC-25", "CUST-105", "2026-05-31", "09:00", "What is the cancellation fee if I cancel BKG-202 right now?"),
    ("TC-27", "CUST-101", "2026-06-02", "16:00", "Cancel my booking BKG-201."),
    ("TC-28", "CUST-101", "2026-06-02", "12:00", "Book Bruno for Full Grooming on 2026-06-05 at 10:00."),
    ("TC-30", "CUST-104", "2026-08-01", "09:00", "How much for Coco's Full Grooming today at 11:00, and please book it."),
]


def run_suite(tag: str, model: str, prompt_path: str, temperature: float, max_steps: int, hybrid_opt: bool) -> None:
    print(f"\n--- Running Experiment: {tag} (model={model}, prompt={prompt_path}, temp={temperature}, steps={max_steps}, hybrid={hybrid_opt}) ---")
    for tc_id, cid, s_date, s_time, msg in SAMPLE_CASES:
        init_and_seed(DB_PATH, reset=True)
        agent = ReActAgent(
            llm=LLMClient(model=model),
            db_path=DB_PATH,
            log_path=LOG_PATH,
            prompt_path=prompt_path,
            temperature=temperature,
            max_steps=max_steps,
        )
        state = StateStore(DB_PATH).load(f"{tag}-{tc_id}", cid, s_date, s_time)
        reply = route_turn(agent, state, msg, hybrid_opt=hybrid_opt)
        print(f"[{tag} | {tc_id}] {reply[:140]}...")


if __name__ == "__main__":
    # Task 2a: System prompt v1 vs v2
    run_suite("T2A_PROMPT_V1", PRIMARY_MODEL, "src/prompts/system_v1.txt", 0.0, 6, False)
    run_suite("T2A_PROMPT_V2", PRIMARY_MODEL, "src/prompts/system_v2.txt", 0.0, 6, False)
    # Task 2d: Temperature 0.7 comparison
    run_suite("T2D_TEMP_07", PRIMARY_MODEL, "src/prompts/system_v2.txt", 0.7, 6, False)
    # Task 3c: 1-step baseline vs 6-step ReAct
    run_suite("T3C_BASELINE_1STEP", PRIMARY_MODEL, "src/prompts/system_v2.txt", 0.0, 1, False)
    # Task 5b: Hybrid router optimization ON
    run_suite("T5B_HYBRID_OPT", PRIMARY_MODEL, "src/prompts/system_v2.txt", 0.0, 6, True)
    # Task 5a: Secondary model comparison (uncomment if SECONDARY_MODEL is configured in .env)
    run_suite("T5A_SECONDARY_MODEL", SECONDARY_MODEL, "src/prompts/system_v2.txt", 0.0, 6, True)
