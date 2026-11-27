import os
import json
import joblib
import pandas as pd
from datetime import datetime
from pypdf import PdfReader
from groq import Groq
from dotenv import load_dotenv
from app.schemas import (
    ExtractedQuotation,
    SupplierQuoteInput,
    RankedSupplierOutput,
    StockoutForecastRequest,
    StockoutForecastResponse,
)

load_dotenv()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(BASE_DIR, ".env")
load_dotenv(dotenv_path=ENV_PATH, override=True)

DEMAND_MODEL_PATH = os.path.join(BASE_DIR, "models", "demand_forecaster.joblib")
RISK_MODEL_PATH = os.path.join(BASE_DIR, "models", "delivery_risk_classifier.joblib")

# Load trained ML models at startup
demand_artifact = joblib.load(DEMAND_MODEL_PATH)
risk_artifact = joblib.load(RISK_MODEL_PATH)

groq_client = Groq(api_key=os.getenv("GROQ_API_KEY").strip())
MODEL_NAME = os.getenv("MODEL_NAME", "openai/gpt-oss-120b").strip()


def parse_pdf_quotation(file_path: str) -> ExtractedQuotation:
    """Extracts text from a supplier quotation PDF and parses structured JSON via Groq LLM."""
    reader = PdfReader(file_path)
    raw_text = "\n".join(page.extract_text() or "" for page in reader.pages).strip()

    if not raw_text:
        raise ValueError("Uploaded PDF contains no extractable text.")

    system_prompt = (
        "You are a procurement document extraction engine. Extract structured quotation fields "
        "from the provided supplier quote text. Return ONLY valid JSON matching these exact keys: "
        '{"supplier_name": str, "product_name": str, "quantity": int, '
        '"unit_price": float, "total_price": float, "delivery_days": int, "payment_terms": str}. '
        "Convert all prices to numeric floats without currency symbols."
    )

    response = groq_client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Extract quotation details:\n\n{raw_text}"},
        ],
        temperature=0.0,
        response_format={"type": "json_object"},
    )

    parsed_json = json.loads(response.choices[0].message.content)
    return ExtractedQuotation(**parsed_json)


def predict_stockout(req: StockoutForecastRequest) -> StockoutForecastResponse:
    """Predicts daily consumption and stockout horizon using the trained DataCo Random Forest model."""
    model = demand_artifact["model"]
    sku_map = demand_artifact["sku_map"]
    feature_cols = demand_artifact["feature_cols"]

    now = datetime.now()
    # Map custom warehouse SKU to trained category profile (defaulting to index 0)
    sku_encoded = sku_map.get(req.sku, 0)

    input_row = pd.DataFrame([{
        "sku_encoded": sku_encoded,
        "day_of_week": now.weekday(),
        "month": now.month,
        "is_weekend": 1 if now.weekday() >= 5 else 0,
        "is_quarter_end": 1 if now.month in [3, 6, 9, 12] else 0,
        "lag_1d": req.yesterday_consumption,
        "rolling_7d_avg": req.recent_7d_avg_consumption,
        "rolling_30d_avg": req.recent_30d_avg_consumption,
    }])[feature_cols]

    raw_pred = float(model.predict(input_row)[0])
    # Blend model seasonal multiplier with SKU's actual recent run-rate
    scale_factor = req.recent_7d_avg_consumption / max(raw_pred, 1.0)
    predicted_daily = round(raw_pred * scale_factor if abs(scale_factor - 1.0) > 0.35 else raw_pred, 2)
    predicted_daily = max(predicted_daily, 1.0)

    days_left = round(req.current_stock / predicted_daily, 1)
    # Trigger stockout risk if inventory runs out before supplier lead time + 3-day safety buffer
    safety_window = req.lead_time_days + 3
    at_risk = days_left <= safety_window

    target_coverage_days = req.lead_time_days + 14  # Cover lead time + 2 weeks buffer
    reorder_qty = max(0, int(round((predicted_daily * target_coverage_days) - req.current_stock)))

    if at_risk:
        explanation = (
            f"ALERT: Current stock ({req.current_stock} units) will last ~{days_left} days at "
            f"{predicted_daily} units/day, which is shorter than the {req.lead_time_days}-day supplier lead time + 3-day buffer. "
            f"Recommend ordering {reorder_qty} units immediately."
        )
    else:
        explanation = (
            f"HEALTHY: Stock ({req.current_stock} units) covers ~{days_left} days at {predicted_daily} units/day, "
            f"safely exceeding the {safety_window}-day reorder window."
        )

    return StockoutForecastResponse(
        sku=req.sku,
        current_stock=req.current_stock,
        predicted_daily_demand=predicted_daily,
        estimated_days_until_stockout=days_left,
        stockout_risk=at_risk,
        recommended_reorder_quantity=reorder_qty if at_risk else 0,
        explanation=explanation,
    )


def rank_suppliers(quotes: list[SupplierQuoteInput]) -> list[RankedSupplierOutput]:
    """
    Combines ML late-delivery probability (from DataCo classifier) with price competitiveness,
    lead time, and historical reliability to rank quotes with explainable reasoning.
    """
    if not quotes:
        return []

    clf = risk_artifact["model"]
    feature_cols = risk_artifact["feature_cols"]
    mode_map = risk_artifact["shipping_mode_map"]
    now = datetime.now()

    min_price = min(q.unit_price for q in quotes)
    min_days = min(q.delivery_days for q in quotes)

    scored = []
    for q in quotes:
        mode_encoded = mode_map.get(q.shipping_mode, 0)
        risk_features = pd.DataFrame([{
            "Days for shipment (scheduled)": min(q.delivery_days, 6),
            "Order Item Quantity": min(q.quantity, 5),
            "Order Item Discount Rate": 0.05,
            "shipping_mode_encoded": mode_encoded,
            "region_encoded": 1,
            "order_day_of_week": now.weekday(),
            "order_month": now.month,
        }])[feature_cols]

        late_prob = float(clf.predict_proba(risk_features)[0][1])

        # Normalized sub-scores (0 to 100)
        price_score = (min_price / q.unit_price) * 100.0
        speed_score = (min_days / q.delivery_days) * 100.0
        reliability_score = q.historical_on_time_rate * (1.0 - 0.25 * late_prob)

        # Weighted Multi-Criteria Score: 40% Price, 30% Delivery Speed, 30% ML-Adjusted Reliability
        overall = round((0.40 * price_score) + (0.30 * speed_score) + (0.30 * reliability_score), 2)

        reason = (
            f"Score {overall}/100 — Price competitiveness: {price_score:.0f}%, "
            f"Lead time ({q.delivery_days}d) speed: {speed_score:.0f}%, "
            f"Historical reliability: {q.historical_on_time_rate:.1f}% "
            f"(ML late-delivery risk: {late_prob * 100:.1f}%)."
        )

        scored.append({
            "supplier_id": q.supplier_id,
            "supplier_name": q.supplier_name,
            "unit_price": q.unit_price,
            "delivery_days": q.delivery_days,
            "ml_late_delivery_probability": round(late_prob, 4),
            "overall_score": overall,
            "recommendation_reason": reason,
        })

    scored.sort(key=lambda x: x["overall_score"], reverse=True)
    return [
        RankedSupplierOutput(rank=idx + 1, **item) for idx, item in enumerate(scored)
    ]