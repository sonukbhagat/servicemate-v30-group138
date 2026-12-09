from src.db.seed import init_and_seed
from src.memory import MemoryManager
from src.state import StateStore
from src.tools import ToolExecutor


def test_ownership_idempotency_and_restart(tmp_path):
    db = str(tmp_path / "test.db")
    init_and_seed(db, reset=True)
    tools = ToolExecutor(db)

    bad = tools.cancel_appointment("CUST-102", "BKG-201", "2026-06-02T10:30:00", "k-bad", confirmed=True)
    assert bad["status"] == "REJECTED_OWNERSHIP"

    r1 = tools.book_appointment("CUST-104", "PET-104A", "SLT-06", "SVC-NAIL", "2026-05-20", "dup-key-1", confirmed=True)
    r2 = tools.book_appointment("CUST-104", "PET-104A", "SLT-06", "SVC-NAIL", "2026-05-20", "dup-key-1", confirmed=True)
    assert r1["status"] == "CONFIRMED"
    assert r2["booking_id"] == r1["booking_id"]
    assert r2["idempotent_replay"] is True

    store1 = StateStore(db)
    s1 = store1.load("SES-RESTART", "CUST-104", "2026-06-02")
    s1.pending_confirmation = {"tool_name": "book_appointment", "tool_args": {"pet_id": "PET-104A", "slot_id": "SLT-15", "service_id": "SVC-FULL"}}
    store1.save(s1)

    store2 = StateStore(db)
    s2 = store2.load("SES-RESTART", "CUST-104", "2026-06-02")
    assert s2.pending_confirmation["tool_args"]["slot_id"] == "SLT-15"


def test_memory_consent_update_and_forget(tmp_path):
    db = str(tmp_path / "test.db")
    init_and_seed(db, reset=True)
    mem = MemoryManager(db)

    blocked = mem.upsert_semantic_fact("CUST-101", "shampoo_pref", "oatmeal", "2026-05-20", "S1")
    assert blocked["status"] == "NEEDS_CONSENT"

    mem.set_consent("CUST-101", True)
    mem.upsert_semantic_fact("CUST-101", "shampoo_pref", "oatmeal", "2026-05-20", "S1")
    mem.upsert_semantic_fact("CUST-101", "time_pref", "morning", "2026-05-20", "S1")

    mem.upsert_semantic_fact("CUST-101", "shampoo_pref", "unscented medicated", "2026-06-02", "S2")
    facts = {f["fact_key"]: f["fact_value"] for f in mem.get_customer_memory("CUST-101")["semantic_preferences"]}
    assert facts["shampoo_pref"] == "unscented medicated"

    mem.forget_facts("CUST-101", ["shampoo_pref"])
    fresh_mem = MemoryManager(db)
    facts_after = {f["fact_key"]: f["fact_value"] for f in fresh_mem.get_customer_memory("CUST-101")["semantic_preferences"]}
    assert "shampoo_pref" not in facts_after
    assert facts_after["time_pref"] == "morning"
