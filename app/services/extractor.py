"""
SLM Intent Extractor for Cars24 Used Car Discovery.
Parses natural language buyer requests into structured UserCarIntent objects.
Provides dual-mode execution:
1. Groq Cloud SLM Inference (e.g. Llama-3.2-3B / Llama-3.1-8B)
2. Fast local rule-based fallback / mock mode for testing without API keys.
"""

import os
import re
import json
import logging
from decimal import Decimal
from typing import Optional, Dict, Any, Sequence, Tuple
import requests
from dotenv import load_dotenv

try:
    from groq import Groq
    _GROQ_SDK_AVAILABLE = True
except ImportError:
    _GROQ_SDK_AVAILABLE = False

from app.schemas.intent import UserCarIntent
from app.core.rules import NCR_DISTRICTS
from app.core.search_text import contains_phrase, normalize, normalize_city, normalize_make, normalize_model

# Load environment variables (.env if present)
load_dotenv()

logger = logging.getLogger("cars24.extractor")


class InvalidSearchQuery(ValueError):
    """A recognized search criterion contains an unsupported value."""


GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_GROQ_MODEL = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")

# Additional popular Indian automotive market cities outside NCR
NON_NCR_POPULAR_CITIES = {
    "jaipur", "chandigarh", "lucknow", "mumbai", "pune", "bengaluru",
    "bangalore", "hyderabad", "chennai", "kolkata", "ahmedabad",
    "surat", "indore", "bhopal", "nagpur", "kochi", "dehradun"
}

ALL_KNOWN_CITIES = sorted(
    list(NCR_DISTRICTS | NON_NCR_POPULAR_CITIES),
    key=len,
    reverse=True  # Match multi-word cities like "greater noida" before "noida"
)

# Feature detection regex patterns
FEATURE_PATTERNS = {
    "push_button_start": [
        r"\bpush\s*(?:button)?\s*start\b",
        r"\bbutton\s*start\b",
        r"\bstart\s*button\b",
        r"\bpush\s*start\s*button\b",
        r"\bkeyless\s*start\b"
    ],
    "smart_key": [
        r"\bsmart\s*key\b",
        r"\bkeyless\s*entry\b",
        r"\bsmartkey\b"
    ],
    "rear_camera": [
        r"\b(?:rear|reverse|reversing|parking|back)\s*camera\b",
        r"\brearcam\b"
    ],
    "surround_view_camera": [r"\b360(?:\s*-?\s*degree|\s*°)?\s*camera\b", r"\bsurround[ -]view\s*camera\b"],
    "parking_sensors": [
        r"\b(?:parking|reverse)\s*sensors?\b"
    ],
    "touchscreen": [
        r"\btouch\s*screen(?:\s+infotainment)?\b"
    ],
    "infotainment_display": [r"(?<!touchscreen )(?<!touch screen )\binfotainment(?:\s+(?:display|screen|system))?\b"],
    "apple_carplay": [r"\b(?:apple\s*)?carplay\b"],
    "android_auto": [r"\bandroid\s*auto\b"],
    "rear_ac": [
        r"\brear\s*ac\b",
        r"\brear\s*ac\s*vents?\b",
        r"\bback\s*ac\b"
    ],
    "cruise_control": [
        r"\bcruise\s*control\b",
        r"\bcruise\b"
    ],
    "paddle_shifters": [
        r"\bpaddle\s*shifters?\b",
        r"\bpaddle\s*shift\b"
    ],
    "air_purifier": [
        r"\bair\s*purifier\b",
        r"\baqi\b"
    ],
    "ambient_lighting": [
        r"\bambient\s*light(?:ing)?\b"
    ],
    "steering_mounted_controls": [
        r"\bsteering\s*(?:mounted)?\s*controls?\b",
        r"\bsteering\s*audio\b"
    ]
}

