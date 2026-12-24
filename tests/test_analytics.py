"""
Unit tests for Resale Predictor, Inspection report grading,
and end-to-end analytics integration in Cars24 SLM.
"""

import pytest
from app.core.analytics import (
    predict_resale_and_depreciation,
    summarize_inspection_report,
)
from app.services.search import search_by_query, search_vehicles
from app.schemas.intent import UserCarIntent


def test_resale_predictor_high_liquidity():
    """Verifies resale prediction for High liquidity models (Maruti / Hyundai)."""
    # Maruti Wagon R: ₹3,75,000 for 2 years tenure
    result = predict_resale_and_depreciation(
        current_price_inr=375000,
        make="Maruti Suzuki",
        tenure_years=2,
        liquidity_tier="High"
    )

    assert result["liquidity_tier"] == "High"
    assert "Sellable in < 7 days" in result["liquidity_label"]
    assert "Resells in < 7 days" in result["liquidity_score"]
    assert result["holding_period_years"] == 2
    # Compound 9% depreciation for 2 years: (1 - 0.09)^2 = 0.8281
    assert result["estimated_resale_inr"] > 300000
    assert result["retained_value_pct"] >= 80.0
    assert result["total_depreciation_inr"] == 375000 - result["estimated_resale_inr"]
    assert result["monthly_depreciation_inr"] == round(result["total_depreciation_inr"] / 24)


def test_resale_predictor_moderate_liquidity():
    """Verifies resale prediction for Moderate liquidity models (Tata / Honda / Mahindra)."""
    # Honda City: ₹7,80,000 for 3 years tenure
    result = predict_resale_and_depreciation(
        current_price_inr=780000,
        make="Honda",
        tenure_years=3,
        liquidity_tier="Moderate"
    )

    assert result["liquidity_tier"] == "Moderate"
    assert "Sellable in 10-20 days" in result["liquidity_label"]
    assert "Resells in 10-20 days" in result["liquidity_score"]
    assert result["holding_period_years"] == 3
    # Compound 12% depreciation for 3 years: (1 - 0.12)^3 = 0.6814
    assert result["retained_value_pct"] < 75.0
    assert result["monthly_depreciation_inr"] == round(result["total_depreciation_inr"] / 36)


def test_resale_predictor_asset_floor_and_make_inference():
    """Verifies scrap floor protection and automatic liquidity tier inference from brand."""
    # Extremely long tenure on cheap car
    low_val = predict_resale_and_depreciation(
        current_price_inr=60000,
        make="Maruti Suzuki",
        tenure_years=10,
        liquidity_tier=None  # Should infer "High" from Maruti
    )
    assert low_val["liquidity_tier"] == "High"
    assert low_val["estimated_resale_inr"] >= 45000  # Asset minimum floor applied

    # Inferred Moderate for Tata
    tata_val = predict_resale_and_depreciation(
        current_price_inr=500000,
        make="Tata",
        tenure_years=1,
        liquidity_tier=""
    )
    assert tata_val["liquidity_tier"] == "Moderate"

    # Inferred Niche for luxury brand
    bmw_val = predict_resale_and_depreciation(
        current_price_inr=1500000,
        make="BMW",
        tenure_years=1,
        liquidity_tier="Other"
    )
    assert bmw_val["liquidity_tier"] == "Niche"


@pytest.mark.parametrize("findings,flags,grade", [
    ([], [], "Excellent"),
    (["Door: Minor scratches"], ["Exteriors"], "Good"),
    (["Spare wheel: Spare tyre has major damage"], ["Exteriors"], "Good"),
    (["Brakes: Major Worn out"], ["Steering, Suspension & Brakes"], "Poor"),
])
def test_inspection_grade(findings, flags, grade):
    summary = summarize_inspection_report({
        "findings": findings, "flags": flags, "minimum_tyre_life_km": 30000, "repainted": False,
    })
    assert summary["overall_rating"] == grade
    assert summary["minimum_tyre_life_km"] == 30000


def test_search_integration_with_resale_and_inspection():
    """
    End-to-end integration test:
    Queries learner cars in Noida and validates that:
    1. Every VehicleCard has a resale forecast and missing reports remain unknown.
    2. Cars24 direct URLs and image URLs are present.
    3. Match reasons include resale information.
    """
    response = search_by_query(
        "I live in Noida, need a car for 1-2 years to learn driving under 4L",
        force_mock=True
    )

    assert response.total_found >= 3

    for card in response.cars:
        # Check Resale Forecast
        assert card.resale_forecast is not None
        assert card.resale_forecast.estimated_resale_inr > 0
        assert card.resale_forecast.monthly_depreciation_inr > 0
        assert card.resale_forecast.retained_value_pct > 70.0
        assert card.resale_forecast.liquidity_tier in ["High", "Moderate"]
        assert "Sellable in" in card.resale_forecast.liquidity_label

        assert card.inspection_summary is None

        # Check Direct Cars24 URLs and Images
        assert card.cars24_url.startswith("https://www.cars24.com/buy-used-")
        assert card.image_url.startswith("https://images.unsplash.com/")

        # Check match reasons contain analytics
        reasons_text = " ".join(card.match_reasons)
        assert "Resale & TCO:" in reasons_text
        assert "140-Point Inspection" not in reasons_text


def test_search_filters_by_report_grade(setup_test_database, tmp_path):
    import json
    from shutil import copyfile

    database = tmp_path / "inventory.db"
    copyfile(setup_test_database, database)
    report = {"findings": ["Brakes: Major Worn out"], "flags": ["Steering, Suspension & Brakes"],
              "repainted": False, "minimum_tyre_life_km": 20000}
    (tmp_path / "inspection_reports.json").write_text(json.dumps({"C24-1006": report}))
    result = search_by_query("poor condition", db_path=str(database), force_mock=True)
    assert [car.car_id for car in result.cars] == ["C24-1006"]
    assert result.cars[0].inspection_summary.overall_rating == "Poor"
    assert not search_by_query("poor condition under 1.5 lakhs", db_path=str(database), force_mock=True).cars
