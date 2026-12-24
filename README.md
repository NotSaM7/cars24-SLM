# 🚗 Cars24 SLM Discovery & Regulatory Recommendation Engine

A domain-grounded Small Language Model (SLM) discovery engine for used car buyers in India, combining natural language search, Delhi-NCR NGT statutory age checks, resale forecasting, and published inspection summaries.

## 🌟 Key Capabilities

- **SLM Intent Extractor**: Parses natural language queries (make, model, city, budget, transmission, fuel, tenure, and features) via **Groq API** with a fast local rule-based fallback.
- **Delhi-NCR Regulatory Engine**: Enforces NGT 10-year diesel / 15-year petrol caps, tenure conflict checks, and CMVR 15-year baseline rules for non-NCR cities.
- **Resale & TCO Predictor**: Estimates post-tenure resale value, monthly depreciation, and liquidity tier.
- **Condition filters**: The app grades published Cars24 inspection findings. Poor flags serious defects, Good covers other findings or warnings, and Excellent requires no flagged findings. Missing or incomplete reports stay ungraded. Refresh the snapshot with `python -m data.inspection_reports`.
- **Real Cars24 Inventory Pipeline**: Scrapes and ingests live Cars24 listings into `data/inventory.db` alongside JSON/CSV exports.

## 🚀 How to Run

### 1. Install Dependencies
```powershell
python -m pip install -r requirements.txt
```

### 2. Start the FastAPI Backend
```powershell
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
- API Docs: http://localhost:8000/docs
- Health Check: http://localhost:8000/api/v1/health

### 3. Start the Web UI (New Terminal)
```powershell
python -m streamlit run frontend/app.py
```
- Web App: http://localhost:8501

### 4. (Optional) Refresh Live Inventory
```powershell
python data/scrape_cars24.py --cities delhi,noida,gurgaon,mumbai,bengaluru --limit 10
```
