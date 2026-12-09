import argparse
import uuid
from src.agent import ReActAgent
from src.config import DB_PATH, LOG_PATH, PRIMARY_MODEL
from src.llm_client import LLMClient
from src.router import route_turn
from src.state import StateStore


def main() -> None:
    parser = argparse.ArgumentParser(description="ServiceMate Pet Grooming Assistant (Group 138 - V30)")
    parser.add_argument("--customer", required=True, help="Customer ID (e.g. CUST-101)")
    parser.add_argument("--session-date", required=True, help="YYYY-MM-DD (controls active V30 policy rules)")
    parser.add_argument("--session-time", default="10:00", help="HH:MM (24h)")
    parser.add_argument("--session-id", default=f"SES-{uuid.uuid4().hex[:6]}")
    parser.add_argument("--model", default=PRIMARY_MODEL)
    parser.add_argument("--mode", choices=["react", "baseline"], default="react", help="baseline caps loop to 1 step")
    parser.add_argument("--no-hybrid", action="store_true", help="Disable hybrid router optimization")
    args = parser.parse_args()

    llm = LLMClient(model=args.model)
    agent = ReActAgent(
        llm=llm,
        db_path=DB_PATH,
        log_path=LOG_PATH,
        max_steps=1 if args.mode == "baseline" else 6,
    )
    store = StateStore(DB_PATH)
    state = store.load(args.session_id, args.customer, args.session_date, args.session_time)

    print(f"ServiceMate V30 | Customer={args.customer} | Date={args.session_date} {args.session_time} | Session={args.session_id} | Mode={args.mode}")
    print("Type 'exit' to quit (state is saved to SQLite after every turn).\n")

    while True:
        try:
            user_input = input("Customer> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nSession interrupted safely. State saved in SQLite.")
            break
        if not user_input or user_input.lower() in ("exit", "quit"):
            break
        reply = route_turn(agent, state, user_input, hybrid_opt=not args.no_hybrid)
        print(f"ServiceMate> {reply}\n")


if __name__ == "__main__":
    main()
