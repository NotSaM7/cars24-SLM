"""Refresh public Cars24 inspection findings with python -m data.inspection_reports."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from data.listing_features import FLIGHT_PAYLOAD
from data.scrape_cars24 import fetch_url
from data.seed_inventory import DB_PATH


def extract_condition(html):
    payload = "".join(json.loads(chunk[1]) for chunk in FLIGHT_PAYLOAD.finditer(html))
    _, marker, content = payload.partition('"carCondition":')
    if not marker:
        return None
    return json.JSONDecoder().raw_decode(content.lstrip())[0]


def snapshot(condition):
    if not isinstance(condition, dict):
        return None
    categories = condition.get("categories") or []
    checks = condition.get("checkpoints") or []
    required = {"Engine & Transmission", "Steering, Suspension & Brakes", "Exteriors",
                "Air-conditioning", "Electricals & Interior", "tyresLife"}
    if not checks or not required.issubset(c["key"] for c in categories):
        return None
    if any(c.get("status") not in {"OK", "ERROR", "WARN"} for c in categories + checks):
        return None
    findings = []
    for check in checks:
        if check["status"] != "ERROR":
            continue
        details = [info["label"] for info in check.get("infos") or []
                   if isinstance(info, dict) and info.get("label")]
        label = check.get("label") or check["category"]
        findings.append(f"{label}: {', '.join(details)}" if details else label)
    flags = [c["label"] if c.get("label") else c["key"] for c in categories if c["status"] != "OK"]
    if any(c["status"] == "WARN" for c in checks) and not flags:
        flags.append("Inspection warning")
    return {
        "findings": findings,
        "flags": flags,
        "repainted": condition.get("repainted"),
        "minimum_tyre_life_km": condition.get("minTyreLifeKm"),
    }


def fetch_report(row):
    car_id, url = row
    html = fetch_url(url)
    if not html:
        return car_id, None
    try:
        return car_id, snapshot(extract_condition(html))
    except (ValueError, KeyError, TypeError):
        return car_id, None


def refresh():
    with closing(sqlite3.connect(DB_PATH)) as db:
        rows = db.execute("SELECT car_id, cars24_url FROM cars ORDER BY car_id").fetchall()
    with ThreadPoolExecutor(5) as pool:
        reports = {key: report for key, report in pool.map(fetch_report, rows) if report}
    if not reports:
        raise RuntimeError("No inspection reports retrieved")
    output = Path(DB_PATH).with_name("inspection_reports.json")
    temporary = output.with_suffix(".tmp")
    temporary.write_text(json.dumps(reports, indent=2, ensure_ascii=False), encoding="utf8")
    temporary.replace(output)
    print(f"Saved {len(reports)} of {len(rows)} inspection reports.")


if __name__ == "__main__":
    refresh()
