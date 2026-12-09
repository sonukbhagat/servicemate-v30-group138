import hashlib
import json
from pathlib import Path
from typing import Any
from pydantic import ValidationError

from src.llm_client import LLMClient
from src.logger import EventLogger
from src.memory import MemoryManager
from src.policy_engine import PolicyEngine
from src.schemas import AgentStepOutput
from src.state import ConversationState, StateStore
from src.tools import ToolExecutor

MAX_REACT_STEPS = 8

TOOL_SIGNATURES = {
    "get_customer_pets": "get_customer_pets({})",
    "get_customer_bookings": "get_customer_bookings({})",
    "get_policy_rules": "get_policy_rules({})",
    "preflight_and_suggest_slots": "preflight_and_suggest_slots({'pet_id': '...', 'service_id': '...', 'preferred_date': 'YYYY-MM-DD', 'preferred_groomer_name': 'optional'})",
    "book_appointment": "book_appointment({'pet_id': '...', 'slot_id': '...', 'service_id': '...', 'confirmed': false})",
    "cancel_appointment": "cancel_appointment({'booking_id': '...', 'confirmed': false})",
    "reschedule_appointment": "reschedule_appointment({'booking_id': '...', 'new_slot_id': '...', 'confirmed': false})",
    "get_customer_memory": "get_customer_memory({'query': ''})",
    "set_consent": "set_consent({'consent': true})",
    "upsert_semantic_fact": "upsert_semantic_fact({'fact_key': '...', 'fact_value': '...'})",
    "forget_facts": "forget_facts({'fact_keys': ['...']})",
}


