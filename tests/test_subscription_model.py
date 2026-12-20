import pandas as pd
import pytest
from src.subscription_model import train_subscription_model


def dataset():
    # Repeated patterns with enough members of both classes for a stratified holdout.
    rows = []
    for i in range(80):
        subscribed = i % 2 == 0
        rows.append({
            "Customer ID": i + 1,
            "Subscription Status": "Yes" if subscribed else "No",
            "Purchase Amount (USD)": 80 if subscribed else 25,
            "Previous Purchases": 8 if subscribed else 2,
            "Category": "Clothing" if subscribed else "Accessories",
            "Age": 20 + (i % 40),
            "Gender": "F" if i % 3 else "M",
        })
    return pd.DataFrame(rows)


def test_subscription_model_excludes_target_and_demographics():
    result = train_subscription_model(dataset())
    assert result["metrics"]["roc_auc"] >= 0.5
    assert "subscription_status" not in result["metrics"]["features"]
    assert "age" not in result["metrics"]["features"]
    assert "gender" not in result["metrics"]["features"]
    assert len(result["scored_customers"]) == 80


def test_subscription_model_requires_both_classes():
    frame = dataset()
    frame["Subscription Status"] = "Yes"
    with pytest.raises(ValueError, match="Both subscription classes"):
        train_subscription_model(frame)
