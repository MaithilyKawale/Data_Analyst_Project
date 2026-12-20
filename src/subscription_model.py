"""Explainable subscription-propensity baseline for customer growth decisions.

This is a predictive association tool, not a causal model or a claim of future churn.
It deliberately excludes demographic and identifier columns by default.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score, balanced_accuracy_score, classification_report,
    confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

TARGET = "subscription_status"
EXCLUDED = {
    TARGET, "customer_id", "age", "age_group", "gender", "location",
    "customer_name", "email", "phone", "address",
}


def _binary_target(values: pd.Series) -> pd.Series:
    normalized = values.astype("string").str.strip().str.casefold()
    mapping = {"yes": 1, "true": 1, "1": 1, "subscribed": 1,
               "no": 0, "false": 0, "0": 0, "not subscribed": 0}
    return normalized.map(mapping)


def train_subscription_model(
    frame: pd.DataFrame, test_size: float = 0.25, random_state: int = 42
) -> dict:
    """Train and evaluate a leakage-aware model; return pipeline, metrics and explanations."""
    from src.data_quality import normalize_columns

    data = normalize_columns(frame)
    if TARGET not in data:
        raise ValueError("A subscription_status target column is required.")
    y = _binary_target(data[TARGET])
    valid = y.notna()
    data, y = data.loc[valid].copy(), y.loc[valid].astype(int)
    if y.nunique() != 2 or y.value_counts().min() < 2:
        raise ValueError("Both subscription classes need at least two labelled rows.")

    candidates = [c for c in data.columns if c not in EXCLUDED]
    # Remove columns that are fully missing or constant; target never enters X.
    X = data[candidates].copy()
    X = X.loc[:, X.notna().any() & (X.nunique(dropna=True) > 1)]
    if X.shape[1] == 0:
        raise ValueError("No usable non-demographic behaviour features were found.")

    numeric = X.select_dtypes(include=["number", "bool"]).columns.tolist()
    categorical = [c for c in X.columns if c not in numeric]
    transformers = []
    if numeric:
        transformers.append(("numeric", Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scale", StandardScaler()),
        ]), numeric))
    if categorical:
        transformers.append(("categorical", Pipeline([
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("encode", OneHotEncoder(handle_unknown="ignore")),
        ]), categorical))
    preprocessor = ColumnTransformer(transformers)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=random_state, stratify=y
    )
    models = {
        "Logistic Regression": LogisticRegression(max_iter=1500, class_weight="balanced"),
        "Random Forest": RandomForestClassifier(
            n_estimators=300, min_samples_leaf=2, class_weight="balanced",
            random_state=random_state, n_jobs=-1
        ),
    }
    evaluated = []
    for name, estimator in models.items():
        pipeline = Pipeline([("preprocess", preprocessor), ("model", estimator)])
        pipeline.fit(X_train, y_train)
        probability = pipeline.predict_proba(X_test)[:, 1]
        prediction = (probability >= 0.5).astype(int)
        auc = float(roc_auc_score(y_test, probability))
        evaluated.append((auc, name, pipeline, probability, prediction))
    auc, name, model, probability, prediction = max(evaluated, key=lambda row: row[0])

    metrics = {
        "model": name,
        "roc_auc": auc,
        "accuracy": float(accuracy_score(y_test, prediction)),
        "balanced_accuracy": float(balanced_accuracy_score(y_test, prediction)),
        "precision": float(precision_score(y_test, prediction, zero_division=0)),
        "recall": float(recall_score(y_test, prediction, zero_division=0)),
        "f1": float(f1_score(y_test, prediction, zero_division=0)),
        "confusion_matrix": confusion_matrix(y_test, prediction, labels=[0, 1]).tolist(),
        "test_rows": int(len(y_test)),
        "train_rows": int(len(y_train)),
        "features": list(X.columns),
    }
    importance = permutation_importance(
        model, X_test, y_test, scoring="roc_auc", n_repeats=8,
        random_state=random_state, n_jobs=-1
    )
    explanations = pd.DataFrame({
        "feature": X.columns,
        "importance_mean": importance.importances_mean,
        "importance_std": importance.importances_std,
    }).sort_values("importance_mean", ascending=False, ignore_index=True)
    scored = X.copy()
    scored["subscription_probability"] = model.predict_proba(X)[:, 1]
    scored["predicted_subscription"] = np.where(
        scored["subscription_probability"] >= 0.5, "Likely", "Less likely"
    )
    scored["actual_subscription"] = y.map({1: "Yes", 0: "No"})
    return {
        "model": model, "metrics": metrics, "importance": explanations,
        "scored_customers": scored.sort_values("subscription_probability", ascending=False),
    }
