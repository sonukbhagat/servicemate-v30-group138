import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any
from src.db.connection import get_connection


@dataclass
class ConversationState:
    session_id: str
    customer_id: str
    session_date: str
    session_time: str = "10:00"
    turn_count: int = 0
    pending_confirmation: dict[str, Any] | None = None
    pending_consent_facts: dict[str, str] = field(default_factory=dict)
    turns: list[dict[str, str]] = field(default_factory=list)
    rolling_summary: str = ""


class StateStore:
    def __init__(self, db_path: str = "data/pet_grooming.db"):
        self.db_path = db_path

    def load(self, session_id: str, customer_id: str, session_date: str, session_time: str = "10:00") -> ConversationState:
        conn = get_connection(self.db_path)
        row = conn.execute(
            "SELECT state_json FROM conversation_state WHERE session_id = ? AND customer_id = ?",
            (session_id, customer_id),
        ).fetchone()
        conn.close()
        if row:
            data = json.loads(row["state_json"])
            return ConversationState(**data)
        return ConversationState(
            session_id=session_id,
            customer_id=customer_id,
            session_date=session_date,
            session_time=session_time,
        )

    def save(self, state: ConversationState) -> None:
        conn = get_connection(self.db_path)
        conn.execute(
            """
            INSERT INTO conversation_state (session_id, customer_id, session_date, state_json, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                state_json = excluded.state_json,
                updated_at = excluded.updated_at
            """,
            (
                state.session_id,
                state.customer_id,
                state.session_date,
                json.dumps(asdict(state)),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()
        conn.close()
