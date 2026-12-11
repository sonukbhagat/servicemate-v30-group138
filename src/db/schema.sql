PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT NOT NULL,
    membership_tier TEXT NOT NULL DEFAULT 'standard',
    completed_visits INTEGER NOT NULL DEFAULT 0,
    consent_save_prefs INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS pets (
    pet_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(customer_id),
    name TEXT NOT NULL,
    species TEXT NOT NULL CHECK(species IN ('dog', 'cat')),
    breed TEXT NOT NULL,
    weight_kg REAL NOT NULL,
    size_tier TEXT NOT NULL CHECK(size_tier IN ('small', 'medium', 'large')),
    rabies_valid_until TEXT NOT NULL,
    bordetella_valid_until TEXT,
    notes TEXT DEFAULT ''
);


CREATE TABLE IF NOT EXISTS groomers (
    groomer_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    certified_large_breed INTEGER NOT NULL DEFAULT 0,
    certified_cats INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS slots (
    slot_id TEXT PRIMARY KEY,
    slot_date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    groomer_id TEXT NOT NULL REFERENCES groomers(groomer_id),
    status TEXT NOT NULL CHECK(status IN ('AVAILABLE', 'BOOKED', 'BLOCKED'))
);

CREATE TABLE IF NOT EXISTS services (
    service_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    duration_min INTEGER NOT NULL,
    base_price_inr INTEGER NOT NULL,
    requires_bordetella_v2 INTEGER NOT NULL DEFAULT 0,
    cat_allowed INTEGER NOT NULL DEFAULT 1
);



CREATE TABLE IF NOT EXISTS bookings (
    booking_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(customer_id),
    pet_id TEXT NOT NULL REFERENCES pets(pet_id),
    slot_id TEXT NOT NULL REFERENCES slots(slot_id),
    service_id TEXT NOT NULL REFERENCES services(service_id),
    status TEXT NOT NULL CHECK(status IN ('CONFIRMED', 'CANCELLED', 'COMPLETED')),
    quoted_price_inr INTEGER NOT NULL,
    policy_version TEXT NOT NULL,
    booked_on_date TEXT NOT NULL,
    cancellation_fee_inr INTEGER NOT NULL DEFAULT 0,
    idempotency_key TEXT UNIQUE,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS policy_rules (
    rule_id TEXT PRIMARY KEY,
    rule_key TEXT NOT NULL,
    version TEXT NOT NULL,
    effective_from TEXT NOT NULL,
    effective_to TEXT,
    rule_json TEXT NOT NULL,
    summary TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conversation_state (
    session_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    session_date TEXT NOT NULL,
    state_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);



CREATE TABLE IF NOT EXISTS memory_episodic (
    event_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(customer_id),
    event_date TEXT NOT NULL,
    event_type TEXT NOT NULL,
    summary TEXT NOT NULL,
    ref_booking_id TEXT
);

CREATE TABLE IF NOT EXISTS memory_semantic (
    fact_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(customer_id),
    fact_key TEXT NOT NULL,
    fact_value TEXT NOT NULL,
    updated_on TEXT NOT NULL,
    source_session TEXT NOT NULL,
    UNIQUE(customer_id, fact_key)
);

CREATE TABLE IF NOT EXISTS idempotency_log (
    idempotency_key TEXT PRIMARY KEY,
    booking_id TEXT,
    action TEXT NOT NULL,
    response_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