EXTRACTION_SYSTEM_PROMPT = """You are an expert automotive search intent extractor for Cars24 India.
Analyze the buyer's natural language request and extract a valid JSON object matching this schema:
{
  "buyer_city": string or null (e.g., "Noida", "Delhi", "Gurugram", "Jaipur", "Mumbai", "Bengaluru"),
  "max_budget_inr": integer or null (e.g., 400000 for 4L / 4 Lakhs, 750000 for 7.5L),
  "min_budget_inr": integer or null,
  "primary_purpose": string or null ("learner", "daily_commute", "elderly_family", "rough_roads"),
  "intended_holding_period_years": integer (e.g., 2 for "1-2 years", 3 for "3 years", default to 1 if not stated),
  "preferred_transmission": string or null ("Manual", "Automatic"),
  "preferred_fuel_type": string or null ("Petrol", "Diesel", "CNG", "Electric"),
  "preferred_body_type": string or null ("Hatchback", "Sedan", "SUV"),
  "preferred_make": string or null (e.g. "Maruti", "Tata", "Hyundai", "Mahindra", "Honda", "Toyota", "KIA", "Volkswagen", "Ford", "MG"),
  "preferred_model": string or null (e.g. "Swift", "Thar", "Creta", "City", "Nexon", "Baleno", "Innova", "Seltos", "Scorpio", "Wagon R", "Altroz", "Verna"),
  "prioritized_features": list of strings (e.g., ["push_button_start", "smart_key", "rear_camera", "touchscreen", "cruise_control", "rear_ac", "paddle_shifters"]),
  "search_keywords": list of strings
}

Guidelines:
- Include a "spelling_corrections" object mapping misspelled individual words in the request to their intended automotive or city terms. Use context to resolve spelling and infer the buyer's purpose. Leave ambiguous words unchanged.
- If a specific model is requested (e.g., "swift", "thar", "creta", "baleno", "city", "nexon"), extract "preferred_model" and its brand as "preferred_make".
- If a holding period range is given (e.g., "1-2 years"), return the upper bound (2) to ensure regulatory compliance throughout ownership.
- Purpose mappings:
  - "learn driving", "first car", "practice", "learner" -> "learner"
  - "office commute", "daily drive", "heavy traffic" -> "daily_commute"
  - "parents", "elderly", "knee issues", "easy entry" -> "elderly_family"
  - "bad roads", "potholes", "rough terrain", "high clearance" -> "rough_roads"
- Budget: "4L" / "4 Lakh" = 400000 INR.
- Prioritized features: detect tech/convenience features like "push start button", "rear camera", "cruise control", "touchscreen", "smart key".
- Return ONLY the JSON object, no explanation.
"""

POPULAR_MAKES = {
    "maruti suzuki": "Maruti",
    "maruti": "Maruti",
    "suzuki": "Maruti",
    "hyundai": "Hyundai",
    "tata": "Tata",
    "mahindra": "Mahindra",
    "honda": "Honda",
    "toyota": "Toyota",
    "kia": "KIA",
    "volkswagen": "Volkswagen",
    "vw": "Volkswagen",
    "ford": "Ford",
    "mg": "MG",
    "renault": "Renault",
    "datsun": "Datsun",
    "skoda": "Skoda",
    "jeep": "Jeep",
    "bmw": "BMW",
    "mercedes": "Mercedes Benz",
    "audi": "Audi",
    "nissan": "Nissan"
}

POPULAR_MODELS = {
    "swift": ("Maruti", "Swift"),
    "wagon r": ("Maruti", "Wagon R"),
    "wagon-r": ("Maruti", "Wagon R"),
    "wagonr": ("Maruti", "Wagon R"),
    "alto": ("Maruti", "Alto"),
    "alto 800": ("Maruti", "Alto 800"),
    "alto k10": ("Maruti", "Alto K10"),
    "baleno": ("Maruti", "Baleno"),
    "brezza": ("Maruti", "Brezza"),
    "vitara brezza": ("Maruti", "Brezza"),
    "dzire": ("Maruti", "Dzire"),
    "swift dzire": ("Maruti", "Dzire"),
    "celerio": ("Maruti", "Celerio"),
    "eeco": ("Maruti", "Eeco"),
    "ciaz": ("Maruti", "Ciaz"),
    "creta": ("Hyundai", "Creta"),
    "i20": ("Hyundai", "Elite i20"),
    "elite i20": ("Hyundai", "Elite i20"),
    "i10": ("Hyundai", "Grand i10"),
    "grand i10": ("Hyundai", "Grand i10"),
    "verna": ("Hyundai", "Verna"),
    "venue": ("Hyundai", "Venue"),
    "aura": ("Hyundai", "Aura"),
    "eon": ("Hyundai", "Eon"),
    "alcazar": ("Hyundai", "Alcazar"),
    "exter": ("Hyundai", "Exter"),
    "nexon": ("Tata", "Nexon"),
    "punch": ("Tata", "Punch"),
    "tiago": ("Tata", "Tiago"),
    "altroz": ("Tata", "Altroz"),
    "harrier": ("Tata", "Harrier"),
    "safari": ("Tata", "Safari"),
    "thar": ("Mahindra", "Thar"),
    "scorpio": ("Mahindra", "Scorpio"),
    "xuv700": ("Mahindra", "XUV700"),
    "xuv300": ("Mahindra", "XUV300"),
    "bolero": ("Mahindra", "Bolero"),
    "city": ("Honda", "City"),
    "honda city": ("Honda", "City"),
    "amaze": ("Honda", "Amaze"),
    "innova": ("Toyota", "Innova"),
    "innova crysta": ("Toyota", "Innova Crysta"),
    "fortuner": ("Toyota", "Fortuner"),
    "urban cruiser": ("Toyota", "Urban Cruiser"),
    "hyryder": ("Toyota", "Hyryder"),
    "seltos": ("KIA", "Seltos"),
    "sonet": ("KIA", "Sonet"),
    "polo": ("Volkswagen", "Polo"),
    "virtus": ("Volkswagen", "Virtus"),
    "ecosport": ("Ford", "Ecosport"),
    "hector": ("MG", "Hector"),
    "kwid": ("Renault", "Kwid"),
    "duster": ("Renault", "Duster"),
    "redi go": ("Datsun", "Redi Go"),
    "redi-go": ("Datsun", "Redi Go"),
    "redigo": ("Datsun", "Redi Go"),
    "compass": ("Jeep", "Compass"),
}

