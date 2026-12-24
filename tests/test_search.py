"""
Unit and integration tests for Cars24 SLM Stage 2:
- SLM Intent Extractor (rule-based fallback & Groq mock)
- Search & Recommendation Service
- NGT regulatory filtering (NCR Diesel bans, tenure conflicts)
- Purpose-based matching and reasoning
"""

import json
import os
import sqlite3
from shutil import copyfile
import pytest
from unittest.mock import patch, MagicMock

from app.schemas.intent import UserCarIntent
from app.services.extractor import extract_intent, _rule_based_extract
from app.services.search import search_vehicles, search_by_query
from app.core.rules import evaluate_vehicle_validity


def test_search_discovers_models_in_the_inventory(setup_test_database, tmp_path):
    database = tmp_path / "inventory.db"
    copyfile(setup_test_database, database)
    with sqlite3.connect(database) as conn:
        conn.execute(
            "UPDATE cars SET make = ?, model = ?, title = ? WHERE car_id = ?",
            ("Tata", "Curvv", "2018 Tata Curvv Pure Plus", "C24-1002"),
        )

    curvv = search_by_query("Tata Curvv", force_mock=True, db_path=str(database))
    wagon = search_by_query("Wagon-R", force_mock=True, db_path=str(database))
    assert [car.car_id for car in curvv.cars] == ["C24-1002"]
    assert [car.car_id for car in wagon.cars] == ["C24-1001"]


@pytest.mark.parametrize("query", ["Nonexistentmodel", "Nonexistentmodel under 8 lakh"])
def test_unrecognized_vehicle_search_does_not_browse_inventory(query):
    response = search_by_query(query, force_mock=True)
    assert response.total_found == 0


@pytest.mark.parametrize("query, min_left, max_left, tenure", [
    ("1 year remaining", 1, 1, 1),
    ("remaining age 2 year", 2, 2, 1),
    ("remaining age: at most 2 years", None, 2, 1),
    ("remaining registration life >= 3 yrs", 3, None, 1),
    ("2 years of remaining age in Delhi", 2, 2, 1),
    ("registration validity left 2 years", 2, 2, 1),
    ("2 years or less remaining", None, 2, 1),
    ("2 years remaining or less", None, 2, 1),
    ("At least 3 years of registration life remaining", 3, None, 1),
    ("Cars for 3 years", None, None, 3),
    ("Diesel in Delhi with 2 years left for 3 years", 2, 2, 3),
])
def test_remaining_registration_life_is_distinct_from_tenure(query, min_left, max_left, tenure):
    intent = extract_intent(query, force_mock=True)
    assert (intent.min_remaining_years, intent.max_remaining_years) == (min_left, max_left)
    assert intent.intended_holding_period_years == tenure
    assert not intent.search_keywords


@pytest.mark.parametrize("purpose", ["leaning", "learning"])
def test_learner_query_keeps_exact_age_without_prose_keywords(purpose):
    query = f"a car which can be used only for {purpose} purpose and has remaining age of 1 year"
    intent = extract_intent(query, force_mock=True)
    assert intent.primary_purpose == "learner"
    assert intent.min_remaining_years == intent.max_remaining_years == 1
    assert not intent.search_keywords


def test_groq_distinguishes_prose_from_listing_terms():
    with patch("app.services.extractor.groq_json", return_value={"listing_keywords": []}):
        intent = extract_intent("a car which can be used for weekend trips", groq_api_key="mock")
        assert not intent.search_keywords
        trim = extract_intent("Swift VXI", groq_api_key="mock")
        assert trim.search_keywords == ["vxi"]
    with patch("app.services.extractor.groq_json", return_value={"listing_keywords": ["phantom", "invented"]}):
        intent = extract_intent("a car called phantom", groq_api_key="mock")
        assert intent.search_keywords == ["phantom"]


def test_search_filters_remaining_registration_life():
    response = search_by_query("Diesel in Delhi with 2 years or less remaining", force_mock=True)
    assert {car.car_id for car in response.cars} == {"C24-1007"}
    assert all(1 <= car.remaining_years <= 2 for car in response.cars)


