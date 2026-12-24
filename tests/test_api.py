"""
Unit and integration tests for FastAPI REST Gateway:
- GET /api/v1/health
- POST /api/v1/search (natural language car discovery with NGT rules, resale & inspection)
- POST /api/v1/intent (intent parsing endpoint)
- Swagger docs availability
"""

import pytest
from fastapi.testclient import TestClient
from app.main import MAX_QUERY_LENGTH, app

client = TestClient(app)


def test_root_endpoint():
    """Verifies that the root endpoint returns 200 and points to API docs."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "online"
    assert data["docs_url"] == "/docs"


def test_health_check_endpoint():
    """Verifies that /api/v1/health reports database connectivity and inventory count."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["database_connected"] is True
    assert data["inventory_count"] >= 12


def test_search_endpoint_learner_noida():
    """
    Primary API test:
    Queries: 'I live in Noida, need a car for 1-2 years to learn driving under 4L'
    Verifies:
    - 200 OK
    - Validated UserCarIntent in response
    - Expired diesels excluded
    - Compliant learner cars recommended (Alto 800, Grand i10, Wagon R)
    - Resale forecast and inspection summary attached to each card
    - Direct Cars24 URLs and image URLs present
    """
    payload = {
        "query": "I live in Noida, need a car for 1-2 years to learn driving under 4L",
        "force_mock": True
    }
    response = client.post("/api/v1/search", json=payload)
    assert response.status_code == 200

    data = response.json()
    assert data["total_found"] >= 3
    assert data["intent"]["buyer_city"] == "Noida"
    assert data["intent"]["primary_purpose"] == "learner"
    assert data["intent"]["max_budget_inr"] == 400000

    car_ids = [car["car_id"] for car in data["cars"]]
    assert "C24-1001" in car_ids  # Wagon R
    assert "C24-1002" in car_ids  # Grand i10
    assert "C24-1003" in car_ids  # Alto 800

    # Ensure expired NCR diesels are NOT recommended
    assert "C24-1004" not in car_ids  # 2016 Creta Diesel
    assert "C24-1005" not in car_ids  # 2015 Fortuner Diesel

    # Check first recommended card
    first_car = data["cars"][0]
    assert first_car["is_eligible"] is True
    assert first_car["regulatory_status"] == "COMPLIANT_NCR"
    assert first_car["cars24_url"].startswith("https://www.cars24.com/buy-used-")
    assert first_car["image_url"].startswith("http")

    # Check Resale Forecast
    assert "resale_forecast" in first_car
    rf = first_car["resale_forecast"]
    assert rf["estimated_resale_inr"] > 0
    assert rf["monthly_depreciation_inr"] > 0
    assert rf["liquidity_tier"] in ["High", "Moderate"]
    assert "Resells in" in (rf.get("liquidity_score") or rf.get("liquidity_label"))

    assert first_car["inspection_summary"] is None

    # Check Match Reasons
    reasons_text = " ".join(first_car["match_reasons"])
    assert "Resale & TCO:" in reasons_text
    assert "140-Point Inspection" not in reasons_text


@pytest.mark.parametrize("query,grade", [
    ("poor condition", "Poor"),
    ("a car which has poor condition and the remaining life is 1 year only and maximum budget is 1.5 lakhs", "Poor"),
    ("cars in good condition", "Good"),
    ("condition: excellent", "Excellent"),
])
def test_condition_filter_excludes_missing_reports(query, grade):
    response = client.post("/api/v1/search", json={"query": query, "force_mock": True})
    assert response.status_code == 200
    data = response.json()
    assert data["intent"]["condition_grade"] == grade
    assert data["cars"] == []


def test_search_endpoint_empty_query():
    """Verifies that an empty query string triggers 400 Bad Request."""
    response = client.post("/api/v1/search", json={"query": "   "})
    assert response.status_code == 400
    assert "cannot be empty" in response.json()["detail"]


@pytest.mark.parametrize("endpoint", ["search", "intent"])
def test_api_rejects_long_query_without_echoing_it(endpoint):
    query = "a" * (MAX_QUERY_LENGTH + 1)
    response = client.post(f"/api/v1/{endpoint}", json={"query": query})
    assert response.status_code == 422
    assert str(MAX_QUERY_LENGTH) in response.json()["detail"]
    assert query not in response.text


def test_search_limits_response_lists_and_preserves_totals(monkeypatch):
    monkeypatch.setattr("app.main.MAX_RETURNED_CARS", 1)
    monkeypatch.setattr("app.main.MAX_REPORTED_EXCLUSIONS", 1)
    response = client.post("/api/v1/search", json={"query": "car under 4L", "force_mock": True})
    assert response.status_code == 200
    data = response.json()
    assert len(data["cars"]) == len(data["excluded_vehicles"]) == 1
    assert data["total_found"] > 1 and data["excluded_count"] > 1


@pytest.mark.parametrize("query", ["cars for 0 years", "cars to keep for 25 years"])
def test_invalid_ownership_period_is_a_bad_request(query):
    result = client.post("/api/v1/search", json={"query": query, "force_mock": True})
    assert result.status_code == 400
    assert "between 1 and 15 years" in result.json()["detail"]


