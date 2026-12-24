"""
Analytics and Domain Evaluation Engine for Used Cars.
Includes:
1. Resale Value and Compound Depreciation Predictor.
2. Published inspection report grading.
"""

from typing import Dict, Any, List, Optional


def predict_resale_and_depreciation(
    current_price_inr: int,
    make: str,
    tenure_years: int = 1,
    liquidity_tier: Optional[str] = None,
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


def summarize_inspection_report(report: dict) -> Dict[str, Any]:
    """Grade published findings using the app's rules, not a Cars24 rating."""
    findings = report["findings"]
    flags = report["flags"]
    serious = [
        item for item in findings
        if not item.casefold().startswith("spare wheel:") and any(term in item.casefold() for term in (
            "major worn", "major damage", "oil leakage", "brake failure", "critical lights glowing",
            "structural damage", "chassis damage", "engine overhaul"
        ))
    ]
    grade = "Poor" if serious else "Good" if flags or findings else "Excellent"
    highlights = serious + [item for item in findings if item not in serious]
    if not highlights and not flags:
        highlights = ["No issues flagged in the published inspection categories."]
    if not highlights:
        highlights.append("Flagged categories: " + ", ".join(flags))
    if report["repainted"]:
        highlights.append("The report lists repainted parts.")
    tyre_km = report["minimum_tyre_life_km"]
    if tyre_km is not None:
        highlights.append(f"Minimum estimated tyre life: {tyre_km:,} km.")
    return {
        "overall_rating": grade,
        "highlights": highlights,
        "maintenance_flags": flags,
        "minimum_tyre_life_km": tyre_km,
        "repainted": report["repainted"],
    }
