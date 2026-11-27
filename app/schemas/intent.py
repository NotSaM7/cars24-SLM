"""
Pydantic schemas for user car purchase intent.
Encapsulates extracted parameters from natural language queries.
"""

from typing import Optional, List, Literal
from pydantic import BaseModel, Field, field_validator
from app.core.rules import is_ncr_region


class UserCarIntent(BaseModel):
    """Structured representation of a buyer's car preferences and requirements."""
    
    buyer_city: Optional[str] = Field(
        default=None,
        description="City or district where the buyer resides (e.g., 'Noida', 'Delhi', 'Jaipur')."
    )
    max_budget_inr: Optional[int] = Field(
        default=None,
        description="Maximum budget in Indian Rupees (e.g., 400000 for 4 Lakhs)."
    )
    min_budget_inr: Optional[int] = Field(
        default=None,
        description="Minimum budget in Indian Rupees (if specified)."
    )
    min_budget_exclusive: bool = False
    max_budget_exclusive: bool = False
    primary_purpose: Optional[str] = Field(
        default=None,
        description="Primary intended usage: 'learner', 'daily_commute', 'elderly_family', 'rough_roads'."
    )
    intended_holding_period_years: int = Field(
        default=1,
        ge=1,
        le=15,
        description="Planned ownership tenure in years (crucial for Delhi NGT validity calculations)."
    )
    min_remaining_years: Optional[int] = Field(default=None, ge=0)
    max_remaining_years: Optional[int] = Field(default=None, ge=0)
    min_reg_year: Optional[int] = None
    max_reg_year: Optional[int] = None
    min_km_driven: Optional[int] = Field(default=None, ge=0)
    max_km_driven: Optional[int] = Field(default=None, ge=0)
    sort_by: Optional[Literal["price_asc", "price_desc", "mileage_asc", "year_desc", "year_asc"]] = None
    exact_city_match: bool = False
    buyer_city_options: List[str] = Field(default_factory=list)
    preferred_transmission: Optional[str] = Field(
        default=None,
        description="Gearbox preference: 'Manual', 'Automatic', or None if open."
    )
    preferred_fuel_type: Optional[str] = Field(
        default=None,
        description="Fuel preference: 'Petrol', 'Diesel', 'CNG', 'Electric', or None."
    )
    allowed_fuel_types: List[str] = Field(default_factory=list)
    excluded_fuel_types: List[str] = Field(default_factory=list)
    preferred_body_type: Optional[str] = Field(
        default=None,
        description="Body style: 'Hatchback', 'Sedan', 'SUV', or None."
    )
    body_type_options: List[str] = Field(default_factory=list)
    preferred_make: Optional[str] = Field(
        default=None,
        description="Specific car manufacturer/brand requested (e.g., 'Maruti', 'Hyundai', 'Tata', 'Honda', 'Mahindra')."
    )
    preferred_model: Optional[str] = Field(
        default=None,
        description="Specific vehicle model requested (e.g., 'Swift', 'Thar', 'Creta', 'City', 'Nexon', 'Baleno')."
    )
    model_options: List[tuple[str, str]] = Field(default_factory=list)
    search_keywords: List[str] = Field(
        default_factory=list,
        description="Keywords extracted from the user query for search relevance."
    )
    prioritized_features: List[str] = Field(
        default_factory=list,
        description="Specific tech or convenience features requested by user (e.g., 'push_button_start', 'rear_camera')."
    )
    required_features: List[str] = Field(default_factory=list)
    excluded_features: List[str] = Field(default_factory=list)
    raw_query: Optional[str] = Field(
        default=None,
        description="The original natural language query string entered by the user."
    )
    extraction_source: Optional[str] = Field(
        default="rule_based_fallback",
        description="Engine used to parse intent: 'groq_slm' or 'rule_based_fallback'."
    )

    model_config = {
        "extra": "ignore",
        "json_schema_extra": {
            "example": {
                "buyer_city": "Noida",
                "max_budget_inr": 400000,
                "min_budget_inr": None,
                "primary_purpose": "learner",
                "intended_holding_period_years": 2,
                "preferred_transmission": "Manual",
                "preferred_fuel_type": "Petrol",
                "preferred_body_type": "Hatchback",
                "raw_query": "I live in Noida, need a car for 1-2 years to learn driving under 4L",
                "extraction_source": "groq_slm"
            }
        }
    }

    @property
    def is_buyer_in_ncr(self) -> bool:
        """Determines if the buyer's city falls within Delhi-NCR jurisdiction."""
        if not self.buyer_city:
            return False
        return is_ncr_region(self.buyer_city)

    @field_validator("buyer_city", mode="before")
    @classmethod
    def clean_city(cls, v: Optional[str]) -> Optional[str]:
        if v and isinstance(v, str):
            v_clean = v.strip().title()
            return v_clean
        return v


class UserIntentRequest(BaseModel):
    """API request payload to extract intent from natural language query."""
    query: str = Field(..., description="Unstructured user query string.")
    force_mock: bool = Field(
        default=False,
        description="If True, bypasses LLM API and uses local rule-based extractor."
    )
