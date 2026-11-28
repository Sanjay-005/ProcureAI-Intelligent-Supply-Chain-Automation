import os
import json
import math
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
from typing import Optional
from app.schemas import QuotationArithmeticCheck, QuotationPreviewResponse

load_dotenv()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(BASE_DIR, ".env")
load_dotenv(dotenv_path=ENV_PATH, override=True)

DEMAND_MODEL_PATH = os.path.join(BASE_DIR, "models", "demand_forecaster.joblib")
RISK_MODEL_PATH = os.path.join(BASE_DIR, "models", "delivery_risk_classifier.joblib")

MAX_LEAD_TIME_DAYS = int(os.getenv("MAX_LEAD_TIME_DAYS", "365"))
DEFAULT_SAFETY_BUFFER_DAYS = float(os.getenv("DEFAULT_SAFETY_BUFFER_DAYS", "3.0"))
DEFAULT_POST_LEAD_COVERAGE_DAYS = float(os.getenv("DEFAULT_POST_LEAD_COVERAGE_DAYS", "14.0"))


def _safe_load_artifact(path: str):
    if not os.path.exists(path):
        return None
    return joblib.load(path)


# Load trained ML models at startup if present
demand_artifact = _safe_load_artifact(DEMAND_MODEL_PATH)
risk_artifact = _safe_load_artifact(RISK_MODEL_PATH)

_groq_api_key = (os.getenv("GROQ_API_KEY") or "").strip()
groq_client = Groq(api_key=_groq_api_key) if _groq_api_key else None
MODEL_NAME = (os.getenv("MODEL_NAME") or "openai/gpt-oss-120b").strip()


def parse_pdf_quotation(file_path: str) -> ExtractedQuotation:
    """Extracts text from a supplier quotation PDF and parses structured JSON via Groq LLM."""
    if groq_client is None:
        raise RuntimeError("GROQ_API_KEY is not configured.")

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


def _apply_ordering_constraints(
    base_qty: int,
    min_order_qty: int,
    pack_size: int,
) -> tuple[int, list[str]]:
    """
    Applies ordering constraints in deterministic order:
    1. Floor at 0 (never negative)
    2. Enforce minimum order quantity (MOQ) if positive and base_qty > 0
    3. Round up to nearest pack_size multiple
    """
    adjustments: list[str] = []
    qty = max(0, int(base_qty))

    if qty == 0:
        return 0, adjustments

    if min_order_qty > 0 and qty < min_order_qty:
        qty = min_order_qty
        adjustments.append(f"Raised to minimum order quantity (MOQ) of {min_order_qty} units.")

    if pack_size > 1 and (qty % pack_size != 0):
        rounded = int(math.ceil(qty / pack_size) * pack_size)
        adjustments.append(f"Rounded up from {qty} to pack-size multiple of {pack_size} -> {rounded} units.")
        qty = rounded

    return max(0, qty), adjustments


