from src.db.seed import init_and_seed
from src.policy_engine import PolicyEngine


def test_v30_cancellation_boundary(tmp_path):
    db = str(tmp_path / "test.db")
    init_and_seed(db, reset=True)
    pe = PolicyEngine(db)

    r_v1 = pe.evaluate_cancellation_fee("2026-05-31T09:00:00", "2026-05-31", "16:00", 1500)
    assert r_v1["policy_version"] == "v1"
    assert r_v1["cancellation_fee_inr"] == 200

    
    r_v2 = pe.evaluate_cancellation_fee("2026-06-01T09:00:00", "2026-06-01", "18:00", 1350)
    assert r_v2["policy_version"] == "v2"
    assert r_v2["cancellation_fee_inr"] == 675

    r_cross = pe.evaluate_cancellation_fee("2026-06-02T16:00:00", "2026-06-03", "10:00", 1350)
    assert r_cross["policy_version"] == "v2"
    assert r_cross["cancellation_fee_inr"] == 675


def test_v30_pricing_boundary(tmp_path):
    db = str(tmp_path / "test.db")
    init_and_seed(db, reset=True)
    pe = PolicyEngine(db)

   
    p_v1 = pe.calculate_price("2026-07-31", "2026-08-01", 1500, completed_visits=5)
    assert p_v1["policy_version"] == "v1"
    assert p_v1["final_price_inr"] == 1350

    p_v2 = pe.calculate_price("2026-08-01", "2026-08-01", 1500, completed_visits=5)
    assert p_v2["policy_version"] == "v2"
    assert p_v2["final_price_inr"] == 1525