def test_search_filters_exact_remaining_age():
    response = search_by_query("diesel in Delhi with remaining age 2 year", force_mock=True)
    assert [car.car_id for car in response.cars] == ["C24-1007"]
    assert response.cars[0].remaining_years == 2


@pytest.mark.parametrize("query, lower, upper, strict_lower, strict_upper", [
    ("car above 8 lakh", 800000, None, True, False),
    ("above ₹8,00,000", 800000, None, True, False),
    ("at least 8 lakh", 800000, None, False, False),
    ("below 8 lakh", None, 800000, False, True),
    ("up to 8 lakh", None, 800000, False, False),
    ("between 8 and 10 lakh", 800000, 1000000, False, False),
    ("above 8 lakh and below 10 lakh", 800000, 1000000, True, True),
])
def test_price_comparisons(query, lower, upper, strict_lower, strict_upper):
    intent = extract_intent(query, force_mock=True)
    assert (intent.min_budget_inr, intent.max_budget_inr) == (lower, upper)
    assert (intent.min_budget_exclusive, intent.max_budget_exclusive) == (strict_lower, strict_upper)
    assert not intent.search_keywords


@pytest.mark.parametrize("valid", [True, False])
def test_groq_ranks_only_eligible_inventory(valid, setup_test_database, tmp_path):
    database = tmp_path / "alloys.db"
    copyfile(setup_test_database, database)
    with sqlite3.connect(database) as conn:
        conn.execute("""UPDATE cars SET features = '["alloy_wheels"]' WHERE car_id IN ('C24-1006', 'C24-1008')""")
    conn.close()
    query = "car with alloy wheels"
    local = search_by_query(query, force_mock=True, db_path=str(database))
    count = len(local.cars)
    assert count > 1
    order = list(reversed(range(count)))
    if not valid:
        order[0] = count
    with patch("app.services.extractor.groq_json", return_value={}), \
            patch("app.services.search.groq_json", return_value={"order": order}) as rank:
        result = search_by_query(query, groq_api_key="mock_key", db_path=str(database))
    assert json.loads(rank.call_args.args[1])["query"] == query
    expected = local.cars[:count][::-1] + local.cars[count:] if valid else local.cars
    assert [car.car_id for car in result.cars] == [car.car_id for car in expected]
    assert all("alloy_wheels" in car.features for car in result.cars)


def test_groq_weights_can_promote_a_car_from_outside_the_first_30():
    from app.services.search import _rank_with_groq

    result = search_by_query("all cars", force_mock=True)
    car = result.cars[0]
    result.cars = [car.model_copy(update={"price_inr": 500000 + i}) for i in range(31)]
    result.cars.append(car.model_copy(update={"price_inr": 250000}))
    with patch("app.services.search.groq_json", return_value={
        "fit": 50, "price": 25, "mileage": 15, "year": 10
    }):
        _rank_with_groq(result, "mock")
    assert len(result.cars) == 32
    assert result.cars[0].price_inr == 250000


def test_explicit_minimum_price_clears_conflicting_groq_ceiling():
    with patch("app.services.extractor.requests.post") as groq:
        groq.return_value.status_code = 200
        groq.return_value.json.return_value = {
            "choices": [{"message": {"content": '{"min_budget_inr": 800000, "max_budget_inr": 800000}'}}]
        }
        result = search_by_query("car above 8 lakh", groq_api_key="mock_key")
    assert result.intent.min_budget_inr == 800000
    assert result.intent.max_budget_inr is None
    assert result.total_found > 0
    assert all(car.price_inr > 800000 for car in result.cars)


