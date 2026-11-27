"""
Unit tests for Resale Predictor, 140-Point Inspection Summarizer,
and end-to-end analytics integration in Cars24 SLM.
"""

import pytest
from app.core.analytics import (
    predict_resale_and_depreciation,
    predict_resale_and_tco,
    summarize_inspection_report,
    summarize_inspection
)
from app.services.search import search_by_query, search_vehicles
from app.schemas.intent import UserCarIntent


def test_resale_predictor_high_liquidity():
    """Verifies resale prediction for High liquidity models (Maruti / Hyundai)."""
    # Maruti Wagon R: ₹3,75,000 for 2 years tenure
    result = predict_resale_and_depreciation(
        current_price_inr=375000,
        reg_year=2018,
        make="Maruti Suzuki",
        model="Wagon R",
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
        reg_year=2019,
        make="Honda",
        model="City",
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
        reg_year=2010,
        make="Maruti Suzuki",
        model="800",
        tenure_years=10,
        liquidity_tier=None  # Should infer "High" from Maruti
    )
    assert low_val["liquidity_tier"] == "High"
    assert low_val["estimated_resale_inr"] >= 45000  # Asset minimum floor applied

    # Inferred Moderate for Tata
    tata_val = predict_resale_and_depreciation(
        current_price_inr=500000,
        reg_year=2020,
        make="Tata",
        model="Punch",
        tenure_years=1,
        liquidity_tier=""
    )
    assert tata_val["liquidity_tier"] == "Moderate"

    # Inferred Niche for luxury brand
    bmw_val = predict_resale_and_depreciation(
        current_price_inr=1500000,
        reg_year=2015,
        make="BMW",
        model="3 Series",
        tenure_years=1,
        liquidity_tier="Other"
    )
    assert bmw_val["liquidity_tier"] == "Niche"


def test_inspection_summarizer_excellent_car():
    """Verifies conversion of technical checkmarks for an Excellent condition car."""
    summary = summarize_inspection_report(
        tyre_life_pct=90,
        engine_health="Excellent",
        scratches=0,
        non_accidental_cert=1
    )

    assert summary["overall_rating"] == "Excellent"
    assert "Certified Mint" in summary["mechanic_verdict"]
    assert summary["non_accidental"] is True
    assert len(summary["highlights"]) == 3
    assert "100% Non-Accidental Certified" in summary["highlights"][0]
    assert "Excellent health" in summary["highlights"][1]
    assert "Zero scratch marks" in summary["highlights"][2]
    assert any("Healthy tyres" in flag for flag in summary["maintenance_flags"])


def test_inspection_summarizer_tyre_maintenance_flag():
    """Verifies that tyre_life_pct < 50 triggers an explicit maintenance cost warning."""
    # Mahindra Scorpio with 40% tyre tread and 4 minor touchups
    summary = summarize_inspection_report(
        tyre_life_pct=40,
        engine_health="Good",
        scratches=4,
        non_accidental_cert=True
    )

    assert summary["overall_rating"] == "Fair"
    assert "Service Advised" in summary["mechanic_verdict"]
    assert summary["scratches_count"] == 4
    assert "4 light touchups" in summary["highlights"][2]
    assert len(summary["maintenance_flags"]) == 1
    assert "expect replacement within 5,000" in summary["maintenance_flags"][0]
    assert "budget ₹7,000 for front tyres in 6 months" in summary["maintenance_flags"][0]
    assert "12,000" in summary["maintenance_flags"][0]


def test_inspection_summarizer_service_and_structural_notice():
    """Verifies routine engine service flag and non-accidental failure notice."""
    summary = summarize_inspection_report(
        tyre_life_pct=60,
        engine_health="Requires Service",
        scratches=2,
        non_accidental_cert=False
    )

    assert summary["non_accidental"] is False
    assert "Structural Notice" in summary["highlights"][0]
    assert any("Scheduled general maintenance" in flag for flag in summary["maintenance_flags"])


def test_search_integration_with_resale_and_inspection():
    """
    End-to-end integration test:
    Queries learner cars in Noida and validates that:
    1. Every VehicleCard is enriched with ResaleForecast and InspectionSummary.
    2. Cars24 direct URLs and image URLs are present.
    3. Match reasons include both Resale & TCO and 140-Point Inspection highlights.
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

        # Check Inspection Summary
        assert card.inspection_summary is not None
        assert card.inspection_summary.overall_rating in ["Excellent", "Good", "Fair"]
        assert card.inspection_summary.mechanic_verdict is not None
        assert card.inspection_summary.non_accidental is True
        assert len(card.inspection_summary.highlights) >= 2

        # Check Direct Cars24 URLs and Images
        assert card.cars24_url.startswith("https://www.cars24.com/buy-used-")
        assert card.image_url.startswith("https://images.unsplash.com/")

        # Check match reasons contain analytics
        reasons_text = " ".join(card.match_reasons)
        assert "Resale & TCO:" in reasons_text
        assert "140-Point Inspection" in reasons_text


def test_search_maintenance_notice_scorpio_jaipur():
    """
    Verifies that when Mahindra Scorpio is recommended in Jaipur,
    its 40% tyre life generates an explicit maintenance notice in match_reasons.
    """
    intent = UserCarIntent(
        buyer_city="Jaipur",
        max_budget_inr=800000,
        preferred_fuel_type="Diesel",
        intended_holding_period_years=2
    )
    response = search_vehicles(intent)

    scorpio_card = next((c for c in response.cars if c.car_id == "C24-1010"), None)
    assert scorpio_card is not None
    assert scorpio_card.inspection_summary.tyre_life_pct == 40

    reasons_text = " ".join(scorpio_card.match_reasons)
    assert "Maintenance Notice: Tyre life is at 40%" in reasons_text
