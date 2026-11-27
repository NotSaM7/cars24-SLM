"""
Pytest configuration and fixtures.
Ensures tests run against an isolated baseline SQLite database
so that real scraped listings in data/inventory.db do not affect unit test determinism.
"""

import os
import sqlite3
import pytest
from tests.test_fixtures import MOCK_TEST_FIXTURES
import app.services.search
import app.main


@pytest.fixture(scope="session", autouse=True)
def setup_test_database(tmp_path_factory):
    temp_dir = tmp_path_factory.mktemp("test_db")
    test_db_path = str(temp_dir / "test_inventory.db")

    conn = sqlite3.connect(test_db_path)
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE cars (
        car_id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        reg_year INTEGER NOT NULL,
        fuel_type TEXT NOT NULL,
        transmission TEXT NOT NULL,
        body_type TEXT NOT NULL,
        km_driven INTEGER NOT NULL,
        price_inr INTEGER NOT NULL,
        city TEXT NOT NULL,
        rto_code TEXT NOT NULL,
        image_url TEXT NOT NULL,
        cars24_url TEXT NOT NULL,
        make TEXT NOT NULL,
        model TEXT NOT NULL,
        tyre_life_pct INTEGER NOT NULL,
        engine_health TEXT NOT NULL,
        scratches INTEGER NOT NULL,
        non_accidental_cert INTEGER NOT NULL,
        liquidity_tier TEXT NOT NULL,
        features TEXT NOT NULL
    )
    """)
    cursor.executemany("""
    INSERT INTO cars (
        car_id, title, reg_year, fuel_type, transmission, body_type,
        km_driven, price_inr, city, rto_code, image_url, cars24_url, make, model,
        tyre_life_pct, engine_health, scratches, non_accidental_cert, liquidity_tier,
        features
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, MOCK_TEST_FIXTURES)
    conn.commit()
    conn.close()

    # Monkey-patch default DB paths to use isolated test DB
    orig_search_db = app.services.search.DEFAULT_DB_PATH
    orig_main_db = app.main.DEFAULT_DB_PATH

    app.services.search.DEFAULT_DB_PATH = test_db_path
    app.main.DEFAULT_DB_PATH = test_db_path

    yield test_db_path

    # Restore original paths
    app.services.search.DEFAULT_DB_PATH = orig_search_db
    app.main.DEFAULT_DB_PATH = orig_main_db
