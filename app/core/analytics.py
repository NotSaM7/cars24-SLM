"""
Analytics and Domain Evaluation Engine for Used Cars.
Includes:
1. Resale Value and Compound Depreciation Predictor.
2. 140-Point Technical Inspection Summarizer and Maintenance Forecaster.
"""

from typing import Dict, Any, List, Optional


def predict_resale_and_depreciation(
    current_price_inr: int,
    reg_year: int,
    make: str,
    model: str,
    tenure_years: int = 1,
    km_driven: int = 0,
    liquidity_tier: Optional[str] = None,
    fuel_type: str = "Petrol",
    is_ncr: bool = False
) -> Dict[str, Any]:
    """
    Calculates estimated resale price after user's tenure, monthly depreciation cost,
    liquidity score, and retention percentage.
    
    Depreciation Dynamics:
    - High Liquidity (Maruti Suzuki, Hyundai, Toyota): ~9% compound per year.
    - Moderate Liquidity (Tata, Honda, Mahindra): ~12% compound per year.
    - Niche / Other: ~15% compound per year.
    """
    clean_tier = (liquidity_tier or "").strip().capitalize()
    if clean_tier not in ["High", "Moderate", "Niche"]:
        make_lower = (make or "").lower()
        if any(b in make_lower for b in ["maruti", "hyundai", "toyota"]):
            clean_tier = "High"
        elif any(b in make_lower for b in ["tata", "honda", "mahindra"]):
            clean_tier = "Moderate"
        else:
            clean_tier = "Niche"

    if clean_tier == "High":
        annual_depreciation_rate = 0.09
        liquidity_score = "High Liquidity: Resells in < 7 days"
        liquidity_label = "High: Sellable in < 7 days (Top market demand for Maruti/Hyundai)"
    elif clean_tier == "Moderate":
        annual_depreciation_rate = 0.12
        liquidity_score = "Moderate Liquidity: Resells in 10-20 days"
        liquidity_label = "Moderate: Sellable in 10-20 days (Stable market demand for Tata/Honda)"
    else:
        annual_depreciation_rate = 0.15
        liquidity_score = "Niche Liquidity: Resells in 25-45 days"
        liquidity_label = "Niche: Sellable in 25-45 days"

    effective_tenure = max(1, tenure_years)
    depreciation_factor = (1.0 - annual_depreciation_rate) ** effective_tenure
    estimated_resale = round(current_price_inr * depreciation_factor)
    
    # Minimum residual scrap/asset floor: ₹45,000 or 15% of price
    min_floor = max(45000, int(current_price_inr * 0.15))
    estimated_resale = max(estimated_resale, min_floor)

    total_depreciation = max(0, current_price_inr - estimated_resale)
    months = effective_tenure * 12
    monthly_depreciation = round(total_depreciation / months)
    retained_pct = round((estimated_resale / current_price_inr) * 100, 1) if current_price_inr > 0 else 0.0

    return {
        "estimated_resale_inr": estimated_resale,
        "total_depreciation_inr": total_depreciation,
        "monthly_depreciation_inr": monthly_depreciation,
        "retained_value_pct": retained_pct,
        "liquidity_tier": clean_tier,
        "liquidity_score": liquidity_score,
        "liquidity_label": liquidity_label,
        "holding_period_years": effective_tenure
    }


# Backwards compatibility alias
predict_resale_and_tco = predict_resale_and_depreciation


def summarize_inspection_report(
    tyre_life_pct: int,
    engine_health: str,
    scratches: int,
    non_accidental_cert: bool | int,
    car_title: Optional[str] = None
) -> Dict[str, Any]:
    """
    Translates raw 140-point inspection checkmarks into 2-3 plain-English bullet points,
    a plain-English mechanic verdict, and flags upcoming maintenance expenses (e.g. tyre budget).
    """
    is_non_accidental = bool(non_accidental_cert)
    scratch_count = max(0, int(scratches or 0))

    # Standardize engine health status
    engine_raw = (engine_health or "Good").strip()
    engine_lower = engine_raw.lower()
    if "service" in engine_lower:
        engine_status = "Requires Service"
    elif "excel" in engine_lower:
        engine_status = "Excellent"
    elif "fair" in engine_lower:
        engine_status = "Fair"
    else:
        engine_status = "Good"

    # Overall inspection score rating
    if is_non_accidental and tyre_life_pct >= 70 and engine_status == "Excellent" and scratch_count <= 2:
        overall_rating = "Excellent"
        mechanic_verdict = "Certified Mint: Zero structural defects, healthy compression, and ready for immediate long-distance driving."
    elif is_non_accidental and tyre_life_pct >= 50 and engine_status in ["Excellent", "Good"]:
        overall_rating = "Good"
        mechanic_verdict = "Mechanically Sound: Verified accident-free with healthy powertrain and typical cosmetic touchups."
    else:
        overall_rating = "Fair"
        mechanic_verdict = "Service Advised: Non-critical wear identified on consumables or structural notice requires buyer review."

    highlights: List[str] = []

    # 1. Structural Integrity Check
    if is_non_accidental:
        highlights.append(
            "100% Non-Accidental Certified: Chassis, A/B/C pillars, and engine apron pass laser structural alignment tests."
        )
    else:
        highlights.append(
            "Structural Notice: Repaired structural panel identified during 140-point inspection."
        )

    # 2. Engine & Powertrain Performance
    if engine_status == "Excellent":
        highlights.append(
            "Engine & Powertrain: Excellent health with smooth idle, crisp throttle response, and zero oil seepage."
        )
    elif engine_status == "Good":
        highlights.append(
            "Engine & Powertrain: Healthy running condition with normal operational wear and tested compression."
        )
    else:
        highlights.append(
            f"Engine & Powertrain: {engine_status} condition; routine inspection of belts and spark plugs advised."
        )

    # 3. Exterior & Cosmetic Condition
    if scratch_count == 0:
        highlights.append(
            "Pristine Exterior: Zero scratch marks or dents; original factory paint finish intact across all panels."
        )
    else:
        touchup_str = "light touchup" if scratch_count == 1 else "light touchups"
        highlights.append(
            f"Exterior Condition: Minor cosmetic wear ({scratch_count} {touchup_str}); all original metal body panels intact."
        )

    # Upcoming Maintenance Flags
    maintenance_flags: List[str] = []
    if tyre_life_pct < 50:
        maintenance_flags.append(
            f"Tyre life is at {tyre_life_pct}% — expect replacement within 5,000–8,000 km (budget ₹7,000 for front tyres in 6 months, ~₹12,000–₹16,000 for full set)."
        )
    else:
        maintenance_flags.append(
            f"Healthy tyres ({tyre_life_pct}% tread life remaining) — good for 25,000+ km without replacement."
        )

    if engine_status in ["Requires Service", "Fair"]:
        maintenance_flags.append(
            "Scheduled general maintenance (engine oil and filter change) recommended within 1,500 km (~₹3,500)."
        )

    return {
        "overall_rating": overall_rating,
        "mechanic_verdict": mechanic_verdict,
        "non_accidental": is_non_accidental,
        "tyre_life_pct": tyre_life_pct,
        "engine_health": engine_status,
        "scratches_count": scratch_count,
        "highlights": highlights,
        "maintenance_flags": maintenance_flags
    }


# Backwards compatibility alias
summarize_inspection = summarize_inspection_report
