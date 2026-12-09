import json
import uuid
from datetime import datetime, timezone
from typing import Any
from src.db.connection import get_connection
from src.policy_engine import PolicyEngine
from src.memory import MemoryManager


class ToolExecutor:
    def __init__(self, db_path: str = "data/pet_grooming.db"):
        self.db_path = db_path
        self.policy = PolicyEngine(db_path)
        self.memory = MemoryManager(db_path)

    def get_customer_pets(self, customer_id: str) -> dict[str, Any]:
        conn = get_connection(self.db_path)
        rows = [dict(r) for r in conn.execute("SELECT * FROM pets WHERE customer_id = ?", (customer_id,)).fetchall()]
        conn.close()
        return {"status": "OK", "pets": rows}

    def get_customer_bookings(self, customer_id: str) -> dict[str, Any]:
        conn = get_connection(self.db_path)
        rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT b.*, p.name AS pet_name, s.slot_date, s.start_time, g.name AS groomer_name, sv.name AS service_name
                FROM bookings b
                JOIN pets p ON b.pet_id = p.pet_id
                JOIN slots s ON b.slot_id = s.slot_id
                JOIN groomers g ON s.groomer_id = g.groomer_id
                JOIN services sv ON b.service_id = sv.service_id
                WHERE b.customer_id = ?
                ORDER BY s.slot_date, s.start_time
                """,
                (customer_id,),
            ).fetchall()
        ]
        conn.close()
        return {"status": "OK", "bookings": rows}

    def get_policy_rules(self, session_date: str) -> dict[str, Any]:
        return {"status": "OK", "session_date": session_date, "rules": self.policy.get_active_rules(session_date)}

    def preflight_and_suggest_slots(
        self,
        customer_id: str,
        pet_id: str,
        service_id: str,
        session_date: str,
        preferred_date: str | None = None,
        preferred_groomer_name: str | None = None,
    ) -> dict[str, Any]:
        conn = get_connection(self.db_path)
        pet = conn.execute("SELECT * FROM pets WHERE pet_id = ? AND customer_id = ?", (pet_id, customer_id)).fetchone()
        if not pet:
            conn.close()
            return {"status": "REJECTED_OWNERSHIP", "error": "Pet not found for this customer."}
        pet_d = dict(pet)

        svc = conn.execute("SELECT * FROM services WHERE service_id = ?", (service_id,)).fetchone()
        if not svc:
            conn.close()
            return {"status": "ERROR", "error": f"Unknown service_id: {service_id}"}
        svc_d = dict(svc)

        if pet_d["species"] == "cat" and not svc_d["cat_allowed"]:
            conn.close()
            return {
                "status": "RULE_BLOCK_SPECIES",
                "error": f"{svc_d['name']} is not available for cats. Eligible services: SVC-BATH, SVC-FULL, SVC-NAIL.",
            }

        target_date = preferred_date or session_date
        ok, vac_msg, vac_ver = self.policy.check_vaccination_eligibility(session_date, target_date, pet_d, svc_d)
        if not ok:
            conn.close()
            return {"status": "RULE_BLOCK_VACCINE", "policy_version": vac_ver, "error": vac_msg}

        cust = conn.execute("SELECT completed_visits FROM customers WHERE customer_id = ?", (customer_id,)).fetchone()
        visits = cust["completed_visits"]

        query = """
            SELECT s.*, g.name AS groomer_name, g.certified_large_breed, g.certified_cats
            FROM slots s JOIN groomers g ON s.groomer_id = g.groomer_id
            WHERE s.status = 'AVAILABLE' AND s.slot_date >= ?
        """
        params: list[Any] = [session_date]
        if preferred_date:
            query += " AND s.slot_date = ?"
            params.append(preferred_date)

        raw_slots = [dict(r) for r in conn.execute(query, params).fetchall()]
        conn.close()

        warning = None
        eligible = []
        for s in raw_slots:
            if pet_d["size_tier"] == "large" and not s["certified_large_breed"]:
                if preferred_groomer_name and s["groomer_name"].lower() == preferred_groomer_name.lower():
                    warning = f"{s['groomer_name']} is not certified for large-breed dogs ({pet_d['weight_kg']} kg)."
                continue
            if pet_d["species"] == "cat" and not s["certified_cats"]:
                if preferred_groomer_name and s["groomer_name"].lower() == preferred_groomer_name.lower():
                    warning = f"{s['groomer_name']} is not certified for cats."
                continue
            quote = self.policy.calculate_price(session_date, s["slot_date"], svc_d["base_price_inr"], visits)
            s["quote"] = quote
            eligible.append(s)

        mem = self.memory.get_customer_memory(customer_id)
        time_pref = next((f["fact_value"].lower() for f in mem["semantic_preferences"] if f["fact_key"] == "time_pref"), "")

        def rank_key(slot: dict[str, Any]) -> tuple[int, str, str]:
            hour = int(slot["start_time"].split(":")[0])
            pref_match = 0
            if "afternoon" in time_pref and hour >= 12:
                pref_match = -1
            elif "morning" in time_pref and hour < 12:
                pref_match = -1
            return (pref_match, slot["slot_date"], slot["start_time"])

        eligible.sort(key=rank_key)
        return {
            "status": "OK",
            "warning": warning,
            "recommended_slots": eligible[:3],
            "applied_time_pref": time_pref or None,
        }

    def book_appointment(
        self,
        customer_id: str,
        pet_id: str,
        slot_id: str,
        service_id: str,
        session_date: str,
        idempotency_key: str,
        confirmed: bool = False,
    ) -> dict[str, Any]:
        if not confirmed:
            return {"status": "NEEDS_CONFIRMATION", "error": "Explicit customer confirmation required before booking."}

        conn = get_connection(self.db_path)
        dup = conn.execute("SELECT response_json FROM idempotency_log WHERE idempotency_key = ?", (idempotency_key,)).fetchone()
        if dup:
            conn.close()
            res = json.loads(dup["response_json"])
            res["idempotent_replay"] = True
            return res

        pet = conn.execute("SELECT * FROM pets WHERE pet_id = ? AND customer_id = ?", (pet_id, customer_id)).fetchone()
        if not pet:
            conn.close()
            return {"status": "REJECTED_OWNERSHIP", "error": "Pet does not belong to current customer."}

        slot = conn.execute(
            "SELECT s.*, g.name AS groomer_name, g.certified_large_breed, g.certified_cats FROM slots s JOIN groomers g ON s.groomer_id = g.groomer_id WHERE s.slot_id = ?",
            (slot_id,),
        ).fetchone()
        if not slot or slot["status"] != "AVAILABLE":
            conn.close()
            return {"status": "SLOT_UNAVAILABLE", "error": f"Slot {slot_id} is unavailable or already booked."}

        svc = conn.execute("SELECT * FROM services WHERE service_id = ?", (service_id,)).fetchone()
        if not svc:
            conn.close()
            return {"status": "ERROR", "error": "Invalid service_id."}

        pet_d, slot_d, svc_d = dict(pet), dict(slot), dict(svc)

        if pet_d["species"] == "cat" and not svc_d["cat_allowed"]:
            conn.close()
            return {"status": "RULE_BLOCK_SPECIES", "error": f"{svc_d['name']} is not available for cats."}
        if pet_d["size_tier"] == "large" and not slot_d["certified_large_breed"]:
            conn.close()
            return {"status": "RULE_BLOCK_GROOMER", "error": f"{slot_d['groomer_name']} is not certified for large dogs."}
        if pet_d["species"] == "cat" and not slot_d["certified_cats"]:
            conn.close()
            return {"status": "RULE_BLOCK_GROOMER", "error": f"{slot_d['groomer_name']} is not certified for cats."}

        ok, vac_msg, _ = self.policy.check_vaccination_eligibility(session_date, slot_d["slot_date"], pet_d, svc_d)
        if not ok:
            conn.close()
            return {"status": "RULE_BLOCK_VACCINE", "error": vac_msg}

        cust = conn.execute("SELECT completed_visits FROM customers WHERE customer_id = ?", (customer_id,)).fetchone()
        quote = self.policy.calculate_price(session_date, slot_d["slot_date"], svc_d["base_price_inr"], cust["completed_visits"])

        booking_id = f"BKG-{uuid.uuid4().hex[:6].upper()}"
        now_iso = datetime.now(timezone.utc).isoformat()
        response = {
            "status": "CONFIRMED",
            "booking_id": booking_id,
            "pet_id": pet_id,
            "slot_id": slot_id,
            "service_id": service_id,
            "quoted_price_inr": quote["final_price_inr"],
            "policy_version": quote["policy_version"],
            "idempotent_replay": False,
        }

        try:
            conn.execute("UPDATE slots SET status = 'BOOKED' WHERE slot_id = ?", (slot_id,))
            conn.execute(
                "INSERT INTO bookings VALUES (?, ?, ?, ?, ?, 'CONFIRMED', ?, ?, ?, 0, ?, ?)",
                (
                    booking_id, customer_id, pet_id, slot_id, service_id,
                    quote["final_price_inr"], quote["policy_version"], session_date, idempotency_key, now_iso,
                ),
            )
            conn.execute(
                "INSERT INTO idempotency_log VALUES (?, ?, 'book_appointment', ?, ?)",
                (idempotency_key, booking_id, json.dumps(response), now_iso),
            )
            conn.commit()
        finally:
            conn.close()

        self.memory.add_episodic_event(
            customer_id, session_date, "BOOKING_CREATED",
            f"Booked {pet_d['name']} for {svc_d['name']} on {slot_d['slot_date']} {slot_d['start_time']} (Rs. {quote['final_price_inr']}).",
            booking_id,
        )
        return response

    def cancel_appointment(
        self,
        customer_id: str,
        booking_id: str,
        session_datetime: str,
        idempotency_key: str,
        confirmed: bool = False,
    ) -> dict[str, Any]:
        conn = get_connection(self.db_path)
        dup = conn.execute("SELECT response_json FROM idempotency_log WHERE idempotency_key = ?", (idempotency_key,)).fetchone()
        if dup:
            conn.close()
            res = json.loads(dup["response_json"])
            res["idempotent_replay"] = True
            return res

        bkg = conn.execute(
            """
            SELECT b.*, s.slot_date, s.start_time FROM bookings b
            JOIN slots s ON b.slot_id = s.slot_id
            WHERE b.booking_id = ?
            """,
            (booking_id,),
        ).fetchone()
        if not bkg:
            conn.close()
            return {"status": "NOT_FOUND", "error": f"Booking {booking_id} does not exist."}
        if bkg["customer_id"] != customer_id:
            conn.close()
            return {"status": "REJECTED_OWNERSHIP", "error": "Access denied: booking belongs to another customer."}
        if bkg["status"] == "CANCELLED":
            conn.close()
            return {"status": "ALREADY_CANCELLED", "booking_id": booking_id}

        fee_info = self.policy.evaluate_cancellation_fee(
            session_datetime, bkg["slot_date"], bkg["start_time"], bkg["quoted_price_inr"]
        )
        if not confirmed:
            conn.close()
            return {"status": "NEEDS_CONFIRMATION", "booking_id": booking_id, **fee_info}

        now_iso = datetime.now(timezone.utc).isoformat()
        response = {"status": "CANCELLED", "booking_id": booking_id, **fee_info, "idempotent_replay": False}
        try:
            conn.execute(
                "UPDATE bookings SET status = 'CANCELLED', cancellation_fee_inr = ? WHERE booking_id = ?",
                (fee_info["cancellation_fee_inr"], booking_id),
            )
            conn.execute("UPDATE slots SET status = 'AVAILABLE' WHERE slot_id = ?", (bkg["slot_id"],))
            conn.execute(
                "INSERT INTO idempotency_log VALUES (?, ?, 'cancel_appointment', ?, ?)",
                (idempotency_key, booking_id, json.dumps(response), now_iso),
            )
            conn.commit()
        finally:
            conn.close()
        return response

    def reschedule_appointment(
        self,
        customer_id: str,
        booking_id: str,
        new_slot_id: str,
        session_date: str,
        idempotency_key: str,
        confirmed: bool = False,
    ) -> dict[str, Any]:
        if not confirmed:
            return {"status": "NEEDS_CONFIRMATION", "error": "Explicit customer confirmation required before rescheduling."}
        conn = get_connection(self.db_path)
        bkg = conn.execute("SELECT * FROM bookings WHERE booking_id = ?", (booking_id,)).fetchone()
        if not bkg or bkg["customer_id"] != customer_id:
            conn.close()
            return {"status": "REJECTED_OWNERSHIP", "error": "Booking not found for this customer."}
        new_slot = conn.execute("SELECT * FROM slots WHERE slot_id = ? AND status = 'AVAILABLE'", (new_slot_id,)).fetchone()
        if not new_slot:
            conn.close()
            return {"status": "SLOT_UNAVAILABLE", "error": f"Slot {new_slot_id} is not available."}

        old_slot_id = bkg["slot_id"]
        try:
            conn.execute("UPDATE slots SET status = 'AVAILABLE' WHERE slot_id = ?", (old_slot_id,))
            conn.execute("UPDATE slots SET status = 'BOOKED' WHERE slot_id = ?", (new_slot_id,))
            conn.execute("UPDATE bookings SET slot_id = ? WHERE booking_id = ?", (new_slot_id, booking_id))
            conn.commit()
        finally:
            conn.close()
        return {"status": "RESCHEDULED", "booking_id": booking_id, "old_slot_id": old_slot_id, "new_slot_id": new_slot_id}