def test_near_me_asks_for_a_city():
    result = client.post("/api/v1/search", json={"query": "cars near me"})
    assert result.status_code == 400
    assert "Enter a city name" in result.json()["detail"]


def test_intent_extraction_endpoint():
    """Verifies the standalone /api/v1/intent utility endpoint."""
    payload = {
        "query": "Looking for an automatic car in Delhi for daily office commute within 8 Lakhs for 3 years",
        "force_mock": True
    }
    response = client.post("/api/v1/intent", json=payload)
    assert response.status_code == 200

    data = response.json()
    assert data["buyer_city"] == "Delhi"
    assert data["max_budget_inr"] == 800000
    assert data["primary_purpose"] == "daily_commute"
    assert data["intended_holding_period_years"] == 3
    assert data["preferred_transmission"] == "Automatic"


def test_search_endpoint_diesel_tenure_conflict_ncr():
    """Verifies that the API filters out diesel cars whose remaining life is less than user tenure."""
    payload = {
        "query": "I live in Delhi, need a diesel car under 7L for 3 years",
        "force_mock": True
    }
    response = client.post("/api/v1/search", json=payload)
    assert response.status_code == 200

    data = response.json()
    car_ids = [car["car_id"] for car in data["cars"]]
    # 2018 Brezza Diesel only has 2 years left in NCR -> must be excluded
    assert "C24-1007" not in car_ids

    # Exclusion reason should be captured
    excluded_map = {item["car_id"]: item["exclusion_reason"] for item in data["excluded_vehicles"]}
    assert "C24-1007" in excluded_map
    assert "does not meet your intended usage period of 3 year(s)" in excluded_map["C24-1007"]


def test_search_endpoint_non_ncr_allowance_without_report():
    """Verifies non-NCR diesel allowance without a published report in Jaipur."""
    payload = {
        "query": "Need a diesel SUV in Jaipur under 8L for 2 years",
        "force_mock": True
    }
    response = client.post("/api/v1/search", json=payload)
    assert response.status_code == 200

    data = response.json()
    scorpio = next((c for c in data["cars"] if c["car_id"] == "C24-1010"), None)
    assert scorpio is not None
    assert scorpio["regulatory_status"] == "COMPLIANT_NON_NCR"
    assert scorpio["inspection_summary"] is None


def test_api_error_handling_and_edge_cases():
    """Tests empty intent extraction, error propagation, and health check degradation."""
    from unittest.mock import patch

    # Empty query in /api/v1/intent -> 400
    res_empty_intent = client.post("/api/v1/intent", json={"query": "  "})
    assert res_empty_intent.status_code == 400

    # Internal error in /api/v1/search -> 500
    with patch("app.main.search_by_query", side_effect=RuntimeError("Database query failed")):
        res_err = client.post("/api/v1/search", json={"query": "car in Delhi"})
        assert res_err.status_code == 500
        assert "Database query failed" in res_err.json()["detail"]

    # Internal error in /api/v1/intent -> 500
    with patch("app.main.extract_intent", side_effect=RuntimeError("Extractor crashed")):
        res_intent_err = client.post("/api/v1/intent", json={"query": "car in Delhi"})
        assert res_intent_err.status_code == 500

    # Degraded health check when DB path is missing
    with patch("os.path.exists", return_value=False):
        res_health = client.get("/api/v1/health")
        assert res_health.status_code == 200
        assert res_health.json()["status"] == "degraded"
        assert res_health.json()["database_connected"] is False


def test_search_api_feature_level_intelligence():
    """
    Verifies live REST API handling of feature-level requirements:
    'want a car with 1-2 years age and push start button is my prioritized requirement'
    - Response contains prioritized_features
    - Top ranked cars match push_button_start
    - feature_highlight_badge is populated
    """
    payload = {
        "query": "want a car with 1-2 years age and push start button is my prioritized requirement",
        "force_mock": True
    }
    response = client.post("/api/v1/search", json=payload)
    assert response.status_code == 200

    data = response.json()
    assert data["intent"]["prioritized_features"] == ["push_button_start"]
    assert data["intent"]["intended_holding_period_years"] == 2
    assert data["total_found"] > 0

    top_car = data["cars"][0]
    assert "push_button_start" in top_car["matched_features"]
    assert top_car["feature_highlight_badge"] is not None
    assert "Push-Button Start & Smart Key" in top_car["feature_highlight_badge"]
    assert top_car["match_score"] >= 90


def test_intent_api_multiple_prioritized_features():
    """Verifies that /api/v1/intent accurately parses multiple tech features."""
    payload = {
        "query": "Looking for a car with rear camera, touchscreen, and cruise control in Delhi under 8L",
        "force_mock": True
    }
    response = client.post("/api/v1/intent", json=payload)
    assert response.status_code == 200

    data = response.json()
    features = data.get("prioritized_features", [])
    assert "rear_camera" in features
    assert "touchscreen" in features
    assert "cruise_control" in features


