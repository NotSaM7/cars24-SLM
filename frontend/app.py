"""Streamlit frontend for browsing and searching the Cars24 inventory."""

import base64
from html import escape
import logging
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

import requests
import streamlit as st

FRONTEND = Path(__file__).resolve().parent
ROOT = str(FRONTEND.parent)
if ROOT in sys.path:
    sys.path.remove(ROOT)
sys.path.insert(0, ROOT)
if "app" in sys.modules and not hasattr(sys.modules["app"], "__path__"):
    del sys.modules["app"]

from app.services.search import search_by_query
from app.services.extractor import InvalidSearchQuery
from app.core.search_text import normalize_city

API_URL = os.getenv("CARS24_API_URL")
PAGE_SIZE = 9
QUICK_SEARCHES = (
    ("under_5_lakh", "Under ₹5 lakh", "Cars under 5 lakh"),
    ("automatic", "Automatic", "Automatic cars"),
    ("suvs", "SUVs", "SUVs"),
    ("first_car", "First car", "A first car for learning under 5 lakh"),
)
SORT_OPTIONS = {
    "Best match": None,
    "Price: low to high": lambda car: car["price_inr"],
    "Price: high to low": lambda car: -car["price_inr"],
    "Lowest mileage": lambda car: car["km_driven"],
    "Newest first": lambda car: -car["reg_year"],
    "Oldest first": lambda car: car["reg_year"],
}
QUERY_SORT_LABELS = {
    "price_asc": "Price: low to high", "price_desc": "Price: high to low",
    "mileage_asc": "Lowest mileage", "year_desc": "Newest first", "year_asc": "Oldest first",
}
INTENT_LABELS = {
    "learner": "Learning to drive",
    "daily_commute": "Daily commute",
    "elderly_family": "Family use",
    "rough_roads": "Rough roads",
}
st.set_page_config(page_title="Cars24 Car Finder", layout="wide", page_icon="🚙")
STATE = st.session_state


@st.cache_data(show_spinner=False)
def hero_photo():
    return base64.b64encode((FRONTEND / "assets" / "curvv.webp").read_bytes()).decode("ascii")


def fetch_results(query):
    if API_URL:
        try:
            response = requests.post(
                API_URL, json={"query": query or "All cars", "force_mock": not query},
                timeout=7,
            )
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError):
            logging.getLogger(__name__).warning("Search API unavailable. Using local inventory.")
    return search_by_query(query or "All cars", force_mock=not query).model_dump()


def queue_search(query=None, *, source="main"):
    if query is None:
        query = STATE.get("assistant_input" if source == "assistant" else "search_input", "")
    query = query.strip()
    if not query and source == "assistant":
        return
    STATE.update(
        pending_search=(query, source),
        view="browse",
        search_input=query,
        visible=PAGE_SIZE,
    )
    STATE.pop("listing_city", None)


def set_view(view):
    STATE.update(view=view, visible=PAGE_SIZE)
    STATE.pop("listing_city", None)


def toggle_saved(car):
    car_id = car["car_id"]
    if car_id in STATE.saved:
        del STATE.saved[car_id]
    else:
        STATE.saved[car_id] = car


def show_more():
    STATE.visible += PAGE_SIZE


def reset_page():
    STATE.visible = PAGE_SIZE


def safe_url(value):
    try:
        parsed = urlsplit(value or "")
    except ValueError:
        return ""
    return value if parsed.scheme in {"https", "http"} and parsed.hostname else ""


def price_label(price):
    return f"₹{price / 100_000:.2f} lakh"


