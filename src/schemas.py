from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator

VALID_INTENTS = {
    "policy_faq", "check_slots", "book", "cancel", "reschedule",
    "view_bookings", "memory_manage", "multi_intent", "clarify", "out_of_scope",
}


class AgentStepOutput(BaseModel):
    thought: str = Field(default="", description="Brief step reasoning")
    intent: str = Field(default="clarify")
    action: Literal["call_tool", "ask_confirmation", "respond"]
    tool_name: str | None = None
    tool_args: dict[str, Any] = Field(default_factory=dict)
    pending_action: dict[str, Any] | None = None
    missing_fields: list[str] = Field(default_factory=list)
    final_response: str | None = None

    @field_validator("thought", mode="before")
    @classmethod
    def _none_thought(cls, v: Any) -> str:
        return "" if v is None else str(v)

    @field_validator("tool_args", mode="before")
    @classmethod
    def _none_args(cls, v: Any) -> dict[str, Any]:
        return v if isinstance(v, dict) else {}

    @field_validator("missing_fields", mode="before")
    @classmethod
    def _none_missing(cls, v: Any) -> list[str]:
        return v if isinstance(v, list) else []

    @field_validator("intent", mode="before")
    @classmethod
    def _normalize_intent(cls, v: Any) -> str:
        s = str(v or "clarify").strip().lower()
        if s in VALID_INTENTS:
            return s
        if "book" in s:
            return "book"
        if "cancel" in s:
            return "cancel"
        if "resched" in s:
            return "reschedule"
        if "slot" in s or "avail" in s:
            return "check_slots"
        if "mem" in s or "pref" in s or "forget" in s:
            return "memory_manage"
        if "policy" in s or "faq" in s:
            return "policy_faq"
        return "multi_intent"