PRICE_UNIT = r"(?:lakhs?|lacs?|l|thousand|k)"
PRICE_AMOUNT = rf"(?<![\w.,])(?:₹|rs\.?\s*|inr\s*)?\s*\d+(?:,\d+)*(?:\.\d+)?(?:\s*{PRICE_UNIT}\b)?(?!\w|[.,]\d)"
PRICE_RANGE = re.compile(rf"(?P<low>{PRICE_AMOUNT})\s*(?:\bto\b|\band\b|[-–])\s*(?P<high>{PRICE_AMOUNT})")
PRICE_LIMIT = re.compile(
    rf"(?P<operator>\b(?:no\s+more\s+than|no\s+less\s+than|not\s+over|above|over|more\s+than|greater\s+than|at\s+least|minimum|min|"
    rf"under|below|less\s+than|at\s+most|within|up\s*to|maximum|max|budget(?:\s+of|\s+is)?)\b"
    rf"\s*:?\s*|[<>]=?\s*)?(?P<amount>{PRICE_AMOUNT})"
    rf"(?:(?:\s+(?:or|and)\s+(?P<suffix>more|less|above|below)\b(?!\s*(?:₹|rs\b|inr\b|\d)))"
    rf"|(?P<plus>\+(?!\w)))?"
)
LAKH_SUFFIX = re.compile(r"(?:lakhs?|lacs?|l)$")
MINIMUM_PRICE_OPERATORS = {
    "above", "over", "more than", "greater than", "at least", "no less than", "minimum", "min", ">", ">="
}
EXCLUSIVE_PRICE_OPERATORS = {"above", "over", "more than", "greater than", "under", "below", "less than", ">", "<"}

REMAINING_COMPARISON = (
    r"(?:(?P<operator>up\s*to|at\s+most|at\s+least|at\s+minimum|under|below|less\s+than|"
    r"over|above|more\s+than|maximum|minimum|max|min)\b\s*|(?P<symbol>[<>]=?)\s*)?"
)
REMAINING_AMOUNT = r"(?P<years>\d+)\s*(?:years?|yrs?)\b"
REMAINING_SUFFIX = r"(?:\s+or\s+(?P<suffix>less|fewer|more))?"
REGISTRATION_LIFE = r"(?:registration|rc)(?:\s+(?:life|validity|age))?"
REMAINING_LABEL = (
    rf"(?:remaining(?:\s+(?:{REGISTRATION_LIFE}|age|life|validity))?"
    rf"|(?:{REGISTRATION_LIFE}|age|life)\s+(?:remaining|left)|left)"
)
REMAINING_AGE_PATTERNS = (
    re.compile(
        rf"\b{REMAINING_LABEL}\b\s*(?:(?:of|is)\b\s*|:\s*)?"
        rf"{REMAINING_COMPARISON}{REMAINING_AMOUNT}{REMAINING_SUFFIX}"
    ),
    re.compile(
        rf"{REMAINING_COMPARISON}\b{REMAINING_AMOUNT}"
        rf"(?:\s+or\s+(?P<before_label>less|fewer|more))?"
        rf"\s+(?:of\s+)?{REMAINING_LABEL}\b{REMAINING_SUFFIX}"
    ),
)
REMAINING_RANGE = r"(?P<low>\d+)(?:\s*(?:years?|yrs?)\b)?\s*(?:-|–|\bto\b|\band\b)\s*(?P<high>\d+)\s*(?:years?|yrs?)\b"
REMAINING_RANGE_PATTERNS = (
    re.compile(rf"\b{REMAINING_LABEL}\b\s*:?\s*(?:between\s+|from\s+)?{REMAINING_RANGE}"),
    re.compile(rf"\b(?:between\s+|from\s+)?{REMAINING_RANGE}\s+(?:of\s+)?{REMAINING_LABEL}\b"),
)
BARE_REMAINING_AGE = re.compile(
    rf"\bremaining\s+(?:age|life|{REGISTRATION_LIFE})\s*(?:(?:of|is)\b\s*|:\s*)?"
    rf"{REMAINING_COMPARISON}(?P<years>\d+)\b{REMAINING_SUFFIX}(?!\s*(?:km\b|{PRICE_UNIT}\b))"
)


