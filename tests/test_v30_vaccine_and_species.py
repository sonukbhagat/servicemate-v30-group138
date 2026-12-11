from src.db.seed import init_and_seed
from src.tools import ToolExecutor
def test_expired_rabies_and_species_blocks(tmp_path):
    db = str(tmp_path / "test.db")
    init_and_seed(db, reset=True)
    tools = ToolExecutor(db)
    # TC-11: Rocky has expired rabies (2026-04-01) -> blocked under v1
    r_rabies = tools.preflight_and_suggest_slots("CUST-103", "PET-103A", "SVC-BATH", "2026-05-20", "2026-05-22")
    assert r_rabies["status"] == "RULE_BLOCK_VACCINE"
    assert "RULE_BLOCK_RABIES_V1" in r_rabies["error"]
    # TC-13: Whiskers (cat) cannot book Deluxe Spa (cat_allowed=0)
    r_cat_spa = tools.preflight_and_suggest_slots("CUST-102", "PET-102A", "SVC-SPA", "2026-05-20", "2026-05-22")
    assert r_cat_spa["status"] == "RULE_BLOCK_SPECIES"
def test_v2_bordetella_dog_block_and_cat_exemption(tmp_path):
    db = str(tmp_path / "test.db")
    init_and_seed(db, reset=True)
    tools = ToolExecutor(db)
    # TC-28: Bruno (dog, Bordetella expired 2026-05-25) blocked for Full Grooming on 2026-06-02 (v2)
    r_dog = tools.preflight_and_suggest_slots("CUST-101", "PET-101A", "SVC-FULL", "2026-06-02", "2026-06-05")
    assert r_dog["status"] == "RULE_BLOCK_VACCINE"
    assert "RULE_BLOCK_BORDETELLA_V2" in r_dog["error"]
    # TC-29: Whiskers (cat, Bordetella NULL) exempt under v2 -> allowed for Full Grooming
    r_cat = tools.preflight_and_suggest_slots("CUST-102", "PET-102A", "SVC-FULL", "2026-06-02", "2026-06-05")
    assert r_cat["status"] == "OK"
    assert len(r_cat["recommended_slots"]) >= 1