@pytest.mark.parametrize("query, fields", [
    ("no more than 5 lakh", {"max_budget_inr": 500000}),
    ("8 lakh+", {"min_budget_inr": 800000}),
    ("8 lakh or below", {"max_budget_inr": 800000}),
    ("₹8L to ₹10L", {"min_budget_inr": 800000, "max_budget_inr": 1000000}),
    ("under 200k", {"max_budget_inr": 200000, "max_budget_exclusive": True}),
    ("remaining age 1", {"min_remaining_years": 1, "max_remaining_years": 1}),
    ("remaining life between 1 and 3 years", {"min_remaining_years": 1, "max_remaining_years": 3}),
    ("1 to 3 years remaining", {"min_remaining_years": 1, "max_remaining_years": 3}),
    ("remaining age 1-3 years", {"min_remaining_years": 1, "max_remaining_years": 3}),
    ("less than 30k km", {"max_km_driven": 29999, "max_budget_inr": None}),
    ("2023 or newer", {"min_reg_year": 2023, "max_reg_year": None}),
    ("2021 model year", {"min_reg_year": 2021, "max_reg_year": 2021}),
    ("cars only in Delhi", {"buyer_city": "Delhi", "exact_city_match": True}),
    ("cars in NCR", {"buyer_city": "Delhi", "exact_city_match": False}),
    ("petrol or diesel", {"allowed_fuel_types": ["Petrol", "Diesel"]}),
    ("without diesel", {"excluded_fuel_types": ["Diesel"]}),
    ("excluding diesel", {"excluded_fuel_types": ["Diesel"]}),
    ("non-diesel SUVs", {"excluded_fuel_types": ["Diesel"], "preferred_body_type": "SUV"}),
    ("Swift or Hyundai Creta", {"model_options": [("Maruti", "Swift"), ("Hyundai", "Creta")]}),
    ("sedan or SUV", {"body_type_options": ["Sedan", "SUV"]}),
    ("car in Delhi or Bengaluru", {"buyer_city_options": ["Delhi", "Bengaluru"]}),
    ("Swift in London under 5 lakh", {"buyer_city": "London", "preferred_model": "Swift"}),
    ("car with rear camera", {"required_features": ["rear_camera"]}),
    ("car with alloy wheels", {"required_features": ["alloy_wheels"]}),
    ("car without alloy rims", {"excluded_features": ["alloy_wheels"]}),
    ("paddle shifters", {"required_features": ["paddle_shifters"]}),
    ("360 camera", {"required_features": ["surround_view_camera"]}),
    ("car with Apple CarPlay and Android Auto", {"required_features": ["apple_carplay", "android_auto"]}),
    ("touchscreen infotainment", {"required_features": ["touchscreen"]}),
    ("car without rear camera", {"excluded_features": ["rear_camera"], "required_features": []}),
    ("prioritize rear camera", {"prioritized_features": ["rear_camera"], "required_features": []}),
    ("Swfit", {"preferred_model": "Swift"}),
])
def test_search_language_variants(query, fields):
    intent = extract_intent(query, force_mock=True)
    assert {key: getattr(intent, key) for key in fields} == fields
    assert not intent.search_keywords


def test_search_combines_registration_year_mileage_price_and_features():
    response = search_by_query(
        "cheapest automatic cars from 2018 to 2022 under 60,000 km under 9 lakh with rear camera",
        force_mock=True,
    )
    assert response.cars
    assert [c.price_inr for c in response.cars] == sorted(c.price_inr for c in response.cars)
    assert all(
        2018 <= c.reg_year <= 2022 and c.km_driven < 60_000 and c.price_inr < 900_000
        and c.transmission == "Automatic" and "rear_camera" in c.features
        for c in response.cars
    )


def test_intent_extractor_learner_query_noida():
    """Verifies that an unstructured learner query in Noida extracts the correct intent parameters."""
    query = "I live in Noida, need a car for 1-2 years to learn driving under 4L"
    intent = extract_intent(query, force_mock=True)

    assert intent.buyer_city == "Noida"
    assert intent.max_budget_inr == 400000
    assert intent.primary_purpose == "learner"
    assert intent.intended_holding_period_years == 2
    assert intent.is_buyer_in_ncr is True
    assert intent.extraction_source == "rule_based_fallback"


def test_intent_extractor_commute_query_delhi():
    """Verifies that an automatic commuter query extracts transmission, tenure, and budget."""
    query = "Looking for an automatic car in Delhi for daily office commute within 8 Lakhs for 3 years"
    intent = extract_intent(query, force_mock=True)

    assert intent.buyer_city == "Delhi"
    assert intent.max_budget_inr == 800000
    assert intent.primary_purpose == "daily_commute"
    assert intent.intended_holding_period_years == 3
    assert intent.preferred_transmission == "Automatic"
    assert intent.is_buyer_in_ncr is True