def _extract_remaining_age(text: str) -> tuple[dict, str]:
    for pattern in REMAINING_RANGE_PATTERNS:
        if match := pattern.search(text):
            bounds = {"min_remaining_years": int(match["low"]), "max_remaining_years": int(match["high"])}
            return bounds, text[:match.start()] + " " + text[match.end():]
    matches = (pattern.search(text) for pattern in (*REMAINING_AGE_PATTERNS, BARE_REMAINING_AGE))
    match = min((match for match in matches if match), key=lambda item: item.start(), default=None)
    if not match:
        return {}, text

    parts = match.groupdict()
    operator = " ".join((parts["operator"] or parts["symbol"] or "").split())
    suffix = parts["suffix"] or parts.get("before_label")
    years = int(parts["years"])
    if suffix in ("less", "fewer") or operator in ("up to", "upto", "at most", "maximum", "max", "<="):
        bounds = {"max_remaining_years": years}
    elif operator in ("under", "below", "less than", "<"):
        bounds = {"max_remaining_years": max(years - 1, 0)}
    elif suffix == "more" or operator in ("at least", "at minimum", "minimum", "min", ">="):
        bounds = {"min_remaining_years": years}
    elif operator in ("over", "above", "more than", ">"):
        bounds = {"min_remaining_years": years + 1}
    else:
        bounds = {"min_remaining_years": years, "max_remaining_years": years}
    return bounds, text[:match.start()] + " " + text[match.end():]


def _price_in_rupees(amount: str, shared_lakh: bool = False) -> Optional[int]:
    amount = amount.strip()
    value = Decimal(re.search(r"\d+(?:,\d+)*(?:\.\d+)?", amount)[0].replace(",", ""))
    if re.search(r"(?:k|thousand)$", amount):
        return int(value * 1_000)
    if LAKH_SUFFIX.search(amount) or (shared_lakh and value < 1_000):
        return int(value * 100_000)
    if value >= 10_000 or amount.startswith(("₹", "rs", "inr")):
        return int(value)
    return None


def _extract_budget(text: str) -> tuple[dict, str]:
    """Return the recognized price bounds and remove their wording from keyword search."""
    for match in PRICE_RANGE.finditer(text):
        if re.match(r"\s*(?:km|kilomet(?:er|re)s?)\b", text[match.end():]):
            continue
        low, high = (part.strip() for part in match.group("low", "high"))
        minimum = _price_in_rupees(low, bool(LAKH_SUFFIX.search(high)))
        maximum = _price_in_rupees(high, bool(LAKH_SUFFIX.search(low)))
        if minimum is not None and maximum is not None:
            prefix = re.sub(r"\b(?:between|from)\s*$", "", text[:match.start()])
            return {"min_budget_inr": minimum, "max_budget_inr": maximum}, prefix + " " + text[match.end():]

    bounds = {}
    remaining = []
    cursor = 0
    for match in PRICE_LIMIT.finditer(text):
        amount = _price_in_rupees(match["amount"])
        if amount is None or re.match(r"\s*(?:km|kilomet(?:er|re)s?)\b", text[match.end():]):
            continue
        operator = " ".join((match["operator"] or "").strip(": ").split())
        is_minimum = operator in MINIMUM_PRICE_OPERATORS or match["suffix"] in ("more", "above") or match["plus"]
        side = "min" if is_minimum else "max"
        bounds[f"{side}_budget_inr"] = amount
        bounds[f"{side}_budget_exclusive"] = operator in EXCLUSIVE_PRICE_OPERATORS
        remaining.extend((text[cursor:match.start()], " "))
        cursor = match.end()
    return bounds, "".join(remaining) + text[cursor:]


ODOMETER_AMOUNT = r"\d+(?:,\d{3})*(?:\.\d+)?\s*k?"
ODOMETER_UNIT = r"\s*(?:km|kms|kilomet(?:er|re)s?)\b"
ODOMETER_RANGE = re.compile(
    rf"\b(?:between\s+|from\s+)?(?P<low>{ODOMETER_AMOUNT})(?:{ODOMETER_UNIT})?\s*"
    rf"(?:to|and|[-–])\s*(?P<high>{ODOMETER_AMOUNT}){ODOMETER_UNIT}"
)
ODOMETER_LIMIT = re.compile(
    rf"\b(?:(?P<op>under|below|less than|up to|at most|within|over|above|more than|at least)\s+)?"
    rf"(?P<amount>{ODOMETER_AMOUNT}){ODOMETER_UNIT}(?:\s+or\s+(?P<suffix>less|more))?"
)
YEAR_RANGE = re.compile(r"\b(?:between\s+|from\s+)?((?:19|20)\d{2})\s*(?:to|and|[-–])\s*((?:19|20)\d{2})\b")
YEAR_LIMIT = re.compile(
    r"\b(?:(?P<op>after|before|since|from|up to|until|in|model year)\s+)?"
    r"(?P<year>(?:19|20)\d{2})\b"
    r"(?:\s*(?:or\s+(?P<suffix>newer|later|older|earlier)|(?P<plus>\+)|model\s+year|model|registration\s+year))?"
)
SORT_PHRASES = (
    (r"\b(?:cheapest|lowest price|price low to high)\b", "price_asc"),
    (r"\b(?:most expensive|highest price|price high to low)\b", "price_desc"),
    (r"\b(?:lowest|low)\s+(?:mileage|odometer)\b", "mileage_asc"),
    (r"\b(?:newest|latest)\b", "year_desc"),
    (r"\boldest\b", "year_asc"),
)


