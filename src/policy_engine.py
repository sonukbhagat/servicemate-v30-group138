import json
from datetime import date, datetime
from typing import Any
from src.db.connection import get_connection


class PolicyEngine:
    """Loads and enforces date-versioned business policies strictly for session_date."""

    def __init__(self, db_path: str = "data/pet_grooming.db"):
        self.db_path = db_path

    def get_active_rules(self, session_date: str) -> dict[str, dict[str, Any]]:
        conn = get_connection(self.db_path)
        rows = conn.execute(
            """
            SELECT rule_key, version, effective_from, effective_to, rule_json, summary
            FROM policy_rules
            WHERE effective_from <= ?
              AND (effective_to IS NULL OR effective_to >= ?)
            ORDER BY rule_key, effective_from DESC
            """,
            (session_date, session_date),
        ).fetchall()
        conn.close()

        active: dict[str, dict[str, Any]] = {}
        for row in rows:
            if row["rule_key"] not in active:
                active[row["rule_key"]] = {
                    "version": row["version"],
                    "effective_from": row["effective_from"],
                    "effective_to": row["effective_to"],
                    "params": json.loads(row["rule_json"]),
                    "summary": row["summary"],
                }
        return active

    def format_policy_prompt_block(self, session_date: str) -> str:
        rules = self.get_active_rules(session_date)
        lines = [f"Active Policies for session_date={session_date}:"]
        for key, info in rules.items():
            lines.append(f"- {key} ({info['version']}, effective {info['effective_from']}): {info['summary']}")
        return "\n".join(lines)

    def evaluate_cancellation_fee(
        self, session_datetime: str, slot_date: str, slot_start_time: str, quoted_price_inr: int
    ) -> dict[str, Any]:
        session_dt = datetime.fromisoformat(session_datetime)
        session_date = session_dt.date().isoformat()
        slot_dt = datetime.fromisoformat(f"{slot_date}T{slot_start_time}:00")
        hours_before = (slot_dt - session_dt).total_seconds() / 3600.0

        policy = self.get_active_rules(session_date)["cancellation_policy"]
        params = policy["params"]

        if hours_before >= params["free_window_hours"]:
            fee = 0
            reason = f"Cancelled {hours_before:.1f}h before slot (>= {params['free_window_hours']}h free window)."
        elif params["late_fee_type"] == "flat":
            fee = int(params["late_fee_value"])
            reason = f"Cancelled {hours_before:.1f}h before slot (< {params['free_window_hours']}h); flat Rs. {fee} fee ({policy['version']})."
        else:
            fee = int(round(quoted_price_inr * (params["late_fee_value"] / 100.0)))
            reason = f"Cancelled {hours_before:.1f}h before slot (< {params['free_window_hours']}h); {params['late_fee_value']}% fee = Rs. {fee} ({policy['version']})."

        return {
            "policy_version": policy["version"],
            "hours_before_slot": round(hours_before, 2),
            "cancellation_fee_inr": fee,
            "reason": reason,
        }

    def check_vaccination_eligibility(
        self, session_date: str, appointment_date: str, pet: dict[str, Any], service: dict[str, Any]
    ) -> tuple[bool, str, str]:
        policy = self.get_active_rules(session_date)["vaccination_policy"]
        params = policy["params"]
        ver = policy["version"]

        if params["require_rabies"]:
            if not pet.get("rabies_valid_until") or pet["rabies_valid_until"] < appointment_date:
                return (
                    False,
                    f"RULE_BLOCK_RABIES_{ver.upper()}: Rabies vaccination expired ({pet.get('rabies_valid_until')}) before appointment date {appointment_date}.",
                    ver,
                )

        if (
            params["require_bordetella_for_full_spa"]
            and pet["species"] == "dog"
            and bool(service["requires_bordetella_v2"])
        ):
            bord = pet.get("bordetella_valid_until")
            if not bord or bord < appointment_date:
                return (
                    False,
                    f"RULE_BLOCK_BORDETELLA_{ver.upper()}: Under policy {ver} (effective {policy['effective_from']}), valid Bordetella vaccination is required for dogs booking {service['name']}. Current expiry: {bord}. You may book Bath & Brush or update vaccination proof.",
                    ver,
                )

        return True, f"Vaccination eligible under {ver}.", ver

    def calculate_price(
        self, session_date: str, slot_date: str, base_price_inr: int, completed_visits: int
    ) -> dict[str, Any]:
        policy = self.get_active_rules(session_date)["pricing_discount_policy"]
        params = policy["params"]

        discount_pct = params["loyalty_discount_pct"] if completed_visits >= params["loyalty_min_visits"] else 0
        discounted = int(round(base_price_inr * (1.0 - discount_pct / 100.0)))

        is_weekend = date.fromisoformat(slot_date).weekday() >= 5
        surcharge = int(params["weekend_surcharge_inr"]) if is_weekend else 0
        final_price = discounted + surcharge

        return {
            "policy_version": policy["version"],
            "base_price_inr": base_price_inr,
            "loyalty_discount_pct": discount_pct,
            "weekend_surcharge_inr": surcharge,
            "is_weekend_slot": is_weekend,
            "final_price_inr": final_price,
        }