def intent_tags(intent):
    maximum_label = "Below" if intent.get("max_budget_exclusive") else "Up to"
    minimum_label = "Above" if intent.get("min_budget_exclusive") else "From"
    tags = [
        intent.get("preferred_model") or intent.get("preferred_make"),
        intent.get("preferred_body_type"),
        intent.get("preferred_transmission"),
        intent.get("preferred_fuel_type"),
        intent.get("buyer_city"),
        f"{maximum_label} {price_label(intent['max_budget_inr'])}" if intent.get("max_budget_inr") is not None else None,
        f"{minimum_label} {price_label(intent['min_budget_inr'])}" if intent.get("min_budget_inr") is not None else None,
        INTENT_LABELS.get(intent.get("primary_purpose")),
    ]
    if intent.get("intended_holding_period_years", 1) > 1:
        tags.append(f"{intent['intended_holding_period_years']}-year ownership")
    minimum = intent.get("min_remaining_years")
    maximum = intent.get("max_remaining_years")
    if minimum is not None and minimum == maximum:
        tags.append(f"{minimum} {'year' if minimum == 1 else 'years'} remaining")
    elif minimum is not None and maximum is not None:
        tags.append(f"{minimum}–{maximum} years remaining")
    elif maximum is not None:
        tags.append(f"Up to {maximum} {'year' if maximum == 1 else 'years'} remaining")
    elif minimum is not None:
        tags.append(f"At least {minimum} {'year' if minimum == 1 else 'years'} remaining")
    for low_key, high_key, unit in (
        ("min_reg_year", "max_reg_year", ""),
        ("min_km_driven", "max_km_driven", " km"),
    ):
        low, high = intent.get(low_key), intent.get(high_key)
        if low is not None and high is not None:
            tags.append(f"{low}{unit}" if low == high else f"{low}–{high}{unit}")
        elif low is not None:
            tags.append(f"From {low}{unit}")
        elif high is not None:
            tags.append(f"Up to {high}{unit}")
    if fuels := intent.get("allowed_fuel_types"):
        tags.append(" or ".join(fuels))
    if bodies := intent.get("body_type_options"):
        tags.append(" or ".join(bodies))
    if cities := intent.get("buyer_city_options"):
        tags.append(" or ".join(cities))
    if models := intent.get("model_options"):
        tags.append(" or ".join(model for _, model in models))
    tags.extend(f"Exclude {fuel}" for fuel in intent.get("excluded_fuel_types", []))
    required = intent.get("required_features", [])
    tags.extend(f"Exclude {feature.replace('_', ' ')}" for feature in intent.get("excluded_features", []))
    for feature in intent.get("prioritized_features", []):
        prefix = "Require" if feature in required else "Prioritise"
        tags.append(f"{prefix} {feature.replace('_', ' ')}")
    return [str(tag) for tag in tags if tag]


def listing_photo(car):
    url = safe_url(car.get("image_url"))
    if not url:
        return '<div class="listing-photo">Photo unavailable</div>'
    return (
        '<div class="listing-photo">'
        f'<img src="{escape(url)}" alt="{escape(car["title"])}" loading="lazy">'
        "</div>"
    )


def listing_markup(car, show_remaining=False):
    full_title = car["title"]
    specs = f'{car["km_driven"]:,} km · {car["fuel_type"]} · {car["transmission"]}'
    features = ", ".join(feature.replace("_", " ").capitalize() for feature in car.get("matched_features", []))
    feature_text = f'<p class="feature-match">{escape(features)}</p>' if features else ""
    remaining_text = ""
    if show_remaining:
        years = car["remaining_years"]
        unit = "year" if years == 1 else "years"
        remaining_text = f'<p class="feature-match">{years} {unit} of registration life remaining</p>'
    return (
        listing_photo(car)
        + '<div class="listing-copy">'
        + f'<p class="listing-location">{escape(car["city"])} <span>·</span> {escape(car["body_type"].upper())}</p>'
        + f'<h3 title="{escape(full_title)}">{escape(full_title)}</h3>'
        + f'<p class="listing-specs">{escape(specs)}</p>'
        + f'{feature_text}{remaining_text}<p class="listing-price">{price_label(car["price_inr"])}</p>'
        + "</div>"
    )


@st.dialog("Car details", width="large")
def show_details(car):
    st.subheader(car["title"])
    st.caption(
        f'{car["city"]} · {car["reg_year"]} · {car["rto_code"]} · '
        f'{car["km_driven"]:,} km · ID: {car["car_id"]}'
    )
    st.markdown(listing_photo(car), unsafe_allow_html=True)
    st.markdown(
        f'**{price_label(car["price_inr"])}** · {car["fuel_type"]} · '
        f'{car["transmission"]} · {car["body_type"]}'
    )
    if badge := car.get("badge"):
        st.caption(f"Registration estimate · {badge}")
    if warning := car.get("regulatory_warning"):
        st.warning(warning)
    if resale := car.get("resale_forecast"):
        st.markdown(
            f'**Estimated resale** · {price_label(resale["estimated_resale_inr"])} '
            f'({resale["retained_value_pct"]}% retained) after {resale["holding_period_years"]} year(s) '
            f'· ~₹{resale["monthly_depreciation_inr"]:,}/mo depreciation'
        )
        if liq := resale.get("liquidity_label"):
            st.caption(liq)
    if reasons := car.get("match_reasons"):
        with st.expander("Why this car fits", expanded=True):
            for reason in reasons:
                st.write("•", reason)
    if features := car.get("features"):
        st.markdown("**Listed features**")
        st.write(", ".join(feature.replace("_", " ").capitalize() for feature in features))
    if inspection := car.get("inspection_summary"):
        with st.expander("Inspection summary"):
            st.write(inspection["overall_rating"])
            for item in inspection.get("highlights", []) + inspection.get("maintenance_flags", []):
                st.write("•", item)
    with st.expander("Book test drive / request callback"):
        with st.form(f'inquiry_{car["car_id"]}', clear_on_submit=True):
            buyer_name = st.text_input("Your name", placeholder="e.g. Rahul Sharma")
            buyer_phone = st.text_input("Phone number", placeholder="e.g. +91 98XXXXXX10")
            if st.form_submit_button("Request callback", type="primary", width="stretch"):
                if buyer_name.strip() and buyer_phone.strip():
                    STATE.setdefault("inquiries", []).append({
                        "car_id": car["car_id"],
                        "title": car["title"],
                        "name": buyer_name.strip(),
                        "phone": buyer_phone.strip(),
                    })
                    st.success("Callback requested! Our team will reach out shortly.")
                else:
                    st.error("Please enter both your name and phone number.")


