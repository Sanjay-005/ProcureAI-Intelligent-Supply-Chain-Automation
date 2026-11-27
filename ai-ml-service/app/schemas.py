from pydantic import BaseModel, Field
from typing import List, Optional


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
    sku: str
    current_stock: int
    lead_time_days: int = 7
    recent_7d_avg_consumption: float
    recent_30d_avg_consumption: float
    yesterday_consumption: float


class StockoutForecastResponse(BaseModel):
    sku: str
    current_stock: int
    predicted_daily_demand: float
    estimated_days_until_stockout: float
    stockout_risk: bool
    recommended_reorder_quantity: int
    explanation: str