def _adjacent_alternatives(text: str, vocabulary: dict) -> list:
    """Find recognized choices explicitly joined by 'or'."""
    choices = "|".join(re.escape(name) for name in sorted(vocabulary, key=len, reverse=True))
    if not choices:
        return []
    match = re.search(rf"\b(?:{choices})(?:\s+or\s+(?:{choices}))+(?!\w)", text)
    if not match:
        return []
    return list(dict.fromkeys(vocabulary[phrase] for phrase in re.split(r"\s+or\s+", match[0])))


def _unique_model_typo(token: str, models: dict, make: Optional[str]):
    """Correct a single unambiguous edit or neighboring letter swap."""
    if len(token) < 4 or not token.isalpha():
        return None
    candidates = set()
    swaps = {token[:i] + token[i + 1] + token[i] + token[i + 2:] for i in range(len(token) - 1)}
    for name, model in models.items():
        if not name.isalpha() or (make and normalize_make(make) != normalize_make(model[0])):
            continue
        if len(name) == len(token):
            close = name in swaps or sum(a != b for a, b in zip(name, token)) == 1
        elif abs(len(name) - len(token)) == 1:
            short, long = sorted((token, name), key=len)
            close = any(long[:i] + long[i + 1:] == short for i in range(len(long)))
        else:
            close = False
        if close:
            candidates.add(model)
    return next(iter(candidates)) if len(candidates) == 1 else None


def _odometer_km(raw: str) -> int:
    amount = raw.strip().replace(",", "")
    return int(Decimal(amount.rstrip("k")) * (1_000 if amount.endswith("k") else 1))


def _extract_vehicle_filters(text: str) -> tuple[dict, str]:
    fields = {}
    if match := ODOMETER_RANGE.search(text):
        fields.update(min_km_driven=_odometer_km(match["low"]), max_km_driven=_odometer_km(match["high"]))
        text = text[:match.start()] + " " + text[match.end():]
    elif match := ODOMETER_LIMIT.search(text):
        km = _odometer_km(match["amount"])
        operator = match["op"]
        if operator in ("over", "above", "more than"):
            fields["min_km_driven"] = km + 1
        elif operator == "at least" or match["suffix"] == "more":
            fields["min_km_driven"] = km
        elif operator in ("under", "below", "less than"):
            fields["max_km_driven"] = max(km - 1, 0)
        else:
            fields["max_km_driven"] = km
        text = text[:match.start()] + " " + text[match.end():]

    if match := YEAR_RANGE.search(text):
        fields.update(min_reg_year=int(match[1]), max_reg_year=int(match[2]))
        text = text[:match.start()] + " " + text[match.end():]
    elif match := YEAR_LIMIT.search(text):
        year = int(match["year"])
        operator = match["op"]
        if operator == "after":
            fields["min_reg_year"] = year + 1
        elif operator == "before":
            fields["max_reg_year"] = year - 1
        elif operator in ("since", "from") or match["suffix"] in ("newer", "later") or match["plus"]:
            fields["min_reg_year"] = year
        elif operator in ("up to", "until") or match["suffix"] in ("older", "earlier"):
            fields["max_reg_year"] = year
        else:
            fields.update(min_reg_year=year, max_reg_year=year)
        text = text[:match.start()] + " " + text[match.end():]
    for pattern, sort in SORT_PHRASES:
        if match := re.search(pattern, text):
            fields["sort_by"] = sort
            text = text[:match.start()] + " " + text[match.end():]
            break
    return fields, text