def test_intent_extractor_variations():
    """Tests various regex patterns for budget formats and holding periods."""
    # Decimal lakh budget
    intent_dec = extract_intent("Need an SUV in Gurugram under 4.5L for 1 year", force_mock=True)
    assert intent_dec.buyer_city == "Gurugram"
    assert intent_dec.max_budget_inr == 450000
    assert intent_dec.preferred_body_type == "SUV"

    # Budget range
    intent_range = extract_intent("Looking for a car between 3L and 4L in Ghaziabad", force_mock=True)
    assert intent_range.buyer_city == "Ghaziabad"
    assert intent_range.min_budget_inr == 300000
    assert intent_range.max_budget_inr == 400000

    # Raw number budget
    intent_raw = extract_intent("Need a manual car in Faridabad under 350000", force_mock=True)
    assert intent_raw.buyer_city == "Faridabad"
    assert intent_raw.max_budget_inr == 350000
    assert intent_raw.preferred_transmission == "Manual"


def test_intent_extractor_groq_dual_mode():
    """Tests Groq cloud SLM response parsing and graceful fallback on network error."""
    with patch("app.services.extractor.requests.post") as post:
        post.return_value.status_code = 200
        post.return_value.json.return_value = {
            "choices": [{"message": {"content": '{"primary_purpose": "learner", "spelling_corrections": {}}'}}]
        }
        intent = extract_intent(
            "I live in Noida, need a car for 1-2 years to learn driving under 4L",
            force_mock=False,
            groq_api_key="gsk_mock_api_key_12345"
        )
        assert intent.buyer_city == "Noida"
        assert intent.max_budget_inr == 400000
        assert intent.extraction_source == "groq_slm"

    # 2. Test graceful fallback when Groq API encounters an error
    with patch("app.services.extractor.requests.post", side_effect=Exception("Connection timed out")):
        intent_fallback = extract_intent(
            "I live in Noida, need a car for 1-2 years to learn driving under 4L",
            force_mock=False,
            groq_api_key="gsk_mock_api_key_12345"
        )
        assert intent_fallback.buyer_city == "Noida"
        assert intent_fallback.max_budget_inr == 400000
        assert intent_fallback.extraction_source == "rule_based_fallback"


def test_search_noida_learner_filters_expired_diesels():
    """
    Main End-to-End Scenario:
    User asks: 'I live in Noida, need a car for 1-2 years to learn driving under 4L'
    Verifies:
    1. Expired NCR diesels (2015 Fortuner, 2016 Creta) are strictly excluded.
    2. Over-budget cars are excluded.
    3. Compliant petrol hatchbacks (Wagon R, Grand i10, Alto 800) are recommended.
    4. Each recommended vehicle includes NGT regulatory badges and learner-specific explanations.
    """
    response = search_by_query(
        "I live in Noida, need a car for 1-2 years to learn driving under 4L",
        force_mock=True
    )

    assert response.total_found > 0
    recommended_ids = [c.car_id for c in response.cars]

    # Compliant learner cars must be present
    assert "C24-1001" in recommended_ids  # Wagon R
    assert "C24-1002" in recommended_ids  # Grand i10
    assert "C24-1003" in recommended_ids  # Alto 800

    # Expired / illegal diesel cars in NCR must NOT be in recommendations
    assert "C24-1004" not in recommended_ids  # 2016 Creta Diesel (Expired in NCR)
    assert "C24-1005" not in recommended_ids  # 2015 Fortuner Diesel (Expired in NCR)

    # Verify all recommended cars are strictly eligible under NGT rules
    for card in response.cars:
        assert card.is_eligible is True
        assert card.price_inr <= 400000
        assert card.remaining_years >= 2  # Must meet 2-year tenure
        assert card.regulatory_status == "COMPLIANT_NCR"
        assert "Years NCR Validity" in card.badge
        assert card.cars24_url.startswith("https://www.cars24.com/")
        assert card.image_url.startswith("http")
        assert len(card.match_reasons) >= 3

    # Verify specific learner reasons in Wagon R
    wagon_r_card = next(c for c in response.cars if c.car_id == "C24-1001")
    reasons_text = " ".join(wagon_r_card.match_reasons).lower()
    assert "learner" in reasons_text or "parking" in reasons_text or "depreciation" in reasons_text or "visibility" in reasons_text
    assert "ncr" in reasons_text or "validity" in reasons_text

    # Verify disclaimers and summary
    assert len(response.disclaimers) >= 2
    assert "National Green Tribunal" in response.disclaimers[0]
    assert response.summary != ""