for key, value in {
    "view": "browse", "saved": {}, "visible": PAGE_SIZE, "query": "", "history": []
}.items():
    STATE.setdefault(key, value)

css = (FRONTEND / "styles.css").read_text(encoding="utf-8-sig")
st.markdown(
    f'<style>:root{{--hero-photo:url("data:image/webp;base64,{hero_photo()}")}}{css}</style>',
    unsafe_allow_html=True,
)

with st.container(key="topbar", horizontal=True, horizontal_alignment="distribute",
                  vertical_alignment="center"):
    st.markdown(
        '<div class="brand"><span class="brand-mark">24</span>'
        '<span class="brand-name">CARS24<small>CAR FINDER</small></span></div>',
        unsafe_allow_html=True,
    )
    with st.container(key="nav", horizontal=True, vertical_alignment="center"):
        st.button("Browse cars", key="browse", type="tertiary", on_click=set_view, args=("browse",))
        st.button(
            f"Saved ({len(STATE.saved)})", key="nav_saved", type="tertiary",
            on_click=set_view, args=("saved",),
        )
        assistant = st.popover("Ask AI", icon=":material/auto_awesome:", key="assistant")

with st.container(key="hero"):
    st.markdown(
        '<div class="hero-copy"><p class="hero-kicker"><span></span> USED CAR SEARCH</p>'
        '<h1>Find a car that<br><em>fits your life.</em></h1>'
        '<p class="hero-description">Search by model, budget or the way you drive.</p></div>',
        unsafe_allow_html=True,
    )
    with st.form("search", border=False):
        field, submit = st.columns([4, 1], gap="small", vertical_alignment="center")
        with field:
            st.text_input("Search cars", key="search_input",
                          placeholder="Try ‘Swift under ₹6 lakh’ or ‘automatic in Delhi’",
                          label_visibility="collapsed")
        with submit:
            st.form_submit_button("Search", icon=":material/search:", type="primary",
                                  width="stretch", on_click=queue_search)
    st.markdown('<div class="hero-credit">Tata Curvv <span>·</span> Inventory photo</div>',
                unsafe_allow_html=True)

with st.container(key="quick_search", horizontal=True, vertical_alignment="center"):
    st.markdown('<span class="quick-label">Quick searches</span>', unsafe_allow_html=True)
    for key, label, query in QUICK_SEARCHES:
        st.button(label, key=f"quick_{key}", on_click=queue_search, args=(query,))

pending = STATE.pop("pending_search", None)
if pending or "search_results" not in STATE:
    query, source = pending or ("", "initial")
    STATE.query = query
    STATE.error = False
    STATE.query_error = ""
    try:
        with st.spinner("Searching inventory…"):
            STATE.search_results = fetch_results(query)
        if sort := QUERY_SORT_LABELS.get(STATE.search_results.get("intent", {}).get("sort_by")):
            STATE.sort_by = sort
    except InvalidSearchQuery as exc:
        STATE.search_results = {}
        STATE.query_error = str(exc)
    except Exception:
        logging.getLogger(__name__).exception("Could not load inventory")
        STATE.search_results = {}
        STATE.error = True
    if source == "assistant":
        reply = STATE.query_error or STATE.search_results.get("summary") or "I couldn’t load the inventory. Please try again."
        STATE.history.extend((("user", query), ("assistant", reply)))

