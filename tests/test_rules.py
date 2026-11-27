"""
Unit tests for Delhi-NCR regulatory rules and vehicle validity checks.
"""

import pytest
from app.core.rules import is_ncr_region, evaluate_vehicle_validity

def test_ncr_boundary_detection():
    # NCR core cities
    assert is_ncr_region("Delhi") is True
    assert is_ncr_region("Noida") is True
    assert is_ncr_region("Gurgaon") is True
    assert is_ncr_region("Gurugram") is True
    assert is_ncr_region("Faridabad") is True
    assert is_ncr_region("Ghaziabad") is True
    assert is_ncr_region("Alwar") is True

    # Non-NCR cities
    assert is_ncr_region("Jaipur") is False
    assert is_ncr_region("Lucknow") is False
    assert is_ncr_region("Chandigarh") is False
    assert is_ncr_region("Mumbai") is False
    assert is_ncr_region("Bengaluru") is False

def test_delhi_petrol_validity():
    # A 2019 Petrol car in Delhi (tested in 2026 = 7 years old, 8 years left)
    result = evaluate_vehicle_validity(
        reg_year=2019,
        fuel_type="Petrol",
        buyer_location="Delhi",
        intended_tenure_years=2
    )
    assert result["is_eligible"] is True
    assert result["remaining_years"] >= 5
    assert result["status"] == "COMPLIANT_NCR"

def test_delhi_diesel_expired_rule():
    # A 2015 Diesel car in Noida (older than 10 years in 2026)
    result = evaluate_vehicle_validity(
        reg_year=2015,
        fuel_type="Diesel",
        buyer_location="Noida",
        intended_tenure_years=1
    )
    assert result["is_eligible"] is False
    assert result["remaining_years"] == 0
    assert result["status"] == "EXPIRED_IN_NCR"
    assert "EXPIRED in Delhi-NCR" in result["warning"]

def test_delhi_diesel_tenure_conflict():
    # A 2018 Diesel car in Gurgaon (8 years old in 2026, 2 years left)
    # User wants to keep it for 3 years -> should fail tenure check
    result = evaluate_vehicle_validity(
        reg_year=2018,
        fuel_type="Diesel",
        buyer_location="Gurgaon",
        intended_tenure_years=3
    )
    assert result["is_eligible"] is False
    assert result["status"] == "TENURE_EXCEEDS_VALIDITY"

def test_non_ncr_diesel_allowance():
    # A 2016 Diesel car in Jaipur is NOT subject to 10-year scrap rule
    # It has 15-year base validity under CMVR
    result = evaluate_vehicle_validity(
        reg_year=2016,
        fuel_type="Diesel",
        buyer_location="Jaipur",
        intended_tenure_years=2
    )
    assert result["is_eligible"] is True
    assert result["status"] == "COMPLIANT_NON_NCR"
    assert result["remaining_years"] > 0
