const byId = (id) => document.getElementById(id);
const pageSize = 9;
const storageKey = "c24_saved";
const number = new Intl.NumberFormat("en-IN");
const price = (amount) => `₹${(amount / 100_000).toFixed(2)} lakh`;
const labelFeature = (name) => name.replaceAll("_", " ");
const capitalizedFeature = (name) => labelFeature(name).replace(/^./, (first) => first.toUpperCase());
const list = (items) => Array.isArray(items) ? items : [];

const sorting = {
    price_asc: (a, b) => a.price_inr - b.price_inr,
    price_desc: (a, b) => b.price_inr - a.price_inr,
    mileage_asc: (a, b) => a.km_driven - b.km_driven,
    year_desc: (a, b) => b.reg_year - a.reg_year,
    year_asc: (a, b) => a.reg_year - b.reg_year,
};

const purposeLabels = {
    learner: "Learning to drive",
    daily_commute: "Daily commute",
    elderly_family: "Family use",
    rough_roads: "Rough roads",
};

const cityAliases = new Map([["gurgaon", "gurugram"], ["new delhi", "delhi"], ["bangalore", "bengaluru"]]);

function cityLabel(value) {
    const normalized = value.toLowerCase().trim().replace(/[^\p{L}\p{N}]+/gu, " ");
    return (cityAliases.get(normalized) ?? normalized).replace(/\b\w/g, (char) => char.toUpperCase());
}

function loadSaved() {
    try {
        const stored = JSON.parse(localStorage.getItem(storageKey) || "{}");
        return new Map(Object.values(stored).filter((car) => (
            car && typeof car.car_id === "string" && typeof car.title === "string" &&
            typeof car.city === "string" && typeof car.body_type === "string"
        )).map((car) => [car.car_id, car]));
    } catch {
        return new Map();
    }
}

const state = {
    query: "",
    view: "browse",
    cars: [],
    totalFound: 0,
    intent: {},
    visible: pageSize,
    saved: loadSaved(),
    error: "",
    invalidQuery: false,
    request: null,
};

function element(tag, className = "", content) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (content != null) node.textContent = content;
    return node;
}

function action(label, callback, className = "") {
    const button = element("button", className, label);
    button.type = "button";
    button.addEventListener("click", callback);
    return button;
}

function safeUrl(value) {
    try {
        const url = new URL(value);
        return ["https:", "http:"].includes(url.protocol) ? url.href : "";
    } catch {
        return "";
    }
}

function carPhoto(car, lazy = true) {
    const photo = element("div", "listing-photo");
    const url = safeUrl(car.image_url);
    if (!url) {
        photo.textContent = "Photo unavailable";
        return photo;
    }
    const image = element("img");
    image.alt = car.title;
    image.loading = lazy ? "lazy" : "eager";
    image.addEventListener("error", () => { photo.textContent = "Photo unavailable"; }, { once: true });
    image.src = url;
    photo.append(image);
    return photo;
}

function setView(view) {
    state.view = view;
    state.visible = pageSize;
    byId("city").value = "";
    render();
}

function toggleSaved(car, button) {
    if (state.saved.has(car.car_id)) state.saved.delete(car.car_id);
    else state.saved.set(car.car_id, car);
    try {
        localStorage.setItem(storageKey, JSON.stringify(Object.fromEntries(state.saved)));
    } catch {
        // Saving remains available for this page when browser storage is disabled.
    }
    if (state.view === "saved") render();
    else {
        updateSaveButton(button, car.car_id);
        updateNav();
    }
}

function updateSaveButton(button, id) {
    const saved = state.saved.has(id);
    const icon = element("span", "save-icon");
    icon.setAttribute("aria-hidden", "true");
    button.replaceChildren(icon, saved ? "Saved" : "Save");
    button.setAttribute("aria-pressed", String(saved));
    button.title = saved ? "Remove from saved cars" : "Save this car";
}

