from typing import Any, Literal
from pydantic import BaseModel, Field


class AgentStepOutput(BaseModel):
    thought: str = Field(..., description="Brief step reasoning")
    intent: Literal[
        "policy_faq", "check_slots", "book", "cancel", "reschedule",
        "view_bookings", "memory_manage", "multi_intent", "clarify", "out_of_scope"
    ]
    action: Literal["call_tool", "ask_confirmation", "respond"]
    tool_name: str | None = None
    tool_args: dict[str, Any] = Field(default_factory=dict)
    pending_action: dict[str, Any] | None = None
    missing_fields: list[str] = Field(default_factory=list)
    final_response: str | None = None