def _rule_based_extract(
    query: str, catalog: Sequence[Tuple[str, str, str]] = ()
) -> Dict[str, Any]:
    """
    High-precision local rule-based extractor for mock/offline testing.
    Uses regex and domain heuristics to parse buyer criteria.
    """
    text = query.lower()
    data: Dict[str, Any] = {
        "buyer_city": None,
        "max_budget_inr": None,
        "min_budget_inr": None,
        "primary_purpose": None,
        "intended_holding_period_years": 1,
        "preferred_transmission": None,
        "preferred_fuel_type": None,
        "preferred_body_type": None,
        "preferred_make": None,
        "preferred_model": None,
        "search_keywords": [],
        "prioritized_features": []
    }

    remaining_age_bounds, text = _extract_remaining_age(text)
    data.update(remaining_age_bounds)

    # 1. City extraction
    cities = set(ALL_KNOWN_CITIES) | {city.lower() for _, _, city in catalog}
    for city in sorted(cities, key=lambda name: (-len(name), name)):
        pattern = r"\b" + re.escape(city) + r"\b"
        if re.search(pattern, text):
            data["buyer_city"] = normalize_city(city).title()
            data["exact_city_match"] = bool(re.search(
                rf"\b(?:(?:only in|in only)\s+{re.escape(city)}|{re.escape(city)}\s+only)\b", text
            ))
            break
    if not data["buyer_city"] and re.search(r"\bncr\b", text):
        data["buyer_city"] = "Delhi"
    city_choices = {city: normalize_city(city).title() for city in cities}
    city_choices.update({"delhi ncr": "Delhi", "ncr": "Delhi"})
    if options := _adjacent_alternatives(normalize(text), city_choices):
        if len(options) > 1:
            data.update(buyer_city=None, buyer_city_options=options)
    if not (data["buyer_city"] or data.get("buyer_city_options")) and re.search(r"\b(?:near me|nearby)\b", text):
        raise InvalidSearchQuery("Enter a city name to search listings near you.")

    # Remove mileage before interpreting price shorthand such as "30k".
    vehicle_filters, text = _extract_vehicle_filters(text)
    data.update(vehicle_filters)
    price_bounds, text = _extract_budget(text)
    data.update(price_bounds)
    if not (data["buyer_city"] or data.get("buyer_city_options")) and (
        unknown_city := re.search(r"\b(?:in|near)\s+([a-z]{3,})(?:\s+please)?[\s.!?]*$", text)
    ):
        city = unknown_city[1]
        if city not in {"india", "stock", "budget", "traffic", "general", "automatic", "manual",
                        "petrol", "diesel", "gasoline", "cng", "hybrid", "electric"}:
            data["buyer_city"] = city.title()
            cities.add(city)

    # 3. Intended holding period / tenure
    # Range check e.g. "1-2 years", "1 to 2 yrs" -> take upper bound (2)
    tenure_range = re.search(r'(\d+)\s*(?:-|to)\s*(\d+)\s*(?:years?|yrs?|yr)\b', text)
    if tenure_range:
        data["intended_holding_period_years"] = int(tenure_range.group(2))
        text = text[:tenure_range.start()] + " " + text[tenure_range.end():]
    else:
        single_tenure = re.search(r'(\d+)\s*(?:years?|yrs?|yr)\b', text)
        if single_tenure:
            data["intended_holding_period_years"] = int(single_tenure.group(1))
            text = text[:single_tenure.start()] + " " + text[single_tenure.end():]
    if not 1 <= data["intended_holding_period_years"] <= 15:
        raise InvalidSearchQuery("Enter a planned ownership period between 1 and 15 years.")

    # 4. Primary purpose
    if any(k in text for k in ["learn", "learner", "learning", "first car", "beginner", "new driver", "scratch"]):
        data["primary_purpose"] = "learner"
    elif any(k in text for k in ["office", "commute", "daily", "traffic", "work"]):
        data["primary_purpose"] = "daily_commute"
    elif any(k in text for k in ["elderly", "parents", "senior", "grandparents", "knee", "tall boy", "easy ingress", "family"]):
        data["primary_purpose"] = "elderly_family"
    elif any(k in text for k in ["rough", "pothole", "bad road", "offroad", "off-road", "ground clearance", "village"]):
        data["primary_purpose"] = "rough_roads"

    # 5. Preferred transmission
    if re.search(r"\b(?:manual|automatic)\s*(?:or|/)\s*(?:manual|automatic)\b", text):
        pass
    elif re.search(r"\b(?:not|no)\s+automatics?\b", text):
        data["preferred_transmission"] = "Manual"
    elif re.search(r"\b(?:not|no)\s+manuals?\b", text):
        data["preferred_transmission"] = "Automatic"
    elif re.search(r"\b(?:automatics?|amt|cvt|dsg|ivt|dct|auto (?:transmission|gearbox))\b", text):
        data["preferred_transmission"] = "Automatic"
    elif any(k in text for k in ["manual", "stick"]):
        data["preferred_transmission"] = "Manual"

    # 6. Preferred fuel type
    fuel_words = {"petrol": "Petrol", "gasoline": "Petrol", "diesel": "Diesel",
                  "cng": "CNG", "hybrid": "Hybrid", "hybrids": "Hybrid",
                  "electric": "Electric", "ev": "Electric", "evs": "Electric"}
    fuel_token = "|".join(fuel_words)
    negative_fuel = (
        rf"\b(?:(?:no|not|without|except|exclude|excluding)\s+(?:(?:a|an)\s+)?"
        rf"|(?:non-))({fuel_token})\b|\b({fuel_token})-free\b"
    )
    data["excluded_fuel_types"] = list(dict.fromkeys(
        fuel_words[prefix or suffix] for prefix, suffix in re.findall(negative_fuel, text)
    ))
    positive_fuel = re.sub(negative_fuel, " ", text)
    fuels = list(dict.fromkeys(fuel_words[match] for match in re.findall(rf"\b({fuel_token})\b", positive_fuel)))
    if len(fuels) > 1 and re.search(rf"\b(?:{fuel_token})\s*(?:or|/)\s*(?:{fuel_token})\b", positive_fuel):
        data["allowed_fuel_types"] = fuels
    elif fuels:
        data["preferred_fuel_type"] = "Hybrid" if "Hybrid" in fuels else fuels[0]
    text = positive_fuel

    # 7. Preferred body type
    body_types = {
        "hatchback": "Hatchback", "hatchbacks": "Hatchback", "sedan": "Sedan", "sedans": "Sedan",
        "suv": "SUV", "suvs": "SUV", "crossover": "SUV", "crossovers": "SUV",
    }
    if options := _adjacent_alternatives(text, body_types):
        data["body_type_options"] = options
    elif re.search(r'\b(?:hatchbacks?|hatch)\b', text):
        data["preferred_body_type"] = "Hatchback"
    elif re.search(r'\bsedans?\b', text):
        data["preferred_body_type"] = "Sedan"
    elif re.search(r'\b(?:suvs?|crossovers?)\b', text):
        data["preferred_body_type"] = "SUV"

    # 8. Prioritized Features extraction
    features_found = []
    excluded_features = []
    feature_only_query = False
    for feature_key, patterns in FEATURE_PATTERNS.items():
        for pat in patterns:
            if match := re.search(pat, text):
                if re.search(r"\b(?:no|not|without|exclude|excluding)\s+(?:(?:a|an)\s+)?$", text[:match.start()]):
                    excluded_features.append(feature_key)
                else:
                    features_found.append(feature_key)
                    feature_only_query |= match.span() == (0, len(text))
                break
    data["prioritized_features"] = features_found
    data["excluded_features"] = excluded_features
    if features_found and (feature_only_query or re.search(r"\b(?:with|must have|needs?)\b", text)) and not re.search(
        r"\b(?:prioriti[sz]\w*|prefer\w*|nice to have)\b", text
    ):
        data["required_features"] = features_found

    # 9. Model and Make extraction
    makes = {normalize(make): make for make, _, _ in catalog}
    makes.update(POPULAR_MAKES)
    normalized_query = normalize(text)
    explicit_make = next((
        makes[key] for key in sorted(makes, key=lambda key: (-len(key), key))
        if contains_phrase(normalized_query, key)
    ), None)

    models = {
        normalize_model(key): (make, model) for key, (make, model) in POPULAR_MODELS.items()
    }
    # Use the inventory spelling in preference to older popular-model aliases.
    for make, model, _ in catalog:
        models[normalize_model(model)] = (make, model)
    models.update({"i20": ("Hyundai", "i20"), "swift dzire": ("Maruti", "Dzire")})
    model_query = normalize_model(text)
    model_query = re.sub(r"\bi10 nios\b", "grand i10 nios", model_query)
    model_names = {
        f"{alias} {name}": (make, model)
        for name, (make, model) in models.items()
        for alias, brand in makes.items()
        if normalize_make(brand) == normalize_make(make)
    }
    model_names.update(models)
    if options := _adjacent_alternatives(model_query, model_names):
        data["model_options"] = options
    for key in sorted(models, key=lambda key: (-len(key), key)):
        make, model = models[key]
        if explicit_make and normalize_make(make) != normalize_make(explicit_make):
            continue
        if key == "city" and not explicit_make and (
            not re.match(r"^city(?:\s|$)", text) or re.match(r"^city\s+(?:car|driving|traffic)", text)
        ):
            continue
        if contains_phrase(model_query, key):
            data["preferred_model"] = model
            data["preferred_make"] = make
            break

    if explicit_make:
        data["preferred_make"] = explicit_make
    if data.get("model_options"):
        data.update(preferred_make=None, preferred_model=None)

    # Preserve unrecognized vehicle names as listing keywords instead of browsing all cars.
    if data["preferred_model"]:
        # Recognized trim codes following the model narrow the title match.
        tail = model_query.partition(key)[2]
        trim = re.match(r"\s+(sx|vxi|lxi|zxi|vdi|ldi|zdi|zeta|delta|alpha|magna|sportz|asta|visia|gt|gtx|htx)\b", tail)
        if trim:
            data["search_keywords"] = [trim[1]]
    elif not (data.get("model_options") or data["primary_purpose"] or features_found or excluded_features):
        remaining = text
        for name in sorted(cities | set(makes), key=len, reverse=True):
            remaining = re.sub(r"\b" + re.escape(name) + r"\b", " ", remaining)
        remaining = re.sub(r"\b\d+(?:\.\d+)?\s*(?:lakhs?|lacs?|l|years?|yrs?)\b", " ", remaining)
        remaining = re.sub(r"\b\d[\d,]{4,}\b", " ", remaining)
        ignored = set(
            "a an the i am me my want need looking look find show search please would like "
            "some any all available used second hand pre owned car cars vehicle vehicles listing "
            "listings inventory browse options recommend live in around near from within to of is for "
            "with and or only under below above over between upto up max budget rs inr less more than "
            "cheap affordable automatic automatics manual manuals amt cvt dsg ivt dct auto transmission gearbox "
            "stick petrol gasoline diesel cng hybrid hybrids electric ev evs fuel hatchback hatchbacks hatch sedan sedans suv suvs "
            "crossover crossovers ncr india nationwide hold keep ownership no not without except exclude "
            "best popular top rated good suitable friendly these those".split()
        )
        if re.search(r"\bcity\s+cars?\b", remaining):
            remaining = re.sub(r"\bcity\b", " ", remaining)
            data["primary_purpose"] = "daily_commute"
        data["search_keywords"] = [word for word in normalize(remaining).split() if word not in ignored]
        if len(data["search_keywords"]) == 1:
            typo = _unique_model_typo(data["search_keywords"][0], models, explicit_make)
            if typo:
                data["preferred_make"], data["preferred_model"] = typo
                data["search_keywords"] = []

    return data