function listingCard(car, showRemaining) {
    const card = element("article", "listing-card");
    const copy = element("div", "listing-copy");
    const title = element("h3", "", car.title);
    title.title = car.title;
    copy.append(
        element("p", "listing-location", `${car.city} · ${car.body_type}`),
        title,
        element("p", "listing-specs", `${number.format(car.km_driven)} km · ${car.fuel_type} · ${car.transmission}`),
    );
    if (list(car.matched_features).length) {
        copy.append(element("p", "feature-match", car.matched_features.map(capitalizedFeature).join(", ")));
    }
    if (showRemaining) {
        copy.append(element("p", "feature-match", `${years(car.remaining_years)} of registration life remaining`));
    }
    copy.append(element("p", "listing-price", price(car.price_inr)));
    const actions = element("div", "listing-actions");
    const save = action("", () => toggleSaved(car, save));
    updateSaveButton(save, car.car_id);
    actions.append(action("View details", () => showDetails(car)), save);
    card.append(carPhoto(car), copy, actions);
    return card;
}

function showDetails(car) {
    const details = byId("details");
    const body = byId("details-body");
    body.replaceChildren(
        element("h3", "", car.title),
        element("p", "detail-caption", `${car.city} · ${car.reg_year} · ${car.rto_code} · ${number.format(car.km_driven)} km`),
        carPhoto(car, false),
    );
    const specs = element("p");
    specs.append(element("strong", "", price(car.price_inr)), ` · ${car.fuel_type} · ${car.transmission}`);
    body.append(specs);
    const url = safeUrl(car.cars24_url);
    if (url) {
        const link = element("a", "primary", "Open CARS24 listing ↗");
        link.href = url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        body.append(link);
    }
    if (car.badge) body.append(element("p", "detail-caption", `Registration estimate · ${car.badge}`));
    if (car.regulatory_warning) body.append(element("p", "detail-warning", car.regulatory_warning));
    if (car.resale_forecast) {
        const forecast = car.resale_forecast;
        const resale = element("p");
        resale.append(element("strong", "", "Estimated resale"),
            ` · ${price(forecast.estimated_resale_inr)} after ${years(forecast.holding_period_years)}`);
        body.append(resale);
    }
    if (list(car.features).length) {
        body.append(element("strong", "", "Listed features"),
            element("p", "", car.features.map(capitalizedFeature).join(", ")));
    }
    if (car.inspection_summary) {
        const inspection = car.inspection_summary;
        const report = element("details");
        report.append(element("summary", "", "Inspection summary"), element("p", "", `App grade: ${inspection.overall_rating}`));
        const notes = element("ul");
        for (const item of [...list(inspection.highlights), ...list(inspection.maintenance_flags)]) {
            notes.append(element("li", "", item));
        }
        if (notes.childElementCount) report.append(notes);
        body.append(report);
    } else {
        body.append(element("p", "", "Condition unknown: inspection report unavailable."));
    }
    details.showModal();
}

function years(value) {
    return `${value} ${value === 1 ? "year" : "years"}`;
}

function rangeTag(low, high, format) {
    if (low != null && high != null) return low === high ? format(low) : `${low}–${format(high)}`;
    if (low != null) return `From ${format(low)}`;
    if (high != null) return `Up to ${format(high)}`;
    return "";
}

