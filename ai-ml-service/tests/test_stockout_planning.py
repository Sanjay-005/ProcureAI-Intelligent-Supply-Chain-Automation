import pytest
from pydantic import ValidationError

from app import services
from app.schemas import StockoutForecastRequest


class DummyDemandModel:
    def __init__(self, daily_value: float = 20.0):
        self.daily_value = daily_value

    def predict(self, df):
        return [self.daily_value for _ in range(len(df))]


@pytest.fixture
def patched_demand_service(monkeypatch):
    artifact = {
        "model": DummyDemandModel(daily_value=20.0),
        "sku_map": {"BAT-LI-65WH": 1, "SSD-NVME-1TB": 2},
        "feature_cols": [
            "sku_encoded",
            "day_of_week",
            "month",
            "is_weekend",
            "is_quarter_end",
            "lag_1d",
            "rolling_7d_avg",
            "rolling_30d_avg",
        ],
    }
    monkeypatch.setattr(services, "demand_artifact", artifact)
    monkeypatch.setattr(services, "DEFAULT_SAFETY_BUFFER_DAYS", 3.0)
    monkeypatch.setattr(services, "DEFAULT_POST_LEAD_COVERAGE_DAYS", 14.0)
    return artifact


def test_no_reorder_when_stock_above_reorder_point(patched_demand_service):
    req = StockoutForecastRequest(
        sku="BAT-LI-65WH",
        current_stock=300,
        lead_time_days=7,
        recent_7d_avg_consumption=20.0,
        recent_30d_avg_consumption=20.0,
        yesterday_consumption=20.0,
    )
    res = services.predict_stockout(req)

    assert res.sku_supported_in_model is True
    assert res.forecast_source_type == "trained_model_forecast"
    assert res.stockout_risk is False
    assert res.recommended_reorder_quantity == 0
    assert "NO REORDER NEEDED" in res.explanation


def test_reorder_recommended_when_stock_below_reorder_point(patched_demand_service):
    req = StockoutForecastRequest(
        sku="BAT-LI-65WH",
        current_stock=85,
        lead_time_days=7,
        recent_7d_avg_consumption=20.0,
        recent_30d_avg_consumption=19.0,
        yesterday_consumption=21.0,
    )
    res = services.predict_stockout(req)

    assert res.sku_supported_in_model is True
    assert res.forecast_source_type == "trained_model_forecast"
    assert res.reorder_point == pytest.approx(200.0)
    assert res.stockout_risk is True
    assert res.recommended_reorder_quantity == 335
    assert "REORDER RECOMMENDED" in res.explanation


def test_unsupported_sku_marked_as_fallback_demo_estimate(patched_demand_service):
    req = StockoutForecastRequest(
        sku="CPU-I7-13700H",
        current_stock=549,
        lead_time_days=7,
        recent_7d_avg_consumption=18.0,
        recent_30d_avg_consumption=18.0,
        yesterday_consumption=18.0,
    )
    res = services.predict_stockout(req)

    assert res.sku_supported_in_model is False
    assert res.forecast_source_type == "fallback_demo_estimate"
    assert any("not in the trained SKU map" in w for w in res.assumptions_and_warnings)


def test_zero_demand_no_reorder_and_no_false_days_left(patched_demand_service):
    req = StockoutForecastRequest(
        sku="BAT-LI-65WH",
        current_stock=50,
        lead_time_days=7,
        recent_7d_avg_consumption=0.0,
        recent_30d_avg_consumption=0.0,
        yesterday_consumption=0.0,
    )
    res = services.predict_stockout(req)

    assert res.predicted_daily_demand == 0.0
    assert res.estimated_days_until_stockout is None
    assert res.stockout_risk is False
    assert res.recommended_reorder_quantity == 0
    assert res.forecast_source_type == "fallback_demo_estimate"


def test_missing_or_invalid_lead_time_and_negative_inputs_rejected(patched_demand_service):
    with pytest.raises(ValueError):
        services.predict_stockout(
            StockoutForecastRequest(
                sku="BAT-LI-65WH",
                current_stock=50,
                lead_time_days=None,
                recent_7d_avg_consumption=10.0,
                recent_30d_avg_consumption=10.0,
                yesterday_consumption=10.0,
            )
        )

    with pytest.raises(ValueError):
        services.predict_stockout(
            StockoutForecastRequest(
                sku="BAT-LI-65WH",
                current_stock=50,
                lead_time_days=0,
                recent_7d_avg_consumption=10.0,
                recent_30d_avg_consumption=10.0,
                yesterday_consumption=10.0,
            )
        )

    with pytest.raises(ValidationError):
        StockoutForecastRequest(
            sku="BAT-LI-65WH",
            current_stock=-5,
            lead_time_days=7,
            recent_7d_avg_consumption=10.0,
            recent_30d_avg_consumption=10.0,
            yesterday_consumption=10.0,
        )

    with pytest.raises(ValidationError):
        StockoutForecastRequest(
            sku="BAT-LI-65WH",
            current_stock=50,
            lead_time_days=7,
            recent_7d_avg_consumption=-2.0,
            recent_30d_avg_consumption=10.0,
            yesterday_consumption=10.0,
        )


def test_missing_demand_artifact_uses_fallback_without_crashing(monkeypatch):
    monkeypatch.setattr(services, "demand_artifact", None)
    req = StockoutForecastRequest(
        sku="BAT-LI-65WH",
        current_stock=40,
        lead_time_days=7,
        recent_7d_avg_consumption=15.0,
        recent_30d_avg_consumption=15.0,
        yesterday_consumption=15.0,
    )
    res = services.predict_stockout(req)

    assert res.sku_supported_in_model is False
    assert res.forecast_source_type == "fallback_demo_estimate"
    assert res.predicted_daily_demand == 15.0