COMMON_TYPOS = {
    "automtic": "automatic", "automic": "automatic", "automaitc": "automatic",
    "autometic": "automatic", "mannual": "manual", "deisel": "diesel",
    "petorl": "petrol", "crusie": "cruise", "camrea": "camera",
    "touchscreeen": "touchscreen", "delih": "delhi", "swfit": "swift",
}


def _correct_spelling(query, catalog, suggestions=None):
    from difflib import SequenceMatcher

    corrections = COMMON_TYPOS.copy()
    if isinstance(suggestions, dict) and suggestions:
        names = [*POPULAR_MAKES, *POPULAR_MODELS, *ALL_KNOWN_CITIES, *FEATURE_PATTERNS]
        names.extend(value for row in catalog for value in row if value)
        terms = set(normalize(" ".join(names)).split())
        terms.update("automatic manual petrol diesel electric hatchback sedan lakh lakhs".split())
        for word, replacement in suggestions.items():
            if not isinstance(replacement, str):
                continue
            word, replacement = word.lower(), replacement.lower()
            if (len(word) >= 4 and word not in terms and replacement in terms
                    and word[:1] == replacement[:1]
                    and SequenceMatcher(None, word, replacement).ratio() >= 0.75):
                corrections.setdefault(word, replacement)
    return re.sub(r"\b[a-zA-Z]+\b", lambda m: corrections.get(m[0].lower(), m[0]), query)