function intentTags(intent) {
    const tags = [
        intent.preferred_model || intent.preferred_make,
        intent.preferred_body_type,
        intent.condition_grade && `${intent.condition_grade} condition`,
        intent.preferred_transmission,
        intent.preferred_fuel_type,
        intent.buyer_city,
        intent.max_budget_inr != null && `${intent.max_budget_exclusive ? "Below" : "Up to"} ${price(intent.max_budget_inr)}`,
        intent.min_budget_inr != null && `${intent.min_budget_exclusive ? "Above" : "From"} ${price(intent.min_budget_inr)}`,
        purposeLabels[intent.primary_purpose],
    ];
    if (intent.intended_holding_period_years > 1) tags.push(`${intent.intended_holding_period_years}-year ownership`);
    const min = intent.min_remaining_years;
    const max = intent.max_remaining_years;
    const age = min != null && max == null ? `At least ${years(min)}` : rangeTag(min, max, years);
    if (age) tags.push(`${age} remaining`);
    tags.push(rangeTag(intent.min_reg_year, intent.max_reg_year, String));
    tags.push(rangeTag(intent.min_km_driven, intent.max_km_driven, (value) => `${value} km`));
    for (const options of [intent.allowed_fuel_types, intent.body_type_options, intent.buyer_city_options,
        list(intent.model_options).map((pair) => pair[1])]) {
        if (list(options).length) tags.push(options.join(" or "));
    }
    tags.push(...list(intent.excluded_fuel_types).map((fuel) => `Exclude ${fuel}`));
    tags.push(...list(intent.excluded_features).map((feature) => `Exclude ${labelFeature(feature)}`));
    const required = list(intent.required_features);
    for (const feature of list(intent.prioritized_features)) {
        tags.push(`${required.includes(feature) ? "Require" : "Prioritise"} ${labelFeature(feature)}`);
    }
    return tags.filter(Boolean);
}

function updateNav() {
    byId("browse").setAttribute("aria-pressed", String(state.view === "browse"));
    byId("saved").setAttribute("aria-pressed", String(state.view === "saved"));
    byId("saved").textContent = `Saved (${state.saved.size})`;
}

function filteredCars(cars) {
    const cityFilter = byId("city");
    const selected = cityFilter.value;
    const cities = Array.from(new Set(cars.map((car) => cityLabel(car.city)))).sort();
    cityFilter.replaceChildren(new Option("All cities", ""), ...cities.map((city) => new Option(city, city)));
    if (cities.includes(selected)) cityFilter.value = selected;
    const result = cityFilter.value ? cars.filter((car) => cityLabel(car.city) === cityFilter.value) : [...cars];
    const sorter = sorting[byId("sort").value];
    if (sorter) result.sort(sorter);
    else if (state.intent.sort_by && state.view === "browse") {
        result.sort((a, b) => b.match_score - a.match_score || a.price_inr - b.price_inr);
    }
    return result;
}

function emptyBlock(title, description, button) {
    const block = element("div", "empty");
    block.append(element("h3", "", title), element("p", "", description));
    if (button) block.append(button);
    return block;
}

function render() {
    updateNav();
    const browsing = state.view === "browse";
    const loading = browsing && state.request !== null;
    const cars = filteredCars(browsing ? state.cars : Array.from(state.saved.values()));
    byId("results-title").textContent = browsing ? "Used car inventory" : "Saved cars";
    byId("count").textContent = loading ? "" : `${number.format(cars.length)} ${cars.length === 1 ? "car" : "cars"}`;
    byId("active-search").hidden = !browsing || !state.query;
    byId("query").textContent = state.query;
    byId("intent-tags").replaceChildren(...intentTags(state.intent).map((tag) => element("span", "", tag)));

    const target = byId("results");
    target.setAttribute("aria-busy", String(loading));
    const pagination = byId("pagination");
    pagination.hidden = true;
    if (loading) {
        const message = element("p", "loading", "Searching inventory…");
        message.setAttribute("role", "status");
        target.replaceChildren(message);
    } else if (browsing && state.error) {
        const block = emptyBlock(state.invalidQuery ? "Check your search" : "The inventory could not be loaded",
            state.error, state.invalidQuery ? null : action("Retry search", () => runSearch(state.query)));
        block.setAttribute("role", "alert");
        target.replaceChildren(block);
    } else if (!cars.length && browsing) {
        const description = state.intent.max_remaining_years != null
            ? "Try allowing more years of remaining registration life or clearing another filter."
            : state.intent.min_budget_inr != null
                ? "Try lowering your minimum price or clearing another filter."
                : "Try a different model, raise your budget, or choose another city.";
        target.replaceChildren(emptyBlock("No matching cars", description, action("Browse all cars", () => runSearch(""))));
    } else if (!cars.length) {
        target.replaceChildren(emptyBlock("Your shortlist is empty", "Save cars from the inventory to keep them here while you browse.",
            action("Browse inventory", () => setView("browse"))));
    } else {
        const showRemaining = browsing && (state.intent.min_remaining_years != null || state.intent.max_remaining_years != null);
        const visible = cars.slice(0, state.visible);
        const grid = element("div", "card-grid");
        grid.append(...visible.map((car) => listingCard(car, showRemaining)));
        target.replaceChildren(grid);
        pagination.hidden = false;
        byId("page-count").textContent = `Showing ${number.format(visible.length)} of ${number.format(cars.length)} cars`;
        if (browsing && state.totalFound > state.cars.length) {
            byId("page-count").textContent += ` · ${number.format(state.totalFound)} total matches. Refine your search to see other cars.`;
        }
        byId("more").hidden = visible.length >= cars.length;
    }
}

