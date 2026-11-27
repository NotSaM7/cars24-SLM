# 🚗 Cars24 SLM Discovery & Regulatory Recommendation Engine

An intelligent, domain-grounded Small Language Model (SLM) discovery engine tailored for used car buyers in India. It translates unstructured natural language queries into verified, compliant vehicle recommendations while enforcing strict statutory age caps, predicting compound resale depreciation, and translating complex 140-point technical inspections into plain English.

---

## 🌟 Key Capabilities

1. **SLM Intent Extractor (Dual-Mode)**:
   - Cloud SLM inference via **Groq API** (`llama-3.2-3b-preview` / `llama-3.1-8b-instant`) with JSON structured output.
   - High-precision local regex/heuristic fallback mode for instantaneous offline testing without API keys.
2. **Delhi-NCR Statutory Rule Engine**:
   - Enforces **National Green Tribunal (NGT)** orders (strict 10-year age cap on Diesels, 15-year cap on Petrol/CNG).
   - Detects tenure conflicts (e.g., rejecting an 8-year-old diesel in NCR if buyer intends to hold for 3 years).
   - Enforces Central Motor Vehicles Rules (CMVR) 15-year baseline validity for non-NCR states.
3. **Compound Resale & TCO Predictor**:
   - Computes expected resale value after planned ownership tenure using liquidity-based compound depreciation (~9% for High, ~12% for Moderate, ~15% for Niche).
   - Calculates monthly depreciation burn rate (TCO) and liquidity velocity (*"Sellable in < 7 days"*).
4. **140-Point Technical Inspection Summarizer**:
   - Translates raw checkmarks into mechanic verdicts (`Certified Mint`, `Mechanically Sound`, `Service Advised`).
   - Flags upcoming maintenance costs (e.g. *“Tyre life is at 40% — budget ₹7,000 for front tyres in 6 months”*).
5. **Feature-Level Intelligence**:
   - Detects prioritized tech features (push-button start, rear camera, touchscreen, cruise control, paddle shifters).
   - Awards a **+25 relevance score boost** to matching vehicles and renders visual feature match badges.
6. **Direct Cars24 Deep-Links**:
   - Every recommendation links directly to verified Cars24 vehicle product detail pages with real-time specs.

---

## 🏛️ System Architecture

```mermaid
flowchart TD
    User(["👤 User Natural Language Query"]) --> UI["💻 Streamlit Web UI (frontend/app.py)"]
    UI -->|HTTP POST| API["⚡ FastAPI REST Gateway (app/main.py)"]
    
    subgraph CoreEngine ["Cars24 SLM Intelligence Core"]
        API --> Extractor["🧠 Intent Extractor (app/services/extractor.py)<br/>• Groq Llama-3.2-3B Cloud SLM<br/>• Local Rule-Based Fallback"]
        Extractor --> Intent["📋 Structured UserCarIntent"]
        
        Intent --> Search["🔍 Search & Ranking Service (app/services/search.py)"]
        
        Search --> Rules["⚖️ Regulatory Engine (app/core/rules.py)<br/>• Delhi-NCR NGT 10-Yr Diesel Cap<br/>• CMVR Non-NCR 15-Yr Rule<br/>• Tenure Conflict Validator"]
        
        Search --> DB[("🗄️ Cars24 Inventory DB (SQLite)<br/>• Specs, RTO, 140-Pt Inspection<br/>• Resale Liquidity & Feature JSON")]
        
        Search --> Analytics["📊 Analytics Engine (app/core/analytics.py)<br/>• Compound Depreciation & TCO<br/>• Inspection Summarizer & Maintenance Flags"]
    end
    
    Search --> Response["📦 Enriched SearchResponse<br/>• Ranked Vehicle Cards<br/>• NGT Badges & Excluded Cars<br/>• Resale Forecast & Cars24 URLs"]
    Response --> API
    API --> UI
```

---

## 🚀 Quickstart & One-Line Commands

### 1. Installation

```powershell
# Clone the repository and enter directory
cd "c:\Users\swaya\Downloads\Cars24 SLM"

# Install all dependencies
python -m pip install -r requirements.txt
```

### 2. Launch the FastAPI REST Backend

```powershell
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
*(Or `uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload` if your Python Scripts folder is in PATH)*

* Interactive Swagger UI docs: [http://localhost:8000/docs](http://localhost:8000/docs)
* OpenAPI JSON schema: [http://localhost:8000/openapi.json](http://localhost:8000/openapi.json)
* Health check: [http://localhost:8000/api/v1/health](http://localhost:8000/api/v1/health)

### 3. Launch the Conversational Web UI

In a new terminal window:
```powershell
python -m streamlit run frontend/app.py
```
*(Or directly: `python frontend/app.py` or `streamlit run frontend/app.py`)*

* Web App URL: [http://localhost:8501](http://localhost:8501)
* Features one-click Quick Prompt chips and rich vehicle product cards.

### 4. Real Cars24 Inventory Scraping & Ingestion

Scrape live vehicle listings directly from Cars24 catalog pages across India without API keys:

```powershell
# Scrape live cars across Delhi & Noida and ingest into inventory.db + CSV + JSON
python data/scrape_cars24.py --cities delhi,noida --limit 10

