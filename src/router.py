from src.agent import ReActAgent
from src.policy_engine import PolicyEngine
from src.state import ConversationState, StateStore


def route_turn(agent: ReActAgent, state: ConversationState, user_message: str, hybrid_opt: bool = True) -> str:
    """Routes deterministic FAQ/policy & memory-audit turns without LLM calls when hybrid_opt=True."""
    text = user_message.lower().strip()

    if hybrid_opt:
        if "cancellation" in text and "policy" in text and "book" not in text and "slot" not in text and "cancel " not in text:
            rules = PolicyEngine(agent.db_path).get_active_rules(state.session_date)
            pol = rules["cancellation_policy"]
            reply = f"As of {state.session_date} (Policy {pol['version']}): {pol['summary']}"
            state.turn_count += 1
            state.turns.extend([{"role": "user", "content": user_message}, {"role": "assistant", "content": reply}])
            StateStore(agent.db_path).save(state)
            return reply

        if "what do you remember about me" in text:
            mem = agent.memory.get_customer_memory(state.customer_id)
            prefs = [f"{f['fact_key']}={f['fact_value']}" for f in mem["semantic_preferences"]]
            evts = [f"{e['event_date']}: {e['summary']}" for e in mem["episodic_history"]]
            reply = (
                f"Saved preferences: {', '.join(prefs) if prefs else 'None'}.\n"
                f"Past events: {'; '.join(evts) if evts else 'None'}."
            )
            state.turn_count += 1
            state.turns.extend([{"role": "user", "content": user_message}, {"role": "assistant", "content": reply}])
            StateStore(agent.db_path).save(state)
            return reply

    return agent.run_turn(state, user_message)
