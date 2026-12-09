import uuid
from typing import Any
import tiktoken
from src.config import TOKEN_BUDGET
from src.db.connection import get_connection
from src.state import ConversationState


def count_tokens(text: str) -> int:
    try:
        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text))
    except Exception:
        return max(1, len(text) // 4)


class MemoryManager:
    def __init__(self, db_path: str = "data/pet_grooming.db"):
        self.db_path = db_path

    def get_short_term_context(
        self, state: ConversationState, strategy: str = "window", window_k: int = 4
    ) -> tuple[str, int]:
        if strategy == "summary":
            recent = state.turns[-2:]
            lines = []
            if state.rolling_summary:
                lines.append(f"Earlier session summary: {state.rolling_summary}")
            for t in recent:
                lines.append(f"{t['role'].upper()}: {t['content']}")
            text = "\n".join(lines)
            return text, count_tokens(text)

        recent = state.turns[-window_k:]
        text = "\n".join(f"{t['role'].upper()}: {t['content']}" for t in recent)
        return text, count_tokens(text)

    def has_consent(self, customer_id: str) -> bool:
        conn = get_connection(self.db_path)
        row = conn.execute(
            "SELECT consent_save_prefs FROM customers WHERE customer_id = ?", (customer_id,)
        ).fetchone()
        conn.close()
        return bool(row and row["consent_save_prefs"] == 1)

    def set_consent(self, customer_id: str, consent: bool) -> None:
        conn = get_connection(self.db_path)
        conn.execute(
            "UPDATE customers SET consent_save_prefs = ? WHERE customer_id = ?",
            (1 if consent else 0, customer_id),
        )
        conn.commit()
        conn.close()

    def upsert_semantic_fact(
        self, customer_id: str, fact_key: str, fact_value: str, session_date: str, session_id: str
    ) -> dict[str, Any]:
        if not self.has_consent(customer_id):
            return {"status": "NEEDS_CONSENT", "message": "Ask customer permission before saving preferences."}
        conn = get_connection(self.db_path)
        conn.execute(
            """
            INSERT INTO memory_semantic (fact_id, customer_id, fact_key, fact_value, updated_on, source_session)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(customer_id, fact_key) DO UPDATE SET
                fact_value = excluded.fact_value,
                updated_on = excluded.updated_on,
                source_session = excluded.source_session
            """,
            (f"FACT-{uuid.uuid4().hex[:8]}", customer_id, fact_key, fact_value, session_date, session_id),
        )
        conn.commit()
        conn.close()
        return {"status": "SAVED", "fact_key": fact_key, "fact_value": fact_value}

    def add_episodic_event(
        self, customer_id: str, event_date: str, event_type: str, summary: str, ref_booking_id: str | None = None
    ) -> None:
        conn = get_connection(self.db_path)
        conn.execute(
            "INSERT INTO memory_episodic VALUES (?, ?, ?, ?, ?, ?)",
            (f"EVT-{uuid.uuid4().hex[:8]}", customer_id, event_date, event_type, summary, ref_booking_id),
        )
        conn.commit()
        conn.close()

    def forget_facts(self, customer_id: str, fact_keys: list[str], state: ConversationState | None = None) -> dict[str, Any]:
        conn = get_connection(self.db_path)
        deleted = []
        for key in fact_keys:
            cur = conn.execute(
                "DELETE FROM memory_semantic WHERE customer_id = ? AND fact_key = ?",
                (customer_id, key),
            )
            if cur.rowcount > 0:
                deleted.append(key)

        rows = conn.execute(
            "SELECT session_id, state_json FROM conversation_state WHERE customer_id = ?", (customer_id,)
        ).fetchall()
        for r in rows:
            s_text = r["state_json"]
            for key in fact_keys:
                token = key.replace("_pref", "").replace("_", " ")
                if token in s_text.lower():
                    s_text = s_text.replace(token, "[FORGOTTEN]")
            conn.execute("UPDATE conversation_state SET state_json = ? WHERE session_id = ?", (s_text, r["session_id"]))

        conn.commit()
        conn.close()

        if state:
            state.rolling_summary = ""
            state.pending_consent_facts = {k: v for k, v in state.pending_consent_facts.items() if k not in fact_keys}
        return {"status": "FORGOTTEN", "deleted_keys": deleted}

    def get_customer_memory(self, customer_id: str, query: str = "", top_k: int = 5) -> dict[str, Any]:
        conn = get_connection(self.db_path)
        sem = [
            dict(r)
            for r in conn.execute(
                "SELECT fact_key, fact_value, updated_on FROM memory_semantic WHERE customer_id = ? ORDER BY updated_on DESC",
                (customer_id,),
            ).fetchall()
        ]
        epi = [
            dict(r)
            for r in conn.execute(
                "SELECT event_date, event_type, summary, ref_booking_id FROM memory_episodic WHERE customer_id = ? ORDER BY event_date DESC LIMIT ?",
                (customer_id, top_k),
            ).fetchall()
        ]
        conn.close()

        if query:
            q_words = set(query.lower().split())
            sem.sort(
                key=lambda f: (
                    len(q_words & set(f"{f['fact_key']} {f['fact_value']}".lower().split())),
                    f["updated_on"],
                ),
                reverse=True,
            )
        return {"semantic_preferences": sem, "episodic_history": epi}

    def fit_to_budget(
        self, system_text: str, policy_text: str, ltm_text: str, stm_text: str, strategy: str = "priority"
    ) -> dict[str, Any]:
        max_prompt = TOKEN_BUDGET["total_max"] - TOKEN_BUDGET["reserved_output"]
        dropped_lines = 0
        stm_lines = stm_text.splitlines() if stm_text else []
        ltm_fitted = ltm_text

        def total() -> int:
            return count_tokens(system_text) + count_tokens(policy_text) + count_tokens(ltm_fitted) + count_tokens("\n".join(stm_lines))

        if strategy == "fifo" and total() > max_prompt:
            ltm_fitted = ""
            dropped_lines += 1

        while total() > max_prompt and stm_lines:
            stm_lines.pop(0)
            dropped_lines += 1

        return {
            "stm_fitted": "\n".join(stm_lines),
            "ltm_fitted": ltm_fitted,
            "prompt_tokens_est": total(),
            "dropped_lines": dropped_lines,
            "strategy": strategy,
        }
