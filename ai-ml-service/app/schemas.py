from pydantic import BaseModel, Field, field_validator
from typing import List, Literal, Optional

class QuotationArithmeticCheck(BaseModel):
    quantity: int
    unit_price: float
    provided_total_price: float
    expected_total_price: float
    matches: bool
    absolute_difference: float


class QuotationPreviewResponse(BaseModel):
    supplier_name: Optional[str] = None
    product_name: Optional[str] = None
    quantity: Optional[int] = None
    unit_price: Optional[float] = None
    total_price: Optional[float] = None
    delivery_days: Optional[int] = None
    payment_terms: Optional[str] = None
    missing_fields: List[str] = []
    validation_warnings: List[str] = []
    arithmetic_check: Optional[QuotationArithmeticCheck] = None

class ExtractedQuotation(BaseModel):
    supplier_name: str = Field(..., description="Official vendor or company name on the quote")
    product_name: str = Field(..., description="Component or item quoted")
    quantity: int = Field(..., gt=0, description="Number of units quoted")
    unit_price: float = Field(..., gt=0, description="Price per single unit in INR")
    total_price: float = Field(..., gt=0, description="Total quoted amount in INR")
    delivery_days: int = Field(..., ge=1, description="Estimated lead time in days")
    payment_terms: str = Field(default="Net 30", description="Payment terms e.g. Net 30, 50% Advance")


class SupplierQuoteInput(BaseModel):
    supplier_id: int
    supplier_name: str
    unit_price: float
    delivery_days: int
    shipping_mode: str = "Standard Class"
    quantity: int = 200
    historical_on_time_rate: float = 90.0  # percentage 0-100
    quality_rating: float = 4.5            # 0-5 scale


class RankedSupplierOutput(BaseModel):
    supplier_id: int
    supplier_name: str
    unit_price: float
    delivery_days: int
    ml_late_delivery_probability: float
    overall_score: float
    rank: int
    recommendation_reason: str


class StockoutForecastRequest(BaseModel):
    sku: str = Field(..., min_length=1)
    current_stock: int = Field(..., ge=0)
    lead_time_days: Optional[int] = Field(default=7)
    recent_7d_avg_consumption: float = Field(..., ge=0.0)
    recent_30d_avg_consumption: float = Field(..., ge=0.0)
    yesterday_consumption: float = Field(..., ge=0.0)
    safety_buffer_days: float = Field(default=3.0, ge=0.0, le=90.0)
    target_coverage_days: Optional[float] = Field(default=None, gt=0.0, le=365.0)
    min_order_quantity: int = Field(default=0, ge=0)
    pack_size: int = Field(default=1, ge=1)

    @field_validator("sku")
    @classmethod
    def validate_sku_not_blank(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("SKU must not be blank.")
        return cleaned


class StockoutForecastResponse(BaseModel):
    sku: str
    sku_supported_in_model: bool
    forecast_source_type: Literal["trained_model_forecast", "fallback_demo_estimate"]
    current_stock: int
    predicted_daily_demand: float
    forecast_method: str
    estimated_days_until_stockout: Optional[float]
    supplier_lead_time_days: int
    expected_demand_during_lead_time: float
    safety_stock: float
    safety_stock_basis: str
    reorder_point: float
    at_or_below_reorder_point: bool
    stockout_risk: bool
    target_coverage_days: float
    target_stock_level: float
    base_order_quantity: int
    recommended_reorder_quantity: int
    ordering_adjustments_applied: List[str]
    confidence_interval_status: str
    assumptions_and_warnings: List[str]
    explanation: str

    