def test_search_ncr_diesel_tenure_conflict():
    """
    Verifies that a diesel car with insufficient remaining NCR validity is rejected.
    A 2018 Diesel Brezza (in Delhi) has 2 years remaining life in 2026.
    If the buyer requests a 3-year tenure, it must be rejected with TENURE_EXCEEDS_VALIDITY.
    """
    intent = UserCarIntent(
        buyer_city="Delhi",
        max_budget_inr=700000,
        preferred_fuel_type="Diesel",
        intended_holding_period_years=3
    )
    response = search_vehicles(intent)

    # 2018 Brezza has only 2 years remaining -> Cannot satisfy 3-year tenure
    recommended_ids = [c.car_id for c in response.cars]
    assert "C24-1007" not in recommended_ids  # Brezza Diesel

    # 2016 Creta is 10 years old -> Expired in NCR
    assert "C24-1004" not in recommended_ids

    # Check exclusion reasons
    excluded_map = {ex.car_id: ex.exclusion_reason for ex in response.excluded_vehicles}
    assert "C24-1007" in excluded_map
    assert "does not meet your intended usage period of 3 year(s)" in excluded_map["C24-1007"]


def test_search_non_ncr_diesel_validity():
    """
    Verifies that in non-NCR cities (e.g. Jaipur), diesel vehicles older than 10 years
    are still valid under CMVR 15-year baseline rules.
    """
    intent = UserCarIntent(
        buyer_city="Jaipur",
        max_budget_inr=800000,
        preferred_fuel_type="Diesel",
        intended_holding_period_years=2
    )
    response = search_vehicles(intent)

    # In Jaipur, 2016 Scorpio (RJ-14) is compliant
    recommended_ids = [c.car_id for c in response.cars]
    assert "C24-1010" in recommended_ids

    scorpio = next(c for c in response.cars if c.car_id == "C24-1010")
    assert scorpio.is_eligible is True
    assert scorpio.regulatory_status == "COMPLIANT_NON_NCR"
    assert scorpio.remaining_years > 0
    assert "Base RC Left" in scorpio.badge


def test_search_daily_commute_automatic():
    """
    Verifies recommendation for daily commuter automatics in Delhi.
    Should match Honda City CVT and Maruti Baleno AT within 8L budget.
    """
    query = "Looking for an automatic car in Delhi for daily office commute within 8 Lakhs for 3 years"
    response = search_by_query(query, force_mock=True)

    recommended_ids = [c.car_id for c in response.cars]
    assert "C24-1008" in recommended_ids  # Honda City CVT
    assert "C24-1009" in recommended_ids  # Baleno AT

    for card in response.cars:
        assert card.transmission == "Automatic"
        assert card.price_inr <= 800000
        assert card.is_eligible is True
        assert card.remaining_years >= 3


