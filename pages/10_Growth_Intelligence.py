"""Streamlit page: explainable subscription propensity and growth opportunities."""
import pandas as pd
import streamlit as st
import plotly.express as px
from pathlib import Path
from src.analytics import prepare_data
from src.subscription_model import train_subscription_model

st.set_page_config(page_title="Growth Intelligence", page_icon="🎯", layout="wide")
st.title("🎯 Growth Intelligence")
st.caption("A leakage-aware, explainable baseline to help prioritise subscription outreach.")
st.info(
    "This model predicts the existing subscription_status label from non-demographic behaviour "
    "fields. It is a portfolio demonstration, not a production decision system. Predictions are "
    "associations, not causal explanations; review fairness and model performance before use."
)
uploaded = st.file_uploader("Upload customer CSV", type=["csv"])
default = Path(__file__).resolve().parents[1] / "customer_shopping_behavior.csv"
if uploaded is not None:
    raw = pd.read_csv(uploaded)
elif default.exists():
    raw = pd.read_csv(default)
else:
    st.warning("Upload a CSV containing subscription_status.")
    st.stop()

data = prepare_data(raw)
if "subscription_status" not in data:
    st.error("The dataset must include subscription_status.")
    st.stop()
with st.expander("Model design and limitations"):
    st.markdown(
        "- Excludes customer identifiers, age, gender and location from model features.\n"
        "- Compares Logistic Regression and Random Forest on a stratified holdout set.\n"
        "- Reports ROC-AUC, balanced accuracy, precision, recall and F1.\n"
        "- Uses permutation importance for global model explanations.\n"
        "- Does not estimate uplift, causal impact, churn, lifetime value or future behaviour."
    )
try:
    result = train_subscription_model(data)
except (ValueError, TypeError) as exc:
    st.error(f"Cannot train the model: {exc}")
    st.stop()

m = result["metrics"]
st.subheader("Holdout performance")
cols = st.columns(5)
for col, label, key in zip(
    cols, ["ROC-AUC", "Balanced accuracy", "Precision", "Recall", "F1"],
    ["roc_auc", "balanced_accuracy", "precision", "recall", "f1"]
):
    col.metric(label, f"{m[key]:.3f}")
st.caption(f"Selected model: {m['model']} · {m['train_rows']} training rows · {m['test_rows']} test rows")
cm = pd.DataFrame(m["confusion_matrix"], index=["Actual No", "Actual Yes"],
                  columns=["Predicted No", "Predicted Yes"])
left, right = st.columns(2)
with left:
    st.markdown("**Confusion matrix**")
    st.dataframe(cm, use_container_width=True)
with right:
    st.markdown("**Global feature importance**")
    imp = result["importance"].head(12).sort_values("importance_mean")
    fig = px.bar(imp, x="importance_mean", y="feature", orientation="h",
                 error_x="importance_std", title="Permutation importance (ROC-AUC decrease)")
    st.plotly_chart(fig, use_container_width=True)

st.subheader("Subscription outreach prioritisation")
st.write("Highest predicted subscription probabilities, based on the model's observed features.")
scored = result["scored_customers"].copy()
show = [c for c in ["subscription_probability", "predicted_subscription", "actual_subscription"] if c in scored]
st.dataframe(scored[show].head(30), use_container_width=True, hide_index=True)
st.download_button(
    "Download scored customer records",
    scored.to_csv(index=False).encode("utf-8"),
    "subscription_propensity_scores.csv", "text/csv"
)
st.warning(
    "Do not automatically target or exclude people based on this score. Validate calibration, "
    "fairness across relevant groups, consent, privacy, and business value with real prospective data."
)