def predict_stockout(req: StockoutForecastRequest) -> StockoutForecastResponse:
    """
    Validates inputs, predicts daily demand or falls back transparently, and computes
    reorder point and recommended order quantity with explicit explainability.
    Never auto-submits or auto-approves purchase orders.
    """
    if req.current_stock is None or req.current_stock < 0:
        raise ValueError("current_stock must be a non-negative integer.")
    if req.lead_time_days is None or req.lead_time_days <= 0 or req.lead_time_days > MAX_LEAD_TIME_DAYS:
        raise ValueError(f"lead_time_days is required and must be between 1 and {MAX_LEAD_TIME_DAYS}.")
    if (
        req.recent_7d_avg_consumption < 0
        or req.recent_30d_avg_consumption < 0
        or req.yesterday_consumption < 0
    ):
        raise ValueError("Demand/consumption inputs must be non-negative.")
    if req.safety_buffer_days < 0:
        raise ValueError("safety_buffer_days must be non-negative.")

    warnings: list[str] = []
    model_loaded = (
        demand_artifact is not None
        and isinstance(demand_artifact, dict)
        and demand_artifact.get("model") is not None
        and demand_artifact.get("sku_map") is not None
        and demand_artifact.get("feature_cols") is not None
    )

    sku_map = demand_artifact["sku_map"] if model_loaded else {}
    sku_known = req.sku in sku_map

    if not model_loaded:
        warnings.append(
            "Trained demand model artifact is unavailable; using recent consumption fallback/demo estimate instead of a trained ML forecast."
        )
    elif not sku_known:
        warnings.append(
            f"SKU '{req.sku}' is not in the trained SKU map; using fallback baseline encoding (0) rather than a calibrated SKU-specific model forecast."
        )

    all_inputs_zero = (
        req.recent_7d_avg_consumption == 0
        and req.recent_30d_avg_consumption == 0
        and req.yesterday_consumption == 0
    )

    if all_inputs_zero:
        predicted_daily = 0.0
        forecast_method = "zero_demand_input"
        forecast_source_type = "fallback_demo_estimate"
        warnings.append("Daily demand is 0 across recent inputs; stockout cannot be projected and no reorder is recommended.")
    elif model_loaded and sku_known:
        model = demand_artifact["model"]
        feature_cols = demand_artifact["feature_cols"]
        sku_encoded = sku_map[req.sku]

        now = datetime.now()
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
        scale_factor = req.recent_7d_avg_consumption / max(raw_pred, 1.0)
        blended = raw_pred * scale_factor if abs(scale_factor - 1.0) > 0.35 else raw_pred
        predicted_daily = round(max(0.0, blended), 2)
        forecast_method = "dataco_rf_with_7d_run_rate_adjustment"
        forecast_source_type = "trained_model_forecast"
    else:
        model_used = False
        if model_loaded:
            model = demand_artifact["model"]
            feature_cols = demand_artifact["feature_cols"]
            now = datetime.now()
            input_row = pd.DataFrame([{
                "sku_encoded": 0,
                "day_of_week": now.weekday(),
                "month": now.month,
                "is_weekend": 1 if now.weekday() >= 5 else 0,
                "is_quarter_end": 1 if now.month in [3, 6, 9, 12] else 0,
                "lag_1d": req.yesterday_consumption,
                "rolling_7d_avg": req.recent_7d_avg_consumption,
                "rolling_30d_avg": req.recent_30d_avg_consumption,
            }])[feature_cols]
            raw_pred = float(model.predict(input_row)[0])
            scale_factor = req.recent_7d_avg_consumption / max(raw_pred, 1.0)
            blended = raw_pred * scale_factor if abs(scale_factor - 1.0) > 0.35 else raw_pred
            predicted_daily = round(max(0.0, blended), 2)
            forecast_method = "fallback_baseline_encoding_with_7d_adjustment"
            model_used = True
        else:
            predicted_daily = round(max(0.0, req.recent_7d_avg_consumption), 2)
            forecast_method = "recent_7d_average_fallback"

        forecast_source_type = "fallback_demo_estimate"
        if not model_used:
            warnings.append("Fallback used recent 7-day average consumption directly without ML model inference.")

    warnings.append(
        "Lead-time demand and safety stock use deterministic planning math with configurable/demo buffer assumptions rather than calibrated demand/lead-time probability distributions."
    )

    if predicted_daily > 0:
        days_left: Optional[float] = round(req.current_stock / predicted_daily, 1)
    else:
        days_left = None
        warnings.append("Estimated days until stockout is unavailable because predicted daily demand is 0.")

    expected_lead_time_demand = round(predicted_daily * req.lead_time_days, 2)
    safety_stock = round(predicted_daily * req.safety_buffer_days, 2)
    safety_stock_basis = (
        f"Demo/configurable assumption: {req.safety_buffer_days:g} days * predicted daily demand "
        f"(historical demand/lead-time variance is not modeled)."
    )
    reorder_point = round(expected_lead_time_demand + safety_stock, 2)

    at_or_below_rop = req.current_stock <= reorder_point
    at_risk = bool(at_or_below_rop and predicted_daily > 0)

    effective_coverage_days = (
        req.target_coverage_days
        if req.target_coverage_days is not None
        else round(req.lead_time_days + DEFAULT_POST_LEAD_COVERAGE_DAYS, 2)
    )
    if req.target_coverage_days is None:
        warnings.append(
            f"Using default target coverage of {effective_coverage_days:g} days (lead time {req.lead_time_days}d + {DEFAULT_POST_LEAD_COVERAGE_DAYS:g}d demo buffer)."
        )

    target_stock_level = round(predicted_daily * effective_coverage_days, 2)
    raw_base_qty = max(0, int(round(target_stock_level - req.current_stock)))

    if at_risk:
        recommended_qty, adjustments = _apply_ordering_constraints(
            base_qty=raw_base_qty,
            min_order_qty=req.min_order_quantity,
            pack_size=req.pack_size,
        )
    else:
        recommended_qty = 0
        adjustments = []

    source_label = (
        "trained ML model forecast"
        if forecast_source_type == "trained_model_forecast"
        else "fallback/demo estimate (not a calibrated SKU-specific ML forecast)"
    )

    if predicted_daily == 0:
        explanation = (
            f"NO REORDER NEEDED ({source_label}): Predicted daily demand is 0 units/day, so stockout cannot be "
            f"estimated and no reorder is triggered for current stock of {req.current_stock} units."
        )
    elif at_risk and recommended_qty > 0:
        days_str = f"~{days_left} days" if days_left is not None else "an unknown number of days"
        explanation = (
            f"REORDER RECOMMENDED [{source_label}]: Current stock ({req.current_stock} units) is at or below the reorder point "
            f"({reorder_point:g} units = {expected_lead_time_demand:g} lead-time demand + {safety_stock:g} safety stock), "
            f"lasting {days_str} at {predicted_daily:g} units/day. "
            f"Recommended order quantity is {recommended_qty} units to reach target stock ({target_stock_level:g} units over {effective_coverage_days:g} days). "
            f"Human review/approval is required before issuing any PO."
        )
    elif at_risk and recommended_qty == 0:
        explanation = (
            f"NO REORDER NEEDED [{source_label}]: Current stock ({req.current_stock} units) is at or below the reorder point "
            f"({reorder_point:g} units), but already meets the target stock level ({target_stock_level:g} units)."
        )
    else:
        days_str = f"~{days_left} days" if days_left is not None else "indefinitely"
        explanation = (
            f"NO REORDER NEEDED [{source_label}]: Current stock ({req.current_stock} units) is above the reorder point "
            f"({reorder_point:g} units = {expected_lead_time_demand:g} lead-time demand + {safety_stock:g} safety stock), "
            f"covering {days_str} at {predicted_daily:g} units/day."
        )

    return StockoutForecastResponse(
        sku=req.sku,
        sku_supported_in_model=sku_known if model_loaded else False,
        forecast_source_type=forecast_source_type,
        current_stock=req.current_stock,
        predicted_daily_demand=predicted_daily,
        forecast_method=forecast_method,
        estimated_days_until_stockout=days_left,
        supplier_lead_time_days=req.lead_time_days,
        expected_demand_during_lead_time=expected_lead_time_demand,
        safety_stock=safety_stock,
        safety_stock_basis=safety_stock_basis,
        reorder_point=reorder_point,
        at_or_below_reorder_point=at_or_below_rop,
        stockout_risk=at_risk,
        target_coverage_days=effective_coverage_days,
        target_stock_level=target_stock_level,
        base_order_quantity=raw_base_qty,
        recommended_reorder_quantity=recommended_qty,
        ordering_adjustments_applied=adjustments,
        confidence_interval_status="not_available",
        assumptions_and_warnings=warnings,
        explanation=explanation,
    )