def test_intent_extractor_more_heuristics():
    """Tests additional keyword extractions: elderly purpose, CNG/EV, Sedans, Bangalore city."""
    # Elderly purpose and Bangalore
    intent_elderly = extract_intent("Need an easy ingress car for senior parents in Bangalore under 7L", force_mock=True)
    assert intent_elderly.buyer_city == "Bengaluru"
    assert intent_elderly.primary_purpose == "elderly_family"

    # Rough roads and Sedan
    intent_sedan = extract_intent("Need a petrol sedan in Lucknow under 5L", force_mock=True)
    assert intent_sedan.buyer_city == "Lucknow"
    assert intent_sedan.preferred_body_type == "Sedan"
    assert intent_sedan.preferred_fuel_type == "Petrol"

    # CNG and Electric
    intent_cng = extract_intent("Looking for a CNG car in Delhi under 4L", force_mock=True)
    assert intent_cng.preferred_fuel_type == "CNG"

    intent_ev = extract_intent("Looking for an electric car in Mumbai under 12L", force_mock=True)
    assert intent_ev.preferred_fuel_type == "Electric"

    # City is None handling
    empty_intent = UserCarIntent(buyer_city=None)
    assert empty_intent.is_buyer_in_ncr is False


def test_groq_api_non_200_error_handling():
    """Tests Groq SLM handling when API returns 500 error code."""
    with patch("requests.post") as mock_post:
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.text = "Internal Server Error"
        mock_post.return_value = mock_response

        intent = extract_intent(
            "Looking for a car in Noida under 4L",
            force_mock=False,
            groq_api_key="mock_key"
        )
        assert intent.buyer_city == "Noida"
        assert intent.max_budget_inr == 400000
        assert intent.extraction_source == "rule_based_fallback"


def test_search_service_edge_cases():
    """Tests database file not found exception and filters like min_budget and body_type."""
    with pytest.raises(FileNotFoundError):
        search_vehicles(UserCarIntent(buyer_city="Delhi"), db_path="data/non_existent.db")

    # Test min budget and body type filter
    intent = UserCarIntent(
        buyer_city="Delhi",
        min_budget_inr=700000,
        max_budget_inr=900000,
        preferred_body_type="Sedan"
    )
    resp = search_vehicles(intent)
    assert resp.total_found == 1
    assert resp.cars[0].car_id == "C24-1008"  # Honda City Sedan


def test_feature_extraction_patterns():
    """Verifies regex pattern recognition for tech and convenience features."""
    # Push button start variation
    i1 = extract_intent("want a car with 1-2 years age and push start button is my prioritized requirement", force_mock=True)
    assert i1.prioritized_features == ["push_button_start"]
    assert i1.intended_holding_period_years == 2

    # Multiple features
    i2 = extract_intent("need a car in Noida with rear camera, touchscreen, and cruise control under 7L", force_mock=True)
    assert "rear_camera" in i2.prioritized_features
    assert "touchscreen" in i2.prioritized_features
    assert "cruise_control" in i2.prioritized_features

    # Paddle shifters and ambient lighting
    i3 = extract_intent("Looking for a car with paddle shifters and ambient lighting in Delhi", force_mock=True)
    assert "paddle_shifters" in i3.prioritized_features
    assert "ambient_lighting" in i3.prioritized_features


def test_feature_aware_scoring_and_badging():
    """
    Verifies that requesting 'push start button':
    1. Boosts matching cars (Baleno Zeta, Honda City) with +25 relevance score.
    2. Ranks matching cars above cars without the feature (e.g. Alto 800, Wagon R).
    3. Displays the highlight badge: '✅ Matched your prioritized requirement: Push-Button Start & Smart Key'.
    """
    query = "want a car in Delhi under 8L and push start button is my prioritized requirement"
    response = search_by_query(query, force_mock=True)

    assert response.total_found > 0
    top_car = response.cars[0]

    # Top car must be Baleno Zeta AT or Honda City CVT (both have push_button_start)
    assert top_car.car_id in ["C24-1009", "C24-1008"]
    assert "push_button_start" in top_car.matched_features
    assert top_car.match_score >= 95
    assert top_car.feature_highlight_badge is not None
    assert "Push-Button Start & Smart Key" in top_car.feature_highlight_badge
    assert any("✅ Matched your prioritized requirement" in r for r in top_car.match_reasons)

    # Cars without push button start must not have the badge and have lower match scores
    wagon_r = next((c for c in response.cars if c.car_id == "C24-1001"), None)
    if wagon_r:
        assert wagon_r.matched_features == []
        assert wagon_r.feature_highlight_badge is None
        assert wagon_r.match_score < top_car.match_score