def extract_intent(
    query: str,
    force_mock: bool = False,
    groq_api_key: Optional[str] = None,
    model: Optional[str] = None,
    catalog: Sequence[Tuple[str, str, str]] = ()
) -> UserCarIntent:
    """
    Extracts structured UserCarIntent from natural language query.
    
    Dual-mode operation:
    - If GROQ_API_KEY is available and not force_mock: sends prompt to Groq API
    - If API key is absent, force_mock=True, or API request fails: falls back to rule-based parser.
    """
    clean_query = query.strip()
    corrected_query = _correct_spelling(clean_query, catalog)
    rule_data = _rule_based_extract(corrected_query, catalog)
    api_key = groq_api_key or os.getenv("GROQ_API_KEY")
    selected_model = model or os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL)

    def merge_cloud_intent(parsed_json: dict) -> UserCarIntent:
        interpreted = _correct_spelling(clean_query, catalog, parsed_json.get("spelling_corrections"))
        fields = rule_data if interpreted == corrected_query else _rule_based_extract(interpreted, catalog)
        # The SLM may enrich the recommendation purpose. Hard filters and listing
        # keywords come from the query itself, so cloud output cannot invent bounds.
        purpose = fields["primary_purpose"] or parsed_json.get("primary_purpose")
        if purpose not in ("learner", "daily_commute", "elderly_family", "rough_roads"):
            purpose = None
        return UserCarIntent(**{**fields, "primary_purpose": purpose},
                             raw_query=clean_query, extraction_source="groq_slm")

    # The registration-life grammar is explicit. Keep it separate from the model's
    # interpretation of phrases such as "for 2 years" as an ownership period.
    has_remaining_filter = "min_remaining_years" in rule_data or "max_remaining_years" in rule_data
    if not force_mock and api_key and not has_remaining_filter:
        try:
            logger.info("Attempting SLM extraction via Groq cloud API (%s)...", selected_model)
            if _GROQ_SDK_AVAILABLE:
                client = Groq(api_key=api_key, timeout=4.0, max_retries=0)
                chat_completion = client.chat.completions.create(
                    model=selected_model,
                    messages=[
                        {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                        {"role": "user", "content": clean_query}
                    ],
                    response_format={"type": "json_object"},
                    temperature=0.1
                )
                content = chat_completion.choices[0].message.content
                return merge_cloud_intent(json.loads(content))
            else:
                response = requests.post(
                    GROQ_API_URL,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json"
                    },
                    json={
                        "model": selected_model,
                        "messages": [
                            {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                            {"role": "user", "content": clean_query}
                        ],
                        "response_format": {"type": "json_object"},
                        "temperature": 0.1
                    },
                    timeout=4.0
                )
                if response.status_code == 200:
                    payload = response.json()
                    content = payload["choices"][0]["message"]["content"]
                    return merge_cloud_intent(json.loads(content))
                else:
                    logger.warning(
                        "Groq API returned status %d: %s. Falling back to local parser.",
                        response.status_code, response.text
                    )
        except Exception as exc:
            logger.warning("Groq SLM call failed with error: %s. Falling back to local parser.", exc)

    # Local rule-based fallback
    return UserCarIntent(**rule_data, raw_query=clean_query, extraction_source="rule_based_fallback")
