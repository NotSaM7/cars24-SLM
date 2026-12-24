"""
Seed script to populate inventory.db with real Cars24 vehicle listings.
Loads verified real-world vehicle data from real_cars24_listings.json.
"""

import os
import json
import sqlite3
from contextlib import closing

DB_PATH = os.path.join(os.path.dirname(__file__), "inventory.db")
JSON_PATH = os.path.join(os.path.dirname(__file__), "real_cars24_listings.json")


def write_inventory(cars, db_file, *, reset: bool) -> int:
    with closing(sqlite3.connect(db_file)) as conn, conn:
        conn.execute("BEGIN")
        cursor = conn.cursor()

        if reset:
            cursor.execute("DROP TABLE IF EXISTS cars")

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS cars (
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

        insert = "INSERT" if reset else "INSERT OR REPLACE"
        insert_sql = f"""
        {insert} INTO cars (
            car_id, title, reg_year, fuel_type, transmission, body_type,
            km_driven, price_inr, city, rto_code, image_url, cars24_url, make, model,
            tyre_life_pct, engine_health, scratches, non_accidental_cert, liquidity_tier,
            features
        ) VALUES (
            :car_id, :title, :reg_year, :fuel_type, :transmission, :body_type,
            :km_driven, :price_inr, :city, :rto_code, :image_url, :cars24_url, :make, :model,
            :tyre_life_pct, :engine_health, :scratches, :non_accidental_cert, :liquidity_tier,
            :features
        )
        """

        cursor.executemany(insert_sql, cars)
        count = cursor.execute("SELECT COUNT(*) FROM cars").fetchone()[0]
        return count


def init_db(json_file: str = JSON_PATH, db_file: str = DB_PATH):
    """Initializes inventory.db from the real scraped Cars24 dataset."""
    if not os.path.exists(json_file):
        raise FileNotFoundError(
            f"Real listings dataset not found at {json_file}. "
            "Please run 'python data/scrape_cars24.py' to generate real data."
        )

    with open(json_file, "r", encoding="utf-8") as f:
        real_cars = json.load(f)

    count = write_inventory(real_cars, db_file, reset=True)
    print(f"Successfully seeded SQLite database with {count} real Cars24 listings at {db_file}")
    return count


if __name__ == "__main__":
    init_db()