# Scrape multi-city inventory (Delhi, Gurugram, Mumbai, Bengaluru, Jaipur)
python data/scrape_cars24.py --cities delhi,gurgaon,mumbai,bengaluru,jaipur --limit 15

# Export to JSON & CSV only (without modifying database)
python data/scrape_cars24.py --cities delhi --limit 20 --no-db
```

---

## 📡 API Request Examples (cURL)

### 1. Learner Car in Noida (Under ₹4 Lakhs for 1–2 Years)
```bash
curl -X POST "http://localhost:8000/api/v1/search" \
     -H "Content-Type: application/json" \
     -d '{
       "query": "I live in Noida, need a car for 1-2 years to learn driving under 4L",
       "force_mock": true
     }'
```
* **Result**: Recommends compliant petrol hatchbacks (Alto 800, Grand i10, Wagon R) with NGT validity badges and excludes expired NCR diesels.

### 2. Feature-Prioritized Query (Push-Button Start)
```bash
curl -X POST "http://localhost:8000/api/v1/search" \
     -H "Content-Type: application/json" \
     -d '{
       "query": "want a car with 1-2 years age and push start button is my prioritized requirement",
       "force_mock": true
     }'
```
* **Result**: Boosts Baleno Zeta AT and Honda City CVT (+25 score) and attaches `✅ Matched your prioritized requirement: Push-Button Start & Smart Key`.

### 3. Delhi Diesel Tenure Conflict Check
```bash
curl -X POST "http://localhost:8000/api/v1/search" \
     -H "Content-Type: application/json" \
     -d '{
       "query": "I live in Delhi, need a diesel SUV under 7L for 3 years",
       "force_mock": true
     }'
```
* **Result**: 2018 Brezza Diesel (2 years left) is rejected because tenure (3 years) exceeds statutory NCR life.

### 4. Standalone Intent Parsing
```bash
curl -X POST "http://localhost:8000/api/v1/intent" \
     -H "Content-Type: application/json" \
     -d '{
       "query": "Looking for an automatic car in Delhi for daily office commute within 8 Lakhs for 3 years",
       "force_mock": true
     }'
```

---

## 🧪 Automated Testing & Verification

The test suite contains **36 automated unit & integration tests** covering regulatory compliance, feature intelligence, analytics calculations, and live REST endpoints.

```powershell
# Run the complete test suite
python -m pytest -v

# Run with full line-by-line code coverage
python -m pytest --cov=app --cov-report=term-missing
```

### Coverage Scoreboard
```
Name                        Stmts   Miss  Cover
-----------------------------------------------
app\core\analytics.py          73      1    99%
app\core\rules.py              25      2    92%
app\main.py                    61      4    93%
app\schemas\intent.py          31      0   100%
app\schemas\response.py        65      0   100%
app\services\extractor.py     104      2    98%
app\services\search.py        150      9    94%
-----------------------------------------------
TOTAL                         512     18    96%
======================== 36 passed in 0.35s ========================
```

---

## 📂 Project Structure

```
Cars24 SLM/
├── app/
│   ├── core/
│   │   ├── rules.py         # Delhi-NCR NGT 10/15 year statutory rule engine
│   │   └── analytics.py     # Compound resale predictor & 140-point inspection summarizer
│   ├── schemas/
│   │   ├── intent.py        # Pydantic UserCarIntent schema
│   │   └── response.py      # VehicleCard, ResaleForecast, InspectionSummary, SearchResponse
│   ├── services/
│   │   ├── extractor.py     # Dual-mode SLM intent extractor (Groq + local fallback)
│   │   └── search.py        # Recommendation & feature-aware scoring service (+25 boost)
│   └── main.py              # FastAPI REST API Gateway (/api/v1/search, /docs)
├── data/
│   ├── inventory.db         # SQLite inventory database with live & seeded Cars24 listings
│   ├── scrape_cars24.py     # Live Cars24 public web scraper & ingestion pipeline
│   ├── real_cars24_listings.json # Raw scraped JSON dataset
│   ├── real_cars24_listings.csv  # Flat tabular CSV export of real cars
│   └── seed_inventory.py   # Seeding script with baseline Cars24 inventory listings
├── frontend/
│   └── app.py               # Streamlit conversational web UI with Cars24 brand styling
├── tests/
│   ├── test_rules.py        # Statutory NGT regulatory tests
│   ├── test_search.py       # SLM intent extraction & search logic tests
│   ├── test_analytics.py    # Resale depreciation & inspection summarizer tests
│   └── test_api.py          # FastAPI TestClient HTTP integration tests
├── requirements.txt         # Project dependencies
└── README.md                # Project documentation & demo guide
```
