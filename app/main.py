"""
FastAPI REST API Gateway for Cars24 SLM Recommendation Engine.
Exposes:
- POST /api/v1/search: End-to-end natural language car search with regulatory & resale enrichment.
- POST /api/v1/intent: Utility endpoint to parse intent only.
- GET /api/v1/health: Health check and inventory status.
- Interactive Swagger UI documentation at /docs.
"""

import os
import sqlite3
from typing import Dict, Any, Optional
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.schemas.intent import UserCarIntent, UserIntentRequest
from app.schemas.response import SearchResponse
from app.services.search import load_catalog, search_by_query, DEFAULT_DB_PATH
from app.services.extractor import InvalidSearchQuery, extract_intent

MAX_QUERY_LENGTH = 300
MAX_RETURNED_CARS = 600
MAX_REPORTED_EXCLUSIONS = 25

app = FastAPI(
    title="Cars24 SLM Discovery & Recommendation Engine",
    description=(
        "AI/SLM-powered discovery engine for used cars in India. Combines natural language understanding, "
        "statutory Delhi-NCR National Green Tribunal (NGT) age rules, compound resale & depreciation forecasting, "
        "and 140-point technical inspection summaries with direct Cars24 inventory links."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Enable CORS for cross-origin browser and web clients
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class HealthResponse(BaseModel):
    """Health check status response."""
    status: str = Field(..., json_schema_extra={"example": "healthy"})
    service: str = Field(..., json_schema_extra={"example": "Cars24 SLM Engine"})
    version: str = Field(..., json_schema_extra={"example": "1.0.0"})
    database_connected: bool = Field(..., json_schema_extra={"example": True})
    inventory_count: int = Field(..., json_schema_extra={"example": 12})


class SearchQueryRequest(BaseModel):
    """Payload for natural language car search."""
    query: str = Field(
        ...,
        max_length=MAX_QUERY_LENGTH,
        description="Unstructured search query from user.",
        json_schema_extra={"example": "I live in Noida, need a car for 1-2 years to learn driving under 4L"}
    )
    force_mock: bool = Field(
        default=False,
        description="If True, skips Groq cloud SLM and executes local rule-based extractor."
    )


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return a short validation error without echoing submitted data."""
    detail = "Provide a search query as text."
    if any(error["loc"] == ("body", "query") and error["type"] == "string_too_long"
           for error in exc.errors()):
        detail = f"Search queries can contain at most {MAX_QUERY_LENGTH} characters."
    return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, content={"detail": detail})


@app.get("/", tags=["General"])
def root() -> Dict[str, Any]:
    """Root endpoint providing service metadata and documentation links."""
    return {
        "service": "Cars24 SLM Discovery & Recommendation API",
        "status": "online",
        "docs_url": "/docs",
        "health_url": "/api/v1/health",
        "search_url": "/api/v1/search"
    }


@app.get(
    "/api/v1/health",
    response_model=HealthResponse,
    tags=["Monitoring"]
)
def health_check() -> HealthResponse:
    """Checks service health and database connectivity."""
    db_connected = False
    count = 0
    try:
        if os.path.exists(DEFAULT_DB_PATH):
            conn = sqlite3.connect(DEFAULT_DB_PATH)
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM cars")
            count = cursor.fetchone()[0]
            conn.close()
            db_connected = True
    except Exception:
        db_connected = False

    return HealthResponse(
        status="healthy" if db_connected else "degraded",
        service="Cars24 SLM Engine",
        version="1.0.0",
        database_connected=db_connected,
        inventory_count=count
    )


@app.post(
    "/api/v1/search",
    response_model=SearchResponse,
    status_code=status.HTTP_200_OK,
    tags=["Discovery"]
)
def search_cars(request: SearchQueryRequest) -> SearchResponse:
    """
    Primary discovery endpoint.
    Parses unstructured user input into structured intent, applies Delhi-NCR NGT statutory rules,
    enriches with compound resale depreciation & 140-point inspection summaries, and returns ranked cars.
    """
    clean_query = request.query.strip() if request.query else ""
    if not clean_query:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query string cannot be empty."
        )

    try:
        response = search_by_query(
            query=clean_query,
            force_mock=request.force_mock
        )
        response.cars = response.cars[:MAX_RETURNED_CARS]
        response.excluded_vehicles = response.excluded_vehicles[:MAX_REPORTED_EXCLUSIONS]
        return response
    except InvalidSearchQuery as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error executing vehicle search: {str(exc)}"
        )


@app.post(
    "/api/v1/intent",
    response_model=UserCarIntent,
    status_code=status.HTTP_200_OK,
    tags=["Intent Extraction"]
)
def extract_car_intent(request: SearchQueryRequest) -> UserCarIntent:
    """Utility endpoint to extract structured intent from unstructured natural language query without querying inventory."""
    clean_query = request.query.strip() if request.query else ""
    if not clean_query:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query string cannot be empty."
        )

    try:
        return extract_intent(
            query=clean_query, force_mock=request.force_mock, catalog=load_catalog()
        )
    except InvalidSearchQuery as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error parsing intent: {str(exc)}"
        )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
