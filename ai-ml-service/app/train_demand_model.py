import os
import joblib
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, root_mean_squared_error, r2_score

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REAL_DATA_PATH = os.path.join(BASE_DIR, "data", "DataCoSupplyChainDataset.csv")
MODEL_PATH = os.path.join(BASE_DIR, "models", "demand_forecaster.joblib")


def load_real_dataco_dataset() -> tuple[pd.DataFrame, dict]:
    """
    Loads and cleans the real Kaggle DataCo Smart Supply Chain Dataset (~180k rows),
    aggregating daily demand across top product categories.
    """
    if not os.path.exists(REAL_DATA_PATH):
        raise FileNotFoundError(
            f"Dataset not found at {REAL_DATA_PATH}. Please place DataCoSupplyChainDataset.csv in ai-ml-service/data/"
        )

    print(f"[INFO] Loading real dataset from {REAL_DATA_PATH}...")
    # DataCo CSV uses latin-1 encoding
    raw_df = pd.read_csv(REAL_DATA_PATH, encoding="latin-1")

    # Standardize date and keep top 3 high-volume categories
    raw_df["date"] = pd.to_datetime(raw_df["order date (DateOrders)"]).dt.floor("D")
    top_categories = raw_df["Category Name"].value_counts().nlargest(3).index.tolist()
    filtered = raw_df[raw_df["Category Name"].isin(top_categories)].copy()

    # Aggregate daily demand per category
    daily_df = (
        filtered.groupby(["Category Name", "date"])["Order Item Quantity"]
        .sum()
        .reset_index()
        .rename(columns={"Category Name": "sku", "Order Item Quantity": "daily_consumed"})
    )

    sku_map = {cat: idx for idx, cat in enumerate(sorted(top_categories))}
    daily_df["sku_encoded"] = daily_df["sku"].map(sku_map)
    daily_df["day_of_week"] = daily_df["date"].dt.dayofweek
    daily_df["month"] = daily_df["date"].dt.month
    daily_df["is_weekend"] = (daily_df["day_of_week"] >= 5).astype(int)
    daily_df["is_quarter_end"] = daily_df["month"].isin([3, 6, 9, 12]).astype(int)

    print(f"[INFO] Aggregated {len(raw_df)} raw orders into {len(daily_df)} daily SKU demand records.")
    print(f"[INFO] Categories mapped: {sku_map}")
    return daily_df, sku_map


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["sku", "date"]).copy()
    df["lag_1d"] = df.groupby("sku")["daily_consumed"].shift(1)
    df["rolling_7d_avg"] = (
        df.groupby("sku")["daily_consumed"]
        .transform(lambda s: s.shift(1).rolling(window=7, min_periods=1).mean())
    )
    df["rolling_30d_avg"] = (
        df.groupby("sku")["daily_consumed"]
        .transform(lambda s: s.shift(1).rolling(window=30, min_periods=1).mean())
    )
    return df.dropna().reset_index(drop=True)


def train_and_evaluate():
    df, sku_map = load_real_dataco_dataset()
    df_feat = engineer_features(df)

    feature_cols = [
        "sku_encoded",
        "day_of_week",
        "month",
        "is_weekend",
        "is_quarter_end",
        "lag_1d",
        "rolling_7d_avg",
        "rolling_30d_avg",
    ]
    target_col = "daily_consumed"

    # Chronological 80/20 split by date
    df_feat = df_feat.sort_values("date").reset_index(drop=True)
    split_idx = int(len(df_feat) * 0.8)
    train_df = df_feat.iloc[:split_idx]
    test_df = df_feat.iloc[split_idx:]

    X_train, y_train = train_df[feature_cols], train_df[target_col]
    X_test, y_test = test_df[feature_cols], test_df[target_col]

    model = RandomForestRegressor(
        n_estimators=200,
        max_depth=12,
        min_samples_split=4,
        random_state=42,
        n_jobs=-1,
    )
    model.fit(X_train, y_train)

    preds = model.predict(X_test)
    mae = mean_absolute_error(y_test, preds)
    rmse = root_mean_squared_error(y_test, preds)
    r2 = r2_score(y_test, preds)

    print("\n--- Real DataCo Demand Model Evaluation ---")
    print(f"MAE  (Mean Absolute Error):      {mae:.2f} units/day")
    print(f"RMSE (Root Mean Squared Error):  {rmse:.2f} units/day")
    print(f"R2 Score:                        {r2:.4f}")

    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    artifact = {
        "model": model,
        "feature_cols": feature_cols,
        "sku_map": sku_map,
        "metrics": {"mae": round(mae, 2), "rmse": round(rmse, 2), "r2": round(r2, 4)},
        "dataset_source": "Kaggle DataCo Smart Supply Chain Dataset (~180k records)",
    }
    joblib.dump(artifact, MODEL_PATH)
    print(f"[SUCCESS] Trained real-data model saved -> {MODEL_PATH}\n")


if __name__ == "__main__":
    train_and_evaluate()