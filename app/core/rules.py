"""
Domain & Regulatory Engine for Used Cars in India.
Enforces Delhi-NCR statutory age caps (NGT 10-yr Diesel / 15-yr Petrol ban)
and maps purchase intents to vehicle specifications.
"""

from datetime import datetime
from typing import Dict, Any, List, Optional

# Complete list of districts legally defined under National Capital Region (NCR)
NCR_DISTRICTS = {
    # NCT of Delhi
    "delhi", "new delhi", "north delhi", "south delhi", "east delhi", "west delhi",
    "central delhi", "north east delhi", "north west delhi", "south east delhi", 
    "south west delhi", "shahdara",

    # Haryana (14 Districts)
    "gurugram", "gurgaon", "faridabad", "sonipat", "panipat", "rohtak", "jhajjar",
    "rewari", "palwal", "karnal", "jind", "hisar", "bhiwani", "nuh", "mewat", "charkhi dadri",

    # Uttar Pradesh (8 Districts)
    "noida", "greater noida", "gautam buddha nagar", "ghaziabad", "meerut", 
    "bulandshahr", "hapur", "baghpat", "muzaffarnagar", "shamli",

    # Rajasthan (2 Districts)
    "alwar", "bharatpur"
}

def is_ncr_region(location: str) -> bool:
    """Checks if a city or district falls within the Delhi-NCR jurisdiction."""
    if not location:
        return False
    return location.strip().lower() in NCR_DISTRICTS


def evaluate_vehicle_validity(
    reg_year: int,
    fuel_type: str,
    buyer_location: str,
    intended_tenure_years: int = 1
) -> Dict[str, Any]:
    """
    Evaluates the legal validity and remaining road life of a vehicle.
    
    Rules:
    - Delhi-NCR: Strict 10-year cap on Diesel, 15-year cap on Petrol/CNG.
                 Automatic de-registration in Vahan once threshold crossed.
    - Non-NCR: 15-year baseline validity, renewable every 5 years via 
               fitness test (Central Motor Vehicles Rules).
    """
    current_year = datetime.now().year
    car_age = current_year - reg_year
    is_ncr = is_ncr_region(buyer_location)
    fuel = fuel_type.strip().lower()

    if is_ncr:
        max_legal_age = 10 if fuel == "diesel" else 15
        remaining_years = max_legal_age - car_age

        if remaining_years <= 0:
            return {
                "is_eligible": False,
                "car_age": car_age,
                "remaining_years": 0,
                "status": "EXPIRED_IN_NCR",
                "badge": "De-registered in NCR",
                "warning": (
                    f"This {fuel.capitalize()} car is {car_age} years old and has EXPIRED in Delhi-NCR under NGT rules. "
                    "Cannot be driven or parked in NCR. Must be scrapped or exported via inter-state NOC."
                )
            }

        if remaining_years < intended_tenure_years:
            return {
                "is_eligible": False,
                "car_age": car_age,
                "remaining_years": remaining_years,
                "status": "TENURE_EXCEEDS_VALIDITY",
                "badge": f"Only {remaining_years} yr(s) NCR life left",
                "warning": (
                    f"Warning: Only {remaining_years} year(s) of NCR validity remain, "
                    f"which does not meet your intended usage period of {intended_tenure_years} year(s)."
                )
            }

        return {
            "is_eligible": True,
            "car_age": car_age,
            "remaining_years": remaining_years,
            "status": "COMPLIANT_NCR",
            "badge": f"{remaining_years} Years NCR Validity",
            "warning": None
        }

    else:
        # Non-NCR State: 15 years standard RC + 5-year renewable FC
        remaining_base_rc = 15 - car_age
        if remaining_base_rc <= 0:
            return {
                "is_eligible": True,
                "car_age": car_age,
                "remaining_years": 0,
                "status": "FITNESS_RENEWAL_REQUIRED",
                "badge": "Fitness Renewal Required",
                "warning": "Car is over 15 years old. Requires an RTO automated fitness test & green tax for 5-year extension."
            }

        return {
            "is_eligible": True,
            "car_age": car_age,
            "remaining_years": remaining_base_rc,
            "status": "COMPLIANT_NON_NCR",
            "badge": f"{remaining_base_rc} Years Base RC Left",
            "warning": None
        }


# Purpose-to-feature domain translation matrix
PURPOSE_CRITERIA: Dict[str, Dict[str, Any]] = {
    "learner": {
        "preferred_body_types": ["Hatchback"],
        "recommended_models": ["Alto", "Wagon R", "WagonR", "Celerio", "i10", "Grand i10", "Santro", "Tiago", "Kwid"],
        "reason": "Compact dimensions for easy parking, high parts availability, low scratch repair costs, and minimal 1-year resale depreciation."
    },
    "elderly_family": {
        "preferred_body_types": ["Hatchback", "SUV"],
        "recommended_models": ["Wagon R", "WagonR", "Punch", "Brezza", "Carens", "Ertiga", "Creta"],
        "reason": "Tall-boy upright seating posture (easy ingress/egress without knee strain) and compliant suspension."
    },
    "daily_commute": {
        "preferred_body_types": ["Hatchback", "Sedan", "SUV"],
        "recommended_fuel": ["Petrol", "CNG", "Electric"],
        "recommended_transmissions": ["Automatic"],
        "reason": "Low fuel burn, fatigue-free automatic gearbox in stop-and-go city traffic, and zero NGT diesel ban risk."
    },
    "rough_roads": {
        "preferred_body_types": ["SUV"],
        "recommended_models": ["Bolero", "Scorpio", "Brezza", "Duster", "Nexon", "Thar"],
        "reason": "High ground clearance (>190mm), durable suspension, and high-profile tires for pothole endurance."
    }
}