with assistant:
    st.markdown("### Car search assistant")
    st.caption("Describe what you need. Your search will update the cars on this page.")
    if STATE.history:
        with st.container(height=190, border=False):
            for role, message in STATE.history[-8:]:
                with st.chat_message(role):
                    st.write(message)
    with st.form("assistant_form", clear_on_submit=True, border=False):
        st.text_input("Ask about a car", key="assistant_input", label_visibility="collapsed",
                      placeholder="Automatic for commuting under ₹8 lakh")
        st.form_submit_button("Send", type="primary", width="stretch",
                              on_click=queue_search, kwargs={"source": "assistant"})

browsing = STATE.view == "browse"
data = STATE.search_results
intent = data.get("intent", {})
show_remaining = browsing and any(intent.get(key) is not None for key in (
    "min_remaining_years", "max_remaining_years"
))
cars = data.get("cars", []) if browsing else list(STATE.saved.values())
cities = sorted({normalize_city(car["city"]).title() for car in cars})
with st.container(key="results"):
    heading, location, sort = st.columns([2.4, 1, 1], gap="medium", vertical_alignment="bottom")
    with location:
        city = st.selectbox("Listing city", ["All cities", *cities], key="listing_city",
                            on_change=reset_page)
    with sort:
        sort_by = st.selectbox("Sort by", list(SORT_OPTIONS), key="sort_by", on_change=reset_page)
    if city != "All cities":
        cars = [car for car in cars if normalize_city(car["city"]) == normalize_city(city)]
    if sort_key := SORT_OPTIONS[sort_by]:
        cars = sorted(cars, key=sort_key)
    with heading:
        title = "Used car inventory" if browsing else "Saved cars"
        count = len(cars)
        count_text = f'{count:,} {"car" if count == 1 else "cars"}'
        st.markdown(
            f'<div class="results-title"><h2>{title}</h2><span>{count_text}</span></div>',
            unsafe_allow_html=True,
        )

    if browsing and STATE.query:
        tags = "".join(f"<span>{escape(tag)}</span>" for tag in intent_tags(intent))
        with st.container(key="active_search", horizontal=True, vertical_alignment="center",
                          horizontal_alignment="distribute"):
            st.markdown(
                f'<div class="query-context"><p>Results for <strong>{escape(STATE.query)}</strong></p>'
                f'<div class="intent-tags">{tags}</div></div>',
                unsafe_allow_html=True,
            )
            st.button("Clear search", key="clear_search", type="tertiary",
                      on_click=queue_search, args=("",))

    if browsing and STATE.get("query_error"):
        st.warning(STATE.query_error)
    elif browsing and STATE.error:
        st.error("The inventory could not be loaded. Please try again.")
        st.button("Retry search", on_click=queue_search, args=(STATE.query,))
    elif not cars:
        with st.container(key="empty"):
            if browsing:
                st.subheader("No matching cars")
                if intent.get("max_remaining_years") is not None:
                    st.write("Try allowing more years of remaining registration life or clearing another filter.")
                elif intent.get("min_budget_inr") is not None:
                    st.write("Try lowering your minimum price or clearing another filter.")
                else:
                    st.write("Try a different model, raise your budget, or choose another city.")
                st.button("Browse all cars", on_click=queue_search, args=("",))
            else:
                st.subheader("Your shortlist is empty")
                st.write("Save cars from the inventory to keep them here while you browse.")
                st.button("Browse inventory", on_click=set_view, args=("browse",))
    else:
        visible = cars[:STATE.visible]
        with st.container(key="card_grid"):
            for start in range(0, len(visible), 3):
                columns = st.columns(3, gap="medium")
                for column, car in zip(columns, visible[start:start + 3]):
                    with column, st.container(key=f'listing_{car["car_id"]}'):
                        st.markdown(listing_markup(car, show_remaining), unsafe_allow_html=True)
                        with st.container(key=f'actions_{car["car_id"]}', horizontal=True):
                            if st.button("View details", key=f'details_{car["car_id"]}'):
                                show_details(car)
                            saved = car["car_id"] in STATE.saved
                            st.button(
                                "Saved" if saved else "Save", key=f'save_{car["car_id"]}',
                                icon=":material/bookmark:" if saved else ":material/bookmark_border:",
                                help="Remove from saved cars" if saved else "Save this car",
                                on_click=toggle_saved, args=(car,),
                            )
        with st.container(key="pagination", horizontal=True, horizontal_alignment="center",
                          vertical_alignment="center"):
            st.caption(f"Showing {len(visible):,} of {len(cars):,} cars")
            if len(visible) < len(cars):
                st.button("Load more", key="load_more", on_click=show_more)

st.markdown('<footer class="page-footer">Cars24 Car Finder <span>·</span> Inventory snapshot</footer>',
            unsafe_allow_html=True)