def rank_suppliers(quotes: list[SupplierQuoteInput]) -> list[RankedSupplierOutput]:
    """
    Combines ML late-delivery probability (from DataCo classifier) with price competitiveness,
    lead time, and historical reliability to rank quotes with explainable reasoning.
    """
    if not quotes:
        return []
    if risk_artifact is None or risk_artifact.get("model") is None:
        raise RuntimeError("Delivery risk model artifact is not available.")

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

        price_score = (min_price / q.unit_price) * 100.0
        speed_score = (min_days / q.delivery_days) * 100.0
        reliability_score = q.historical_on_time_rate * (1.0 - 0.25 * late_prob)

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

def _build_quotation_preview(raw_payload: dict) -> QuotationPreviewResponse:
    supplier_name = (raw_payload.get("supplier_name") or "").strip() or None
    product_name = (raw_payload.get("product_name") or "").strip() or None
    payment_terms = (raw_payload.get("payment_terms") or "").strip() or None

    def _to_int(val) -> Optional[int]:
        if val is None or val == "":
            return None
        try:
            return int(float(val))
        except (TypeError, ValueError):
            return None

    def _to_float(val) -> Optional[float]:
        if val is None or val == "":
            return None
        try:
            return float(val)
        except (TypeError, ValueError):
            return None

    quantity = _to_int(raw_payload.get("quantity"))
    unit_price = _to_float(raw_payload.get("unit_price"))
    total_price = _to_float(raw_payload.get("total_price"))
    delivery_days = _to_int(raw_payload.get("delivery_days"))

    missing_fields: list[str] = []
    warnings: list[str] = []

    if not supplier_name:
        missing_fields.append("supplier_name")
    if not product_name:
        missing_fields.append("product_name")
    if quantity is None or quantity <= 0:
        missing_fields.append("quantity")
        warnings.append("Quantity is missing or not greater than 0; review before saving.")
    if unit_price is None or unit_price <= 0:
        missing_fields.append("unit_price")
        warnings.append("Unit price is missing or not greater than 0; review before saving.")
    if total_price is None or total_price <= 0:
        missing_fields.append("total_price")
        warnings.append("Total price is missing or not greater than 0; review before saving.")
    if delivery_days is None or delivery_days < 1:
        missing_fields.append("delivery_days")
        warnings.append("Delivery days is missing or less than 1; review before saving.")
    if not payment_terms:
        missing_fields.append("payment_terms")
        warnings.append("Payment terms not clearly extracted; verify or enter manually.")

    arithmetic_check: Optional[QuotationArithmeticCheck] = None
    if quantity is not None and unit_price is not None and total_price is not None:
        expected_total = round(quantity * unit_price, 2)
        diff = round(abs(expected_total - total_price), 2)
        matches = diff <= 0.05
        arithmetic_check = QuotationArithmeticCheck(
            quantity=quantity,
            unit_price=unit_price,
            provided_total_price=total_price,
            expected_total_price=expected_total,
            matches=matches,
            absolute_difference=diff,
        )
        if not matches:
            warnings.append(
                f"Arithmetic mismatch: {quantity} × {unit_price:g} = {expected_total:g}, "
                f"but extracted total is {total_price:g} (difference: {diff:g})."
            )

    return QuotationPreviewResponse(
        supplier_name=supplier_name,
        product_name=product_name,
        quantity=quantity,
        unit_price=unit_price,
        total_price=total_price,
        delivery_days=delivery_days,
        payment_terms=payment_terms,
        missing_fields=missing_fields,
        validation_warnings=warnings,
        arithmetic_check=arithmetic_check,
    )


def extract_quotation_preview(file_path: str) -> QuotationPreviewResponse:
    """Extracts PDF text and returns a reviewable preview with field and arithmetic checks."""
    if groq_client is None:
        raise RuntimeError("GROQ_API_KEY is not configured.")

    reader = PdfReader(file_path)
    raw_text = "\n".join(page.extract_text() or "" for page in reader.pages).strip()
    if not raw_text:
        return QuotationPreviewResponse(
            missing_fields=["supplier_name", "product_name", "quantity", "unit_price", "total_price", "delivery_days"],
            validation_warnings=["Uploaded PDF contains no extractable text; enter quotation fields manually and verify."],
        )

    system_prompt = (
        "You are a procurement document extraction engine. Extract structured quotation fields "
        "from the provided supplier quote text. Return ONLY valid JSON matching these keys: "
        '{"supplier_name": str|null, "product_name": str|null, "quantity": int|null, '
        '"unit_price": float|null, "total_price": float|null, "delivery_days": int|null, "payment_terms": str|null}. '
        "Do not invent missing numbers; use null if a field is unclear or absent."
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
    return _build_quotation_preview(parsed_json)