function chatMessage(role, message) {
    const messages = byId("messages");
    messages.append(element("p", role, message));
    while (messages.childElementCount > 8) messages.firstElementChild.remove();
    messages.hidden = false;
    messages.scrollTop = messages.scrollHeight;
}

async function runSearch(input, fromChat = false) {
    const query = input.trim();
    state.request?.abort();
    const request = new AbortController();
    Object.assign(state, { query, view: "browse", cars: [], totalFound: 0, intent: {}, visible: pageSize, error: "", invalidQuery: false, request });
    byId("search-input").value = query;
    byId("city").value = "";
    if (fromChat) chatMessage("user", query);
    render();

    // A request identity check prevents a slower, superseded search from overwriting newer results.
    const timeout = window.setTimeout(() => request.abort(), 15_000);
    let reply;
    try {
        const response = await fetch("/api/v1/search", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ query: query || "All cars", force_mock: !query }),
            signal: request.signal,
        });
        if (state.request !== request) return;
        if (response.status === 429) {
            state.error = "Too many searches. Wait a minute and try again.";
            return;
        }
        const data = await response.json();
        if (state.request !== request) return;
        if ((response.status === 400 || response.status === 422) && typeof data.detail === "string") {
            Object.assign(state, { error: data.detail, invalidQuery: true });
        } else if (!response.ok || !Array.isArray(data.cars)) {
            throw new Error("Unexpected search response");
        } else {
            state.cars = data.cars;
            state.totalFound = data.total_found ?? data.cars.length;
            state.intent = data.intent || {};
            if (state.intent.sort_by && sorting[state.intent.sort_by]) byId("sort").value = state.intent.sort_by;
            reply = data.summary;
        }
    } catch {
        if (state.request !== request) return;
        state.error = "Please try again.";
    } finally {
        window.clearTimeout(timeout);
        if (state.request === request) {
            state.request = null;
            if (fromChat) chatMessage("assistant",
                reply || state.error || "I couldn't load the inventory. Please try again.");
            render();
        }
    }
}

function toggleAssistant(open) {
    byId("assistant").hidden = !open;
    byId("ask").setAttribute("aria-expanded", String(open));
    if (open) byId("assistant-input").focus();
}

byId("search-form").addEventListener("submit", (event) => {
    event.preventDefault();
    runSearch(byId("search-input").value);
});
byId("quick-search").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-query]");
    if (button) runSearch(button.dataset.query);
});
byId("browse").addEventListener("click", () => setView("browse"));
byId("saved").addEventListener("click", () => setView("saved"));
byId("clear").addEventListener("click", () => runSearch(""));
for (const id of ["city", "sort"]) {
    byId(id).addEventListener("change", () => {
        state.visible = pageSize;
        render();
    });
}
byId("more").addEventListener("click", () => {
    state.visible += pageSize;
    render();
});
byId("ask").addEventListener("click", () => toggleAssistant(byId("assistant").hidden));
byId("assistant-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const input = byId("assistant-input");
    if (!input.value.trim()) return;
    runSearch(input.value, true);
    input.value = "";
});
document.addEventListener("click", (event) => {
    if (!byId("assistant").hidden && !event.target.closest(".assistant")) toggleAssistant(false);
});
document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !byId("assistant").hidden && !byId("details").open) {
        toggleAssistant(false);
        byId("ask").focus();
    }
});

runSearch("");
