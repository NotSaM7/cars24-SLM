"""
Pydantic schemas for vehicle search results and recommendation response.
"""

from typing import List, Optional
from pydantic import BaseModel, Field
from app.schemas.intent import UserCarIntent


class ResaleForecast(BaseModel):
    """Estimated resale value, compound depreciation, and market liquidity forecast."""
    estimated_resale_inr: int = Field(..., description="Projected resale value after planned ownership tenure.")
    total_depreciation_inr: int = Field(..., description="Estimated total rupee loss over holding period.")
    monthly_depreciation_inr: int = Field(..., description="Estimated monthly depreciation cost / burn rate.")
    retained_value_pct: float = Field(..., description="Percentage of current purchase price retained at end of tenure.")
    liquidity_tier: str = Field(..., description="'High' (Maruti/Hyundai/Toyota), 'Moderate' (Tata/Honda/Mahindra), or 'Niche'.")
    liquidity_score: Optional[str] = Field(default=None, description="Concise liquidity verdict e.g. 'High Liquidity: Resells in < 7 days'.")
    liquidity_label: Optional[str] = Field(default=None, description="Extended market liquidity velocity explanation.")
    holding_period_years: int = Field(..., description="Tenure in years for which forecast was computed.")


class InspectionSummary(BaseModel):
    """Summarized 140-point technical inspection findings and maintenance forecaster."""
    overall_rating: str = Field(..., description="Overall mechanical condition score: 'Excellent', 'Good', or 'Fair'.")
    mechanic_verdict: Optional[str] = Field(
        default=None,
        description="Plain-English mechanic verdict summarizing condition."
    )
    non_accidental: bool = Field(..., description="Whether vehicle passes 100% non-accidental structural integrity checks.")
    tyre_life_pct: int = Field(..., description="Remaining tyre tread depth percentage.")
    engine_health: str = Field(..., description="Powertrain assessment: 'Excellent', 'Good', or 'Requires Service'.")
    scratches_count: int = Field(..., description="Count of minor paint scratches / touchup spots.")
    highlights: List[str] = Field(
        default_factory=list,
        description="2-3 plain-English bullet points summarizing structural, engine, and exterior condition."
    )
    maintenance_flags: List[str] = Field(
        default_factory=list,
        description="Upcoming service or parts replacement cost flags (e.g., tyre replacement)."
    )


class VehicleCard(BaseModel):
    """Detailed vehicle card including inventory specs, NGT regulatory status, resale forecast, and inspection summary."""
    
    # Inventory Identifiers & Specs
    car_id: str = Field(..., description="Unique vehicle inventory identifier (e.g., 'C24-1001').")
    title: str = Field(..., description="Full vehicle display title.")
    make: str = Field(..., description="Manufacturer (e.g., 'Maruti Suzuki', 'Hyundai').")
    model: str = Field(..., description="Model name (e.g., 'Wagon R', 'Grand i10').")
    reg_year: int = Field(..., description="Registration year.")
    fuel_type: str = Field(..., description="Fuel type: Petrol, Diesel, CNG, Electric.")
    transmission: str = Field(..., description="Transmission: Manual or Automatic.")
    body_type: str = Field(..., description="Body style: Hatchback, Sedan, SUV.")
    km_driven: int = Field(..., description="Total odometer mileage in kilometers.")
    price_inr: int = Field(..., description="Selling price in INR.")
    city: str = Field(..., description="City where the car is physically located.")
    rto_code: str = Field(..., description="RTO registration series prefix (e.g., 'DL-3C', 'UP-16').")
    image_url: str = Field(..., description="High-resolution vehicle image URL.")
    cars24_url: str = Field(..., description="Direct Cars24 listing URL.")

    # Regulatory & NGT Evaluation Fields
    is_eligible: bool = Field(..., description="Whether vehicle legally meets user's tenure in buyer's city.")
    car_age: int = Field(..., description="Current age in years calculated against 2026.")
    remaining_years: int = Field(..., description="Remaining statutory road life in buyer's jurisdiction.")
    regulatory_status: str = Field(..., description="Code like COMPLIANT_NCR, EXPIRED_IN_NCR, COMPLIANT_NON_NCR.")
    badge: str = Field(..., description="Visual badge text (e.g., '7 Years NCR Validity').")
    regulatory_warning: Optional[str] = Field(default=None, description="Legal warning text if near threshold or expired.")

    # Analytics & Enrichment
    resale_forecast: Optional[ResaleForecast] = Field(
        default=None,
        description="Depreciation and liquidity analysis after user's tenure."
    )
    inspection_summary: Optional[InspectionSummary] = Field(
        default=None,
        description="Plain-English 140-point inspection summary and upcoming maintenance flags."
    )

    # Feature Intelligence
    features: List[str] = Field(
        default_factory=list,
        description="All equipment and convenience features present on this vehicle."
    )
    matched_features: List[str] = Field(
        default_factory=list,
        description="Features requested by user that are present on this car."
    )
    feature_highlight_badge: Optional[str] = Field(
        default=None,
        description="Visual badge highlighting matched prioritized features."
    )

    # Recommendation Intelligence
    match_score: int = Field(default=80, ge=0, le=100, description="Calculated relevance score from 0 to 100.")
    match_reasons: List[str] = Field(
        default_factory=list,
        description="Bullet points explaining why this vehicle matches the user's specific intent."
    )
    purpose_fit_summary: Optional[str] = Field(
        default=None,
        description="Domain reason for purpose suitability (e.g., learner crash-friendliness, tall-boy ingress)."
    )


class ExcludedVehicle(BaseModel):
    """Details of a vehicle that was excluded during search due to regulatory or strict filter mismatch."""
    car_id: str
    title: str
    reg_year: int
    fuel_type: str
    price_inr: int
    exclusion_reason: str


class SearchResponse(BaseModel):
    """Top-level response payload for car search and recommendation."""
    
    intent: UserCarIntent = Field(..., description="Parsed user intent used to drive the search.")
    total_found: int = Field(..., description="Number of compliant cars matching search criteria.")
    cars: List[VehicleCard] = Field(default_factory=list, description="Recommended vehicle cards ordered by match score.")
    excluded_count: int = Field(default=0, description="Count of vehicles evaluated but rejected.")
    excluded_vehicles: List[ExcludedVehicle] = Field(
        default_factory=list,
        description="Summary of excluded vehicles (e.g., NGT de-registered diesel cars)."
    )
    summary: str = Field(..., description="Executive summary for the user outlining recommendations.")
    disclaimers: List[str] = Field(
        default_factory=list,
        description="Statutory legal disclaimers regarding Delhi-NCR NGT rulings and RC validity."
    )