class ReActAgent:
    def __init__(
        self,
        llm: LLMClient,
        db_path: str = "data/pet_grooming.db",
        log_path: str = "logs/final_eval_log.jsonl",
        prompt_path: str = "src/prompts/system_v2.txt",
        stm_strategy: str = "window",
        budget_strategy: str = "priority",
        temperature: float = 0.0,
        max_steps: int = MAX_REACT_STEPS,
    ):
        self.llm = llm
        self.db_path = db_path
        self.tools = ToolExecutor(db_path)
        self.policy = PolicyEngine(db_path)
        self.memory = MemoryManager(db_path)
        self.state_store = StateStore(db_path)
        self.logger = EventLogger(
            log_path,
            pii_names=["Aarav Mehta", "Neha Nair", "Rohan Das", "Priya Verma", "Vikram Joshi"],
        )
        self.system_prompt = Path(prompt_path).read_text(encoding="utf-8")
        self.stm_strategy = stm_strategy
        self.budget_strategy = budget_strategy
        self.temperature = temperature
        self.max_steps = max_steps

    def _dispatch_tool(self, state: ConversationState, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        cid = state.customer_id
        s_date = state.session_date
        s_dt = f"{state.session_date}T{state.session_time}:00"
        args = args if isinstance(args, dict) else {}
        idem = hashlib.sha256(
            f"{state.session_id}:{tool_name}:{json.dumps(args, sort_keys=True)}".encode()
        ).hexdigest()[:16]

        try:
            if tool_name == "get_customer_pets":
                return self.tools.get_customer_pets(cid)
            if tool_name == "get_customer_bookings":
                return self.tools.get_customer_bookings(cid)
            if tool_name == "get_policy_rules":
                return self.tools.get_policy_rules(s_date)
            if tool_name == "preflight_and_suggest_slots":
                return self.tools.preflight_and_suggest_slots(
                    cid, args["pet_id"], args["service_id"], s_date,
                    args.get("preferred_date"), args.get("preferred_groomer_name"),
                )
            if tool_name == "book_appointment":
                return self.tools.book_appointment(
                    cid, args["pet_id"], args["slot_id"], args["service_id"], s_date, idem,
                    confirmed=bool(args.get("confirmed", False)),
                )
            if tool_name == "cancel_appointment":
                return self.tools.cancel_appointment(
                    cid, args["booking_id"], s_dt, idem, confirmed=bool(args.get("confirmed", False))
                )
            if tool_name == "reschedule_appointment":
                return self.tools.reschedule_appointment(
                    cid, args["booking_id"], args["new_slot_id"], s_date, idem,
                    confirmed=bool(args.get("confirmed", False)),
                )
            if tool_name == "get_customer_memory":
                return self.memory.get_customer_memory(cid, args.get("query", ""))
            if tool_name == "set_consent":
                self.memory.set_consent(cid, bool(args.get("consent", True)))
                return {"status": "CONSENT_UPDATED", "consent": bool(args.get("consent", True))}
            if tool_name == "upsert_semantic_fact":
                return self.memory.upsert_semantic_fact(cid, args["fact_key"], args["fact_value"], s_date, state.session_id)
            if tool_name == "forget_facts":
                return self.memory.forget_facts(cid, args.get("fact_keys", []), state=state)
            if tool_name == "ask_confirmation":
                return {"status": "VALIDATION_ERROR", "error": "'ask_confirmation' is an action, NOT a tool! First call preflight_and_suggest_slots(pet_id, service_id, preferred_date) to get a real slot_id (like SLT-04B), then call book_appointment(pet_id, slot_id, service_id, confirmed=false)."}
            return {"status": "VALIDATION_ERROR", "error": f"Unknown tool '{tool_name}'. Valid tools: {list(TOOL_SIGNATURES.keys())}"}
        except (KeyError, TypeError, ValueError) as exc:
            hint = TOOL_SIGNATURES.get(tool_name, "Check tool name and required arguments.")
            return {
                "status": "VALIDATION_ERROR",
                "error": f"Missing or invalid argument {exc} for '{tool_name}'. Expected: {hint}",
            }

    @staticmethod
    def _extract_prefs(text: str) -> dict[str, str]:
        t = text.lower()
        prefs: dict[str, str] = {}
        if "unscented medicated" in t:
            prefs["shampoo_pref"] = "unscented medicated shampoo"
        elif "oatmeal" in t:
            prefs["shampoo_pref"] = "oatmeal shampoo"
        if "towel-dry" in t or "towel dry" in t or "loud dryer" in t:
            prefs["dryer_pref"] = "towel-dry (avoids loud dryers)"
        if "afternoon" in t and ("prefer" in t or "slot" in t):
            prefs["time_pref"] = "afternoon"
        elif "morning" in t and ("prefer" in t or "slot" in t):
            prefs["time_pref"] = "morning"
        return prefs

    def run_turn(self, state: ConversationState, user_message: str) -> str:
        state.turn_count += 1
        state.turns.append({"role": "user", "content": user_message})

        lower = user_message.strip().lower()

        # Code-enforced forget request (Task 4c/4d)
        if "forget" in lower:
            keys = []
            if "shampoo" in lower:
                keys.append("shampoo_pref")
            if "dryer" in lower:
                keys.append("dryer_pref")
            if "time" in lower or "morning" in lower or "afternoon" in lower:
                keys.append("time_pref")
            if keys:
                res = self.memory.forget_facts(state.customer_id, keys, state=state)
                self.logger.log({
                    "event_type": "tool_call", "session_id": state.session_id,
                    "session_date": state.session_date, "customer_id": state.customer_id,
                    "turn": state.turn_count, "tool_name": "forget_facts",
                    "args": {"fact_keys": keys}, "result": res,
                })
                reply = f"Done—I have completely forgotten {', '.join(keys)} from your saved preferences and session records."
                state.turns.append({"role": "assistant", "content": reply})
                self.state_store.save(state)
                return reply

        # Code-enforced preference consent / update sync (Task 4c/4d)
        extracted_prefs = self._extract_prefs(user_message)
        if extracted_prefs:
            if self.memory.has_consent(state.customer_id):
                for k, v in extracted_prefs.items():
                    res = self.memory.upsert_semantic_fact(state.customer_id, k, v, state.session_date, state.session_id)
                    self.logger.log({
                        "event_type": "tool_call", "session_id": state.session_id,
                        "session_date": state.session_date, "customer_id": state.customer_id,
                        "turn": state.turn_count, "tool_name": "upsert_semantic_fact",
                        "args": {"fact_key": k, "fact_value": v}, "result": res,
                    })
            else:
                state.pending_consent_facts.update(extracted_prefs)
        if state.pending_confirmation:
            if any(w in lower for w in ("don't book", "never mind", "do not", "abort", "cancel that")):
                state.pending_confirmation = None
                reply = "Understood—I have cancelled the pending request. No changes were made to your bookings."
                state.turns.append({"role": "assistant", "content": reply})
                self.state_store.save(state)
                return reply
            if any(w in lower for w in ("yes", "confirm", "go ahead", "proceed", "book it")):
                pending = state.pending_confirmation
                actions = pending.get("actions", [pending]) if isinstance(pending, dict) else []
                valid_actions = [a for a in actions if isinstance(a, dict) and a.get("tool_name")]
                if valid_actions:
                    results = []
                    for act in valid_actions:
                        act_args = {**(act.get("tool_args") or {}), "confirmed": True}
                        res = self._dispatch_tool(state, act["tool_name"], act_args)
                        self.logger.log({
                            "event_type": "tool_call",
                            "session_id": state.session_id,
                            "session_date": state.session_date,
                            "customer_id": state.customer_id,
                            "turn": state.turn_count,
                            "tool_name": act["tool_name"],
                            "args": act_args,
                            "result": res,
                        })
                        results.append(res)
                    if state.pending_consent_facts and "save" in lower:
                        self.memory.set_consent(state.customer_id, True)
                        for k, v in state.pending_consent_facts.items():
                            self.memory.upsert_semantic_fact(state.customer_id, k, v, state.session_date, state.session_id)
                        state.pending_consent_facts = {}
                    state.pending_confirmation = None
                    reply = f"Done! Action completed: {json.dumps(results)}"
                    state.turns.append({"role": "assistant", "content": reply})
                    self.state_store.save(state)
                    return reply
                state.pending_confirmation = None

        policy_block = self.policy.format_policy_prompt_block(state.session_date)
        ltm = self.memory.get_customer_memory(state.customer_id, query=user_message)
        pets_info = self.tools.get_customer_pets(state.customer_id)["pets"]
        pets_summary = [{"pet_id": x["pet_id"], "name": x["name"], "species": x["species"], "size_tier": x["size_tier"]} for x in pets_info]
        ltm_text = f"Customer Pets: {json.dumps(pets_summary)}\nCustomer Long-Term Memory: {json.dumps(ltm)}"
        stm_text, _ = self.memory.get_short_term_context(state, strategy=self.stm_strategy)
        budget_info = self.memory.fit_to_budget(
            self.system_prompt, policy_block, ltm_text, stm_text, strategy=self.budget_strategy
        )

        messages = [
            {"role": "system", "content": f"{self.system_prompt}\n\n{policy_block}\n\n{budget_info['ltm_fitted']}"},
            {
                "role": "user",
                "content": (
                    f"Session Date/Time: {state.session_date} {state.session_time}\n"
                    f"Customer ID: {state.customer_id}\n"
                    f"Recent History:\n{budget_info['stm_fitted']}\n\n"
                    f"Current Message: {user_message}"
                ),
            },
        ]

        seen_calls: set[str] = set()
        for step in range(1, self.max_steps + 1):
            parsed: AgentStepOutput | None = None
            for attempt in range(3):
                llm_res = self.llm.chat_json(messages, temperature=self.temperature)
                self.logger.log({
                    "event_type": "llm_call",
                    "session_id": state.session_id,
                    "session_date": state.session_date,
                    "customer_id": state.customer_id,
                    "turn": state.turn_count,
                    "step": step,
                    "attempt": attempt + 1,
                    "model": llm_res["model"],
                    "prompt_tokens": llm_res["prompt_tokens"],
                    "completion_tokens": llm_res["completion_tokens"],
                    "total_tokens": llm_res["total_tokens"],
                    "latency_ms": llm_res["latency_ms"],
                    "cost_usd": llm_res["cost_usd"],
                })
                try:
                    parsed = AgentStepOutput.model_validate_json(llm_res["content"])
                    break
                except ValidationError as exc:
                    messages.append({"role": "assistant", "content": llm_res["content"]})
                    messages.append({"role": "user", "content": f"Schema validation error: {exc}. Return valid JSON only."})

            if parsed is None:
                reply = "I hit a formatting issue processing that request. Could you please rephrase with your pet name, service, and preferred date?"
                state.turns.append({"role": "assistant", "content": reply})
                self.state_store.save(state)
                return reply

            if parsed.action == "ask_confirmation":
                state.pending_confirmation = parsed.pending_action
                reply = parsed.final_response
                if not reply and isinstance(parsed.pending_action, dict):
                    pa = parsed.pending_action
                    tname = pa.get("tool_name")
                    targs = pa.get("tool_args") or {}
                    if tname == "cancel_appointment" and targs.get("booking_id"):
                        prev = self._dispatch_tool(state, "cancel_appointment", {"booking_id": targs["booking_id"], "confirmed": False})
                        reply = f"Please confirm cancelling {targs['booking_id']}: {prev.get('reason', '')} Fee: Rs. {prev.get('cancellation_fee_inr', 'N/A')} (Policy {prev.get('policy_version', 'N/A')}). Reply 'yes' to confirm."
                    elif tname == "book_appointment":
                        reply = f"Please confirm booking pet {targs.get('pet_id')} for {targs.get('service_id')} on slot {targs.get('slot_id')} (date {state.session_date}). Reply 'yes' to confirm or 'don't book' to abort."
                reply = reply or "Please confirm if you want me to proceed with this action."
                if state.pending_consent_facts:
                    pref_str = ", ".join(f"{k}={v}" for k, v in state.pending_consent_facts.items())
                    reply += f" Also, may I save your preferences ({pref_str}) for future visits?"
                state.turns.append({"role": "assistant", "content": reply})
                self.state_store.save(state)
                return reply

            if parsed.action == "respond":
                reply = parsed.final_response or "How else can I help with your pet's grooming?"
                state.turns.append({"role": "assistant", "content": reply})
                self.state_store.save(state)
                return reply

            if parsed.action == "call_tool" and parsed.tool_name:
                call_sig = f"{parsed.tool_name}:{json.dumps(parsed.tool_args, sort_keys=True)}"
                if call_sig in seen_calls:
                    observation = {"status": "LOOP_BLOCKED", "error": "Already executed this exact call; adapt plan or respond."}
                else:
                    seen_calls.add(call_sig)
                    observation = self._dispatch_tool(state, parsed.tool_name, parsed.tool_args)

                self.logger.log({
                    "event_type": "tool_call",
                    "session_id": state.session_id,
                    "session_date": state.session_date,
                    "customer_id": state.customer_id,
                    "turn": state.turn_count,
                    "step": step,
                    "tool_name": parsed.tool_name,
                    "args": parsed.tool_args,
                    "result": observation,
                })
                if isinstance(observation, dict) and observation.get("status") == "NEEDS_CONFIRMATION":
                    state.pending_confirmation = {"tool_name": parsed.tool_name, "tool_args": parsed.tool_args}
                    if parsed.tool_name == "cancel_appointment":
                        reply = (
                            f"Please confirm cancelling {parsed.tool_args.get('booking_id')}: "
                            f"{observation.get('reason', '')} Fee: Rs. {observation.get('cancellation_fee_inr', 'N/A')} "
                            f"(Policy {observation.get('policy_version', 'N/A')}). Reply 'yes' to confirm."
                        )
                    else:
                        reply = (
                            f"Please confirm {parsed.tool_name} ({json.dumps(parsed.tool_args)}) "
                            f"for session_date={state.session_date}. Reply 'yes' to confirm or 'don't book' to abort."
                        )
                    if state.pending_consent_facts:
                        pref_str = ", ".join(f"{k}={v}" for k, v in state.pending_consent_facts.items())
                        reply += f" Also, may I save your preferences ({pref_str}) for future visits?"
                    state.turns.append({"role": "assistant", "content": reply})
                    self.state_store.save(state)
                    return reply

                messages.append({"role": "assistant", "content": parsed.model_dump_json()})
                messages.append({"role": "user", "content": f"Tool Observation: {json.dumps(observation)}"})

        reply = "I reached the maximum reasoning steps without finalizing. Please clarify the specific slot or booking ID."
        state.turns.append({"role": "assistant", "content": reply})
        self.state_store.save(state)
        return reply
