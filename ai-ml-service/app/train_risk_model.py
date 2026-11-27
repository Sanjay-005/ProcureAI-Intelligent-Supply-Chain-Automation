import os
import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_auc_score

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REAL_DATA_PATH = os.path.join(BASE_DIR, "data", "DataCoSupplyChainDataset.csv")
RISK_MODEL_PATH = os.path.join(BASE_DIR, "models", "delivery_risk_classifier.joblib")


def train_delivery_risk_classifier():
    if not os.path.exists(REAL_DATA_PATH):
        raise FileNotFoundError(f"Dataset not found at {REAL_DATA_PATH}")

    print("[INFO] Loading DataCo dataset for Late Delivery Risk Classification...")
    df = pd.read_csv(REAL_DATA_PATH, encoding="latin-1")

    # Extract clean features available BEFORE a shipment arrives
    df["order_dt"] = pd.to_datetime(df["order date (DateOrders)"])
    df["order_day_of_week"] = df["order_dt"].dt.day_of_week
    df["order_month"] = df["order_dt"].dt.month

    shipping_mode_map = {
        mode: idx for idx, mode in enumerate(sorted(df["Shipping Mode"].dropna().unique()))
    }
    region_map = {
        reg: idx for idx, reg in enumerate(sorted(df["Order Region"].dropna().unique()))
    }

    df["shipping_mode_encoded"] = df["Shipping Mode"].map(shipping_mode_map)
    df["region_encoded"] = df["Order Region"].map(region_map)

    feature_cols = [
        "Days for shipment (scheduled)",
        "Order Item Quantity",
        "Order Item Discount Rate",
        "shipping_mode_encoded",
        "region_encoded",
        "order_day_of_week",
        "order_month",
    ]
    target_col = "Late_delivery_risk"

    clean_df = df[feature_cols + [target_col]].dropna()
    X = clean_df[feature_cols]
    y = clean_df[target_col]

    # Stratified split preserves the exact late vs. on-time ratio in train & test
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    clf = RandomForestClassifier(
        n_estimators=150,
        max_depth=12,
        min_samples_split=10,
        random_state=42,
        n_jobs=-1,
    )
    clf.fit(X_train, y_train)

    preds = clf.predict(X_test)
    probs = clf.predict_proba(X_test)[:, 1]

    acc = accuracy_score(y_test, preds)
    prec = precision_score(y_test, preds)
    rec = recall_score(y_test, preds)
    f1 = f1_score(y_test, preds)
    auc = roc_auc_score(y_test, probs)

    print("\n--- Real DataCo Late Delivery Risk Classifier Evaluation ---")
    print(f"Accuracy:  {acc:.4f}")
    print(f"Precision: {prec:.4f}")
    print(f"Recall:    {rec:.4f}")
    print(f"F1 Score:  {f1:.4f}")
    print(f"ROC-AUC:   {auc:.4f}")

    os.makedirs(os.path.dirname(RISK_MODEL_PATH), exist_ok=True)
    artifact = {
        "model": clf,
        "feature_cols": feature_cols,
        "shipping_mode_map": shipping_mode_map,
        "region_map": region_map,
        "metrics": {
            "accuracy": round(acc, 4),
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "roc_auc": round(auc, 4),
        },
        "dataset_source": "Kaggle DataCo Smart Supply Chain Dataset (180,519 rows)",
    }
    joblib.dump(artifact, RISK_MODEL_PATH)
    print(f"[SUCCESS] Risk classifier saved -> {RISK_MODEL_PATH}\n")


if __name__ == "__main__":
    train_delivery_risk_classifier()