import os
import shutil
import tempfile
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from typing import List
from app.demand_history import build_sku_demand_history
from app.ledger_db import load_movements_from_postgres
from app.schemas import (
    ExtractedQuotation,
    SupplierQuoteInput,
    RankedSupplierOutput,
    StockoutForecastRequest,
    StockoutForecastResponse,
)
from app.services import (
    parse_pdf_quotation,
    predict_stockout,
    rank_suppliers,
    demand_artifact,
    risk_artifact,
)

app = FastAPI(
    title="ProcureAI Intelligence Microservice",
    description="OCR + LLM Quotation Extraction, DataCo ML Demand Forecasting & Supplier Risk Ranking",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/ai/health")
def health_check():
    return {
        "status": "UP",
        "demand_model_metrics": demand_artifact["metrics"],
        "risk_model_metrics": risk_artifact["metrics"],
        "dataset": demand_artifact["dataset_source"],
    }


@app.get("/api/ai/demand/history/{sku}")
def get_sku_demand_history_endpoint(sku: str):
    try:
        movements_df = load_movements_from_postgres(sku=sku)
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Failed to query live PostgreSQL movement ledger: {str(e)}",
        )
    try:
        return build_sku_demand_history(movements_df, sku=sku)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to build SKU demand history: {str(e)}")


@app.post("/api/ai/extract-quotation", response_model=ExtractedQuotation)
async def extract_quotation_endpoint(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = tmp.name

    try:
        return parse_pdf_quotation(tmp_path)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Quotation extraction failed: {str(e)}")
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


@app.post("/api/ai/forecast-stockout", response_model=StockoutForecastResponse)
def forecast_stockout_endpoint(request: StockoutForecastRequest):
    return predict_stockout(request)


@app.post("/api/ai/rank-suppliers", response_model=List[RankedSupplierOutput])
def rank_suppliers_endpoint(quotes: List[SupplierQuoteInput]):
    return rank_suppliers(quotes)