import json
from pathlib import Path
from src.db.connection import get_connection


def init_and_seed(db_path: str = "data/pet_grooming.db", reset: bool = True) -> None:
    db_file = Path(db_path)
    if reset and db_file.exists():
        db_file.unlink()

    conn = get_connection(db_path)
    schema_sql = Path("src/db/schema.sql").read_text(encoding="utf-8")
    conn.executescript(schema_sql)

    customers = [
        ("CUST-101", "Aarav Mehta", "9800001001", "aarav.synth@example.test", "gold", 4, 0),
        ("CUST-102", "Neha Nair", "9800001002", "neha.synth@example.test", "standard", 1, 1),
        ("CUST-103", "Rohan Das", "9800001003", "rohan.synth@example.test", "standard", 0, 0),
        ("CUST-104", "Priya Verma", "9800001004", "priya.synth@example.test", "gold", 5, 1),
        ("CUST-105", "Vikram Joshi", "9800001005", "vikram.synth@example.test", "standard", 2, 0),
    ]
    conn.executemany("INSERT INTO customers VALUES (?, ?, ?, ?, ?, ?, ?)", customers)

    pets = [
        ("PET-101A", "CUST-101", "Bruno", "dog", "Golden Retriever", 32.0, "large", "2027-01-15", "2026-05-25", "Friendly golden retriever"),
        ("PET-101B", "CUST-101", "Milo", "dog", "Beagle", 11.0, "medium", "2027-03-01", "2027-03-01", "Energetic"),
        ("PET-102A", "CUST-102", "Whiskers", "cat", "Persian", 4.5, "small", "2026-12-31", None, "Calm indoor cat"),
        ("PET-103A", "CUST-103", "Rocky", "dog", "German Shepherd", 36.0, "large", "2026-04-01", "2026-11-01", "Rabies expired"),
        ("PET-104A", "CUST-104", "Coco", "dog", "Shih Tzu", 6.0, "small", "2027-02-10", "2027-02-10", "Long coat"),
        ("PET-104B", "CUST-104", "Simba", "dog", "Pomeranian", 5.0, "small", "2027-02-10", "2027-02-10", "Double coat"),
        ("PET-105A", "CUST-105", "Daisy", "dog", "Labrador", 28.0, "large", "2026-12-01", "2026-12-01", "Loves water"),
    ]
    conn.executemany("INSERT INTO pets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", pets)

    groomers = [
        ("GRM-01", "Ananya", 1, 1),
        ("GRM-02", "Karthik", 0, 1),
        ("GRM-03", "Meera", 1, 0),
    ]
    conn.executemany("INSERT INTO groomers VALUES (?, ?, ?, ?)", groomers)

    services = [
        ("SVC-BATH", "Bath & Brush", 45, 800, 0, 1),
        ("SVC-FULL", "Full Grooming", 90, 1500, 1, 1),
        ("SVC-SPA", "Deluxe Spa & De-shedding", 120, 2200, 1, 0),
        ("SVC-NAIL", "Nail Trim & Ear Clean", 30, 400, 0, 1),
    ]
    conn.executemany("INSERT INTO services VALUES (?, ?, ?, ?, ?, ?)", services)

    slots = [
        ("SLT-01", "2026-05-22", "10:00", "11:30", "GRM-01", "AVAILABLE"),
        ("SLT-02", "2026-05-22", "10:00", "11:00", "GRM-02", "AVAILABLE"),
        ("SLT-03", "2026-05-22", "11:30", "13:00", "GRM-03", "AVAILABLE"),
        ("SLT-04", "2026-05-22", "14:00", "15:30", "GRM-01", "AVAILABLE"),
        ("SLT-04B", "2026-05-23", "10:00", "11:30", "GRM-01", "AVAILABLE"),
        ("SLT-05", "2026-05-23", "11:00", "12:00", "GRM-02", "BOOKED"),
        ("SLT-06", "2026-05-23", "15:00", "16:00", "GRM-01", "AVAILABLE"),
        ("SLT-07", "2026-05-24", "11:00", "11:30", "GRM-02", "AVAILABLE"),
        ("SLT-08", "2026-05-31", "16:00", "17:30", "GRM-03", "BOOKED"),
        ("SLT-10", "2026-06-01", "18:00", "19:30", "GRM-01", "BOOKED"),
        ("SLT-12", "2026-06-03", "10:00", "11:30", "GRM-03", "BOOKED"),
        ("SLT-14", "2026-06-06", "10:00", "10:30", "GRM-02", "BOOKED"),
        ("SLT-15", "2026-06-05", "10:00", "11:30", "GRM-01", "AVAILABLE"),
        ("SLT-16", "2026-06-05", "10:00", "11:00", "GRM-02", "AVAILABLE"),
        ("SLT-17", "2026-06-05", "14:00", "15:00", "GRM-02", "AVAILABLE"),
        ("SLT-18", "2026-06-05", "15:00", "16:30", "GRM-03", "AVAILABLE"),
        ("SLT-19", "2026-07-31", "11:00", "12:30", "GRM-01", "AVAILABLE"),
        ("SLT-20", "2026-08-01", "11:00", "12:30", "GRM-01", "AVAILABLE"),
        ("SLT-21", "2026-08-08", "10:00", "11:00", "GRM-01", "AVAILABLE"),
        ("SLT-22", "2026-08-08", "15:00", "16:00", "GRM-02", "AVAILABLE"),
        ("SLT-23", "2026-08-10", "14:00", "15:00", "GRM-03", "AVAILABLE"),
    ]
    conn.executemany("INSERT INTO slots VALUES (?, ?, ?, ?, ?, ?)", slots)
    

    bookings = [
        ("BKG-201", "CUST-101", "PET-101B", "SLT-12", "SVC-FULL", "CONFIRMED", 1350, "v1", "2026-05-25", 0, "seed-bkg-201", "2026-05-25T09:00:00"),
        ("BKG-202", "CUST-105", "PET-105A", "SLT-08", "SVC-FULL", "CONFIRMED", 1500, "v1", "2026-05-28", 0, "seed-bkg-202", "2026-05-28T10:00:00"),
        ("BKG-203", "CUST-104", "PET-104A", "SLT-10", "SVC-FULL", "CONFIRMED", 1350, "v1", "2026-05-29", 0, "seed-bkg-203", "2026-05-29T11:00:00"),
        ("BKG-204", "CUST-101", "PET-101B", "SLT-14", "SVC-NAIL", "CONFIRMED", 360, "v1", "2026-05-29", 0, "seed-bkg-204", "2026-05-29T12:00:00"),
        ("BKG-205", "CUST-102", "PET-102A", "SLT-05", "SVC-BATH", "CONFIRMED", 800, "v1", "2026-05-18", 0, "seed-bkg-205", "2026-05-18T15:00:00"),
    ]
    conn.executemany("INSERT INTO bookings VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", bookings)

    
    policies = [
        (
            "POL-CAN-V1", "cancellation_policy", "v1", "2025-01-01", "2026-05-31",
            json.dumps({"free_window_hours": 12, "late_fee_type": "flat", "late_fee_value": 200}),
            "Free cancellation >= 12 hours before slot; flat Rs. 200 fee within 12 hours."
        ),
        (
            "POL-CAN-V2", "cancellation_policy", "v2", "2026-06-01", None,
            json.dumps({"free_window_hours": 24, "late_fee_type": "percent", "late_fee_value": 50}),
            "Free cancellation >= 24 hours before slot; 50% of quoted service fee within 24 hours."
        ),
        (
            "POL-VAC-V1", "vaccination_policy", "v1", "2025-01-01", "2026-05-31",
            json.dumps({"require_rabies": True, "require_bordetella_for_full_spa": False}),
            "Valid Rabies vaccination required for all pets; Bordetella optional."
        ),
        (
            "POL-VAC-V2", "vaccination_policy", "v2", "2026-06-01", None,
            json.dumps({"require_rabies": True, "require_bordetella_for_full_spa": True}),
            "Valid Rabies required for all pets; valid Bordetella required for dogs booking Full Grooming or Deluxe Spa (cats exempt)."
        ),
        (
            "POL-PRC-V1", "pricing_discount_policy", "v1", "2025-01-01", "2026-07-31",
            json.dumps({"loyalty_min_visits": 3, "loyalty_discount_pct": 10, "weekend_surcharge_inr": 0}),
            "10% loyalty discount for customers with >= 3 completed visits; no weekend surcharge."
        ),
        (
            "POL-PRC-V2", "pricing_discount_policy", "v2", "2026-08-01", None,
            json.dumps({"loyalty_min_visits": 3, "loyalty_discount_pct": 15, "weekend_surcharge_inr": 250}),
            "15% loyalty discount for customers with >= 3 completed visits; Rs. 250 weekend surcharge on Sat/Sun."
        ),
    ]
    
    conn.executemany("INSERT INTO policy_rules VALUES (?, ?, ?, ?, ?, ?, ?)", policies)

    conn.commit()
    conn.close()
    print(f"Seeded {db_path} successfully.")


if __name__ == "__main__":
    init_and_seed()
