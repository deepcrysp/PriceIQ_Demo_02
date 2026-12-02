
from pathlib import Path
from io import BytesIO
import base64
from zoneinfo import ZoneInfo
import re
import warnings

import numpy as np
import pandas as pd
import streamlit as st

from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

# ============================================================
# PRICEIQ CONFIGURATION
# ============================================================

st.set_page_config(
    page_title="Dunn-Edwards | PriceIQ",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

APP_TITLE = "PriceIQ"
APP_SUBTITLE = "Pricing Intelligence & Margin Governance | Customer Workspace"

INDIA_TZ = ZoneInfo("Asia/Kolkata")


# ============================================================
# UI STYLING
# ============================================================

st.markdown(
    """
    <style>
    :root { --de-orange:#F15A24; --de-ink:#171717; --de-cream:#F7F5F1; --de-line:#E8E3DC; }
    .stApp { background: #FBFAF8; color: var(--de-ink); }
    .block-container { padding-top: 1.25rem; padding-bottom: 2rem; max-width: 1500px; }
    [data-testid="stSidebar"] { background: #F2F0EC; border-right: 1px solid var(--de-line); }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p { color:#333; }
    div[data-testid="stMetric"] { background:#FFFFFF; border:1px solid var(--de-line); padding:15px 16px; border-radius:12px; box-shadow:0 2px 8px rgba(23,23,23,.035); }
    div[data-testid="stMetric"] label { color:#69645F; font-weight:600; }
    div[data-testid="stMetricValue"] { color:#171717; font-weight:750; }
    .stButton>button, .stDownloadButton>button { border-radius:8px; border:1px solid #D9D1C8; font-weight:650; }
    .stButton>button[kind="primary"] { background:var(--de-orange); border-color:var(--de-orange); color:white; }
    .stTabs [data-baseweb="tab"][aria-selected="true"] { color:var(--de-orange); border-bottom-color:var(--de-orange); }
    .stProgress > div > div { background:var(--de-orange); }
    .priceiq-header { font-size:1.7rem; font-weight:750; letter-spacing:-.025em; margin-bottom:0; color:#171717; }
    .priceiq-subheader { color:#6B625C; margin-top:.2rem; font-size:.94rem; }
    .de-topline { height:5px; background:linear-gradient(90deg,#F15A24 0 18%,#171717 18% 100%); border-radius:4px; margin:0 0 1.1rem 0; }
    .de-brand-note { color:#746B64; font-size:.78rem; letter-spacing:.08em; text-transform:uppercase; font-weight:700; }
    h1,h2,h3 { color:#171717; letter-spacing:-.02em; }
    </style>
    """,
    unsafe_allow_html=True,
)



# Dunn-Edwards customer logo supplied for this POC. Embedded so app.py is portable.
DE_LOGO_WEBP_B64 = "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"
try:
    st.sidebar.image(BytesIO(base64.b64decode(DE_LOGO_WEBP_B64)), width=185)
except Exception:
    st.sidebar.markdown("## Dunn-Edwards PAINTS")
st.sidebar.markdown('<div class="de-brand-note">Pricing Intelligence Workspace</div>', unsafe_allow_html=True)
st.markdown('<div class="de-topline"></div>', unsafe_allow_html=True)

# ============================================================
# DATA DISCOVERY AND LOADING
# ============================================================

def find_data_file():
    """
    Search common deployment locations for customer_agreements.csv.
    """

    current_dir = Path(__file__).resolve().parent

    possible_paths = [
        current_dir / "data" / "customer_agreements.csv",
        current_dir / "customer_agreements.csv",
        current_dir / "PriceIQ_Customer_Adapted" / "data" / "customer_agreements.csv",
    ]

    for path in possible_paths:
        if path.exists():
            return path

    # Recursive fallback
    matches = list(current_dir.rglob("customer_agreements.csv"))

    if matches:
        return matches[0]

    return None


def normalize_column_name(column):
    """
    Convert SAP and source column names into normalized names.
    """

    column = str(column).strip().lower()
    column = re.sub(r"[^a-z0-9]+", "_", column)
    column = re.sub(r"_+", "_", column)

    return column.strip("_")


COLUMN_ALIASES = {
    "customer": [
        "customer",
        "customer_id",
        "customer_number",
        "customer_no",
        "customer_code",
        "sold_to",
        "sold_to_party",
        "kunnr",
        "debtor",
    ],

    "material": [
        "material",
        "material_id",
        "material_number",
        "material_no",
        "product",
        "product_id",
        "product_code",
        "matnr",
    ],

    "unit": [
        "unit",
        "uom",
        "sales_unit",
        "base_unit",
        "unit_of_measure",
        "meins",
        "vrkme",
    ],

    "agreement_value": [
        "agreement_value",
        "agreement_price",
        "price",
        "pricing_value",
        "condition_value",
        "condition_rate",
        "rate",
        "value",
        "kbetr",
        "net_price",
    ],

    "valid_from": [
        "valid_from",
        "validity_start",
        "start_date",
        "effective_from",
        "date_from",
        "datab",
    ],

    "valid_to": [
        "valid_to",
        "validity_end",
        "end_date",
        "effective_to",
        "date_to",
        "datbi",
    ],

    "region": [
        "region",
        "sales_region",
        "region_name",
    ],

    "district": [
        "district",
        "sales_district",
        "district_name",
    ],

    "agreement_type": [
        "agreement_type",
        "condition_type",
        "condition",
        "agreement_category",
        "kschl",
    ],

    "agreement_id": [
        "agreement_id",
        "agreement_number",
        "contract_number",
        "condition_record",
        "condition_record_number",
        "knumh",
    ],

    "currency": [
        "currency",
        "currency_code",
        "waers",
    ],

    "sales_rep": ["sales_rep", "assigned_rep", "emplno", "employee_no", "employee_number", "rep", "salesperson"],

    "description": [
        "description",
        "material_description",
        "product_description",
        "maktx",
    ],
}


def normalize_dataframe(df):
    """
    Normalize SAP columns and create standard fields.
    """

    df = df.copy()

    df.columns = [
        normalize_column_name(c)
        for c in df.columns
    ]

    # Resolve aliases
    for standard_name, aliases in COLUMN_ALIASES.items():

        if standard_name in df.columns:
            continue

        for alias in aliases:
            normalized_alias = normalize_column_name(alias)

            if normalized_alias in df.columns:
                df.rename(
                    columns={normalized_alias: standard_name},
                    inplace=True,
                )
                break

    # Required fields
    required_defaults = {
        "customer": "Unknown",
        "material": "Unknown",
        "unit": "Unknown",
        "agreement_value": np.nan,
        "valid_from": pd.NaT,
        "valid_to": pd.NaT,
        "region": "Unknown",
        "district": "Unknown",
        "agreement_type": "Unknown",
        "agreement_id": "Not Available",
        "currency": "Not Provided",
        "description": "",
        "sales_rep": "Not Mapped",
    }

    for column, default_value in required_defaults.items():

        if column not in df.columns:
            df[column] = default_value

    # Standardize IDs and categories
    for column in [
        "customer",
        "material",
        "unit",
        "region",
        "district",
        "agreement_type",
        "agreement_id",
        "currency",
        "sales_rep",
    ]:
        df[column] = (
            df[column]
            .fillna("Unknown")
            .astype(str)
            .str.strip()
        )

    df["agreement_value"] = pd.to_numeric(
        df["agreement_value"],
        errors="coerce",
    )

    df["valid_from"] = pd.to_datetime(
        df["valid_from"],
        errors="coerce",
    )

    df["valid_to"] = pd.to_datetime(
        df["valid_to"],
        errors="coerce",
    )

    # Stable internal row identifier
    df = df.reset_index(drop=True)
    df["_row_id"] = np.arange(len(df))

    return df


@st.cache_data(show_spinner="Loading SAP agreement data...")
def load_data(file_path, modified_time):
    """
    Load the customer agreement CSV.
    modified_time helps Streamlit refresh its cache when the file changes.
    """

    df = pd.read_csv(
        file_path,
        low_memory=False,
    )

    return normalize_dataframe(df)


# ============================================================
# DATA SOURCE: SESSION UPLOAD OR REPOSITORY DEFAULT
# ============================================================

if st.session_state.get("priceiq_page_nav", "Executive Overview") != "Executive Overview":
    st.sidebar.markdown("### Data source")
    uploaded_files = st.sidebar.file_uploader(
        "Upload agreement data (CSV or Excel)",
        type=["csv", "xlsx", "xls"],
        accept_multiple_files=True,
        help="Upload one or more SAP agreement extracts. Files remain in this browser session only.",
    )
    
    def read_uploaded_agreement(uploaded_file):
        if uploaded_file.name.lower().endswith(".csv"):
            frame = pd.read_csv(uploaded_file, low_memory=False)
        else:
            frame = pd.read_excel(uploaded_file)
        if frame.empty:
            raise ValueError(f"{uploaded_file.name} contains no rows.")
        normalized = normalize_dataframe(frame)
        normalized["source_file"] = uploaded_file.name
        return normalized
    
    try:
        if uploaded_files:
            frames = []
            for uploaded_file in uploaded_files:
                try:
                    frames.append(read_uploaded_agreement(uploaded_file))
                except Exception as upload_error:
                    st.sidebar.error(f"{uploaded_file.name}: {upload_error}")
            if not frames:
                st.error("No uploaded files could be read. Check file format and column headers.")
                st.stop()
            raw_df = pd.concat(frames, ignore_index=True)
            raw_df = raw_df.reset_index(drop=True)
            raw_df["_row_id"] = np.arange(len(raw_df))
            st.sidebar.success(f"Using {len(frames)} file(s), {len(raw_df):,} rows.")
            st.sidebar.caption("Uploads are session-only and are not stored in GitHub.")
        else:
            data_file = find_data_file()
            if data_file is None:
                st.info("Upload a CSV or Excel agreement extract in the sidebar to begin.")
                st.stop()
            raw_df = load_data(str(data_file), data_file.stat().st_mtime)
            raw_df["source_file"] = data_file.name
            st.sidebar.caption(f"Using repository data: {data_file.name}")
    except Exception as error:
        st.error(f"Unable to load agreement data: {error}")
        st.stop()
    
    if raw_df.empty:
        st.warning("The agreement dataset is empty.")
        st.stop()
    
else:
    uploaded_files = []

# ============================================================
# COMMON HELPERS
# ============================================================

def format_number(value):
    if pd.isna(value):
        return "N/A"

    return f"{value:,.2f}"


def format_integer(value):
    if pd.isna(value):
        return "0"

    return f"{int(value):,}"


def get_today():
    return (
        pd.Timestamp.now(INDIA_TZ)
        .tz_localize(None)
        .normalize()
    )


def get_expiry_days(df):
    return (df["valid_to"] - get_today()).dt.days


def safe_percentage(numerator, denominator):
    if denominator == 0 or pd.isna(denominator):
        return 0

    return numerator / denominator * 100


def show_page_header(title, subtitle=None):
    st.markdown(
        f'<p class="priceiq-header">{title}</p>',
        unsafe_allow_html=True,
    )

    if subtitle:
        st.markdown(
            f'<p class="priceiq-subheader">{subtitle}</p>',
            unsafe_allow_html=True,
        )


def display_download_button(df, filename, label="Download CSV"):
    if df.empty:
        return

    csv = df.to_csv(index=False).encode("utf-8")

    st.download_button(
        label=label,
        data=csv,
        file_name=filename,
        mime="text/csv",
    )


def get_material_unit_dispersion(df, minimum_records=5):
    """
    Calculate descriptive agreement-value variation by material and unit.
    """

    valid = df[
        df["agreement_value"].notna()
        & (df["agreement_value"] > 0)
    ].copy()

    if valid.empty:
        return pd.DataFrame()

    result = (
        valid.groupby(["material", "unit"])
        ["agreement_value"]
        .agg(
            agreement_count="count",
            median_value="median",
            minimum_value="min",
            maximum_value="max",
            average_value="mean",
            standard_deviation="std",
        )
        .reset_index()
    )

    result = result[
        result["agreement_count"] >= minimum_records
    ].copy()

    result["range_vs_median_pct"] = (
        (
            result["maximum_value"]
            - result["minimum_value"]
        )
        / result["median_value"].replace(0, np.nan)
    ) * 100

    result["coefficient_of_variation_pct"] = (
        result["standard_deviation"]
        / result["average_value"].replace(0, np.nan)
    ) * 100

    return result.sort_values(
        "range_vs_median_pct",
        ascending=False,
    )


# ============================================================
# ANOMALY DETECTION ENGINE
# ============================================================

def detect_anomalies(source_df):
    """
    Detect unusual agreement records using:
    1. Material/unit price dispersion
    2. Isolation Forest on agreement values
    3. Repeated agreement patterns
    4. Overlapping validity periods

    These are investigation signals, not confirmed pricing violations.
    """

    df = source_df.copy().reset_index(drop=True)

    df["anomaly_score"] = 0.0
    df["anomaly_type"] = ""
    df["anomaly_reason"] = ""
    df["severity"] = "Normal"
    df["is_anomaly"] = False

    flag_reasons = [[] for _ in range(len(df))]
    flag_types = [[] for _ in range(len(df))]
    scores = np.zeros(len(df), dtype=float)

    def add_flag(indexes, category, reason, score):
        for idx in indexes:
            if 0 <= idx < len(df):
                flag_types[idx].append(category)
                flag_reasons[idx].append(reason)
                scores[idx] += score

    # --------------------------------------------------------
    # 1. Material/unit price dispersion
    # --------------------------------------------------------

    valid_prices = df[
        df["agreement_value"].notna()
        & (df["agreement_value"] > 0)
    ]

    for (material, unit), group in valid_prices.groupby(
        ["material", "unit"],
        sort=False,
    ):

        if len(group) < 5:
            continue

        median_value = group["agreement_value"].median()

        if pd.isna(median_value) or median_value <= 0:
            continue

        deviation = (
            (group["agreement_value"] - median_value)
            / median_value
        ).abs()

        unusual = group[deviation >= 0.50]

        if not unusual.empty:
            add_flag(
                unusual.index.tolist(),
                "Price dispersion",
                "Agreement value differs by at least 50% "
                "from the material/unit median.",
                2.0,
            )

    # --------------------------------------------------------
    # 2. Isolation Forest
    # --------------------------------------------------------

    model_data = df[
        df["agreement_value"].notna()
        & (df["agreement_value"] > 0)
    ].copy()

    if len(model_data) >= 30:

        log_values = np.log1p(
            model_data["agreement_value"].values
        ).reshape(-1, 1)

        # Fit on a sample for scalability with large SAP extracts.
        if len(log_values) > 50000:
            rng = np.random.RandomState(42)
            sample_positions = rng.choice(
                len(log_values),
                size=50000,
                replace=False,
            )
            training_values = log_values[sample_positions]
        else:
            training_values = log_values

        model = IsolationForest(
            n_estimators=100,
            contamination=0.03,
            random_state=42,
            n_jobs=-1,
        )

        model.fit(training_values)

        predictions = model.predict(log_values)

        anomaly_positions = np.where(predictions == -1)[0]

        if len(anomaly_positions):
            anomaly_indexes = (
                model_data.index[anomaly_positions].tolist()
            )

            add_flag(
                anomaly_indexes,
                "Statistical outlier",
                "Agreement value was identified as unusual "
                "relative to the overall value distribution.",
                1.0,
            )

    # --------------------------------------------------------
    # 3. Repeated agreement patterns
    # --------------------------------------------------------

    duplicate_columns = [
        "customer",
        "material",
        "unit",
        "agreement_value",
    ]

    duplicate_mask = df.duplicated(
        subset=duplicate_columns,
        keep=False,
    )

    duplicate_indexes = df.index[duplicate_mask].tolist()

    if duplicate_indexes:
        add_flag(
            duplicate_indexes,
            "Repeated pattern",
            "Repeated customer, material, unit, and agreement value.",
            1.0,
        )

    # --------------------------------------------------------
    # 4. Overlapping validity periods
    # --------------------------------------------------------

    overlap_df = df[
        df["valid_from"].notna()
        & df["valid_to"].notna()
    ].copy()

    overlap_indexes = []

    grouping_columns = [
        "customer",
        "material",
        "unit",
    ]

    for _, group in overlap_df.groupby(
        grouping_columns,
        sort=False,
    ):

        group = group.sort_values("valid_from")

        maximum_end_date = None

        for row in group.itertuples():

            current_start = row.valid_from
            current_end = row.valid_to

            if (
                maximum_end_date is not None
                and current_start <= maximum_end_date
            ):
                overlap_indexes.append(row.Index)

            if (
                maximum_end_date is None
                or current_end > maximum_end_date
            ):
                maximum_end_date = current_end

    if overlap_indexes:
        add_flag(
            overlap_indexes,
            "Validity overlap",
            "Agreement validity period overlaps with another "
            "agreement for the same customer/material/unit.",
            2.0,
        )

    # --------------------------------------------------------
    # Combine results
    # --------------------------------------------------------

    df["anomaly_score"] = scores

    df["anomaly_type"] = [
        "; ".join(sorted(set(items)))
        for items in flag_types
    ]

    df["anomaly_reason"] = [
        " ".join(dict.fromkeys(items))
        for items in flag_reasons
    ]

    df["is_anomaly"] = df["anomaly_score"] > 0

    def determine_severity(row):
        if not row["is_anomaly"]:
            return "Normal"

        if (
            row["anomaly_score"] >= 3
            or "Price dispersion" in row["anomaly_type"]
            and row["anomaly_score"] >= 4
        ):
            return "High"

        return "Medium"

    df["severity"] = df.apply(
        determine_severity,
        axis=1,
    )

    # Apply the same global rules used by agreement review and the workflow.
    guarded = evaluate_global_guardrails(df)
    df["guardrail_status"] = guarded["guardrail_status"].values
    df["guardrail_reason"] = guarded["guardrail_reason"].values
    df["retail_price"] = guarded["retail_price"].values
    df["customer_bracket_price"] = guarded["customer_bracket_price"].values
    df["regional_peer_median"] = guarded["regional_peer_median"].values
    df["is_anomaly"] = df["is_anomaly"] | (df["guardrail_status"] != "Pass")
    df.loc[df["guardrail_status"] == "Block", "severity"] = "High"
    df.loc[(df["guardrail_status"] == "Warning") & (df["severity"] == "Normal"), "severity"] = "Medium"
    df["anomaly_type"] = np.where(
        df["guardrail_status"] != "Pass",
        df["anomaly_type"].astype(str) + "; Global guardrail",
        df["anomaly_type"],
    )
    df["anomaly_reason"] = np.where(
        df["guardrail_status"] != "Pass",
        df["anomaly_reason"].astype(str) + " " + df["guardrail_reason"].astype(str),
        df["anomaly_reason"],
    )
    return df



# ============================================================
# GLOBAL GUARDRAILS + DEMO WORKFLOW HELPERS
# ============================================================

DEFAULT_GUARDRAILS = {
    "minimum_margin_pct": 50.0,
    "maximum_discount_pct": 20.0,
    "peer_variance_pct": 50.0,
    "size_ratio_min": 4.0,
    "size_ratio_max": 5.5,
    "maximum_stacked_discount_pct": 25.0,
    "role": "Pricing Manager",
}

for _key, _value in DEFAULT_GUARDRAILS.items():
    st.session_state.setdefault("priceiq_guardrail_" + _key, _value)
st.session_state.setdefault("priceiq_guardrail_audit", [])
st.session_state.setdefault("priceiq_workflow_selected", [])
st.session_state.setdefault("priceiq_workflow_batch", None)
st.session_state.setdefault("priceiq_workflow_approved", False)
st.session_state.setdefault("priceiq_workflow_posted", False)

def guardrail_settings():
    return {
        key: st.session_state.get("priceiq_guardrail_" + key, value)
        for key, value in DEFAULT_GUARDRAILS.items()
        if key != "role"
    }

def add_demo_price_context(frame):
    """Add explicitly mocked retail/bracket/cost context where source fields are absent."""
    out = frame.copy()
    base = pd.to_numeric(out.get("agreement_value"), errors="coerce").fillna(0).clip(lower=0)
    # These are deterministic demo-only assumptions, not Dunn-Edwards source data.
    out["retail_price_demo"] = (base * 1.18).round(2)
    out["bracket_price_demo"] = (out["retail_price_demo"] * 0.92).round(2)
    out["expo_price_demo"] = (out["retail_price_demo"] * 0.95).round(2)
    out["product_cost_demo"] = (base * 0.55).round(2)
    return out

def evaluate_global_guardrails(frame):
    """Apply one shared ruleset to agreement rows. Retail/bracket/cost are demo assumptions."""
    if frame is None or frame.empty:
        return frame.copy() if frame is not None else pd.DataFrame()
    d = add_demo_price_context(frame)
    rules = guardrail_settings()
    price = pd.to_numeric(d["agreement_value"], errors="coerce").fillna(0)
    retail = d["retail_price_demo"]
    bracket = d["bracket_price_demo"]
    cost = d["product_cost_demo"]
    margin_floor = cost / max(0.0001, (1 - rules["minimum_margin_pct"] / 100))
    discount_pct = ((retail - price) / retail.replace(0, np.nan) * 100).fillna(0)
    peer = d.groupby(["material", "unit", "region"])["agreement_value"].transform("median")
    peer_gap = ((peer - price) / peer.replace(0, np.nan) * 100).fillna(0)
    expo = d["expo_price_demo"]
    # Stacking illustration: lowest of bracket, agreement and Expo, less a mock 5% secondary discount.
    lowest_eligible = pd.concat([bracket, price, expo], axis=1).min(axis=1)
    secondary_discount = lowest_eligible * 0.05
    stacked_net = lowest_eligible - secondary_discount
    stacked_discount_pct = ((retail - stacked_net) / retail.replace(0, np.nan) * 100).fillna(0)
    stacked_margin = ((stacked_net - cost) / stacked_net.replace(0, np.nan) * 100).fillna(0)
    # Check 5GL / 1GL size consistency only where both sizes exist for a customer/material.
    size_lookup = d[d["unit"].astype(str).isin(["1GL", "5GL"])].pivot_table(
        index=["customer", "material"], columns="unit", values="agreement_value", aggfunc="median"
    )
    ratio_map = {}
    if "1GL" in size_lookup.columns and "5GL" in size_lookup.columns:
        ratios = size_lookup["5GL"] / size_lookup["1GL"].replace(0, np.nan)
        ratio_map = ratios.to_dict()
    size_ratio = [ratio_map.get((r.customer, r.material), np.nan) for r in d[["customer", "material"]].itertuples(index=False)]
    statuses, reasons = [], []
    for i in range(len(d)):
        flags = []
        status = "Pass"
        if price.iloc[i] < margin_floor.iloc[i] or stacked_net.iloc[i] < margin_floor.iloc[i]:
            flags.append("Below margin floor after stacking")
            status = "Block"
        if price.iloc[i] > retail.iloc[i]:
            flags.append("Above retail: should not flow to POS")
            if status != "Block": status = "Warning"
        if price.iloc[i] > bracket.iloc[i]:
            flags.append("Above customer bracket: agreement may not win at register")
            if status != "Block": status = "Warning"
        if discount_pct.iloc[i] > rules["maximum_discount_pct"]:
            flags.append("Discount exceeds configured maximum")
            if status != "Block": status = "Warning"
        if stacked_discount_pct.iloc[i] > rules["maximum_stacked_discount_pct"]:
            flags.append("Stacked net discount exceeds combined limit")
            status = "Block"
        if abs(peer_gap.iloc[i]) > rules["peer_variance_pct"]:
            flags.append("Outside regional peer variance threshold")
            if status != "Block": status = "Warning"
        if pd.notna(size_ratio[i]) and not (rules["size_ratio_min"] <= size_ratio[i] <= rules["size_ratio_max"]):
            flags.append("5GL / 1GL size price ratio outside configured range")
            if status != "Block": status = "Warning"
        statuses.append(status)
        reasons.append("; ".join(flags) if flags else "Within configured demo guardrails")
    d["guardrail_status"] = statuses
    d["guardrail_reason"] = reasons
    d["retail_price"] = d["retail_price_demo"]
    d["customer_bracket_price"] = d["bracket_price_demo"]
    d["regional_peer_median"] = peer
    d["stacked_net_price_demo"] = stacked_net
    d["stacked_margin_pct_demo"] = stacked_margin
    d["size_ratio_5gl_to_1gl_demo"] = size_ratio
    d["gap_to_retail_pct"] = ((price - retail) / retail.replace(0, np.nan) * 100).round(1)
    d["gap_to_bracket_pct"] = ((price - bracket) / bracket.replace(0, np.nan) * 100).round(1)
    return d

def workflow_line_checks(frame):
    """Check proposed workflow prices using current global placeholder rules."""
    d = frame.copy()
    rules = guardrail_settings()
    retail = pd.to_numeric(d["retail_price"], errors="coerce").fillna(0)
    cost = pd.to_numeric(d["product_cost"], errors="coerce").fillna(0)
    price = pd.to_numeric(d["new_price"], errors="coerce").fillna(0)
    floor = cost / max(0.0001, (1 - rules["minimum_margin_pct"] / 100))
    statuses, reasons = [], []
    for i in range(len(d)):
        flags = []
        status = "Pass"
        bracket = float(d.iloc[i].get("bracket_price", retail.iloc[i] * 0.92))
        expo = float(d.iloc[i].get("expo_price", retail.iloc[i] * 0.95))
        lowest = min(bracket, price.iloc[i], expo)
        stacked_net = lowest * 0.95
        stacked_margin = ((stacked_net - cost.iloc[i]) / stacked_net * 100) if stacked_net > 0 else -100
        if price.iloc[i] < floor.iloc[i] or stacked_net < floor.iloc[i] or stacked_margin < rules["minimum_margin_pct"]:
            flags.append("Below margin floor after stacking")
            status = "Block"
        if price.iloc[i] > retail.iloc[i]:
            flags.append("Above retail price")
            if status != "Block": status = "Warning"
        if price.iloc[i] > bracket:
            flags.append("Above customer bracket")
            if status != "Block": status = "Warning"
        if retail.iloc[i] > 0 and ((retail.iloc[i] - price.iloc[i]) / retail.iloc[i] * 100) > rules["maximum_discount_pct"]:
            flags.append("Discount exceeds maximum")
            if status != "Block": status = "Warning"
        if retail.iloc[i] > 0 and ((retail.iloc[i] - stacked_net) / retail.iloc[i] * 100) > rules["maximum_stacked_discount_pct"]:
            flags.append("Stacked discount exceeds combined limit")
            status = "Block"
        if flags:
            statuses.append(status); reasons.append("; ".join(flags))
        else:
            statuses.append(status); reasons.append("Within configured demo guardrails")
    d["check_status"] = statuses
    d["check_reason"] = reasons
    return d

# ============================================================
# SIDEBAR AND GLOBAL FILTERS
# ============================================================

st.sidebar.markdown(
    f"""
    <div>
        <h2 style="margin-bottom:0;">{APP_TITLE}</h2>
        <p style="color:#64748B;margin-top:0;">
            {APP_SUBTITLE}
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)

st.sidebar.caption(
    f"Loaded records: {len(raw_df):,}"
)

pages = [
    "Executive Overview",
    "Agreement Explorer",
    "AI Anomaly Detection",
    "Pricing Intelligence",
    "Pricing Opportunity Finder",
    "Expiry & Renewals",
    "Price Benchmark",
    "Customer Profile",
    "Margin Guardrail Sandbox",
    "Data Readiness",
    "Bulk Price Change Workflow",
    "Guardrail Settings",
    "Uploaded Data Preview",
]

page = st.sidebar.radio(
    "Navigation",
    pages,
    index=0,
    key="priceiq_page_nav",
)

st.sidebar.divider()
st.sidebar.subheader("Data Filters")

region_options = sorted(
    raw_df["region"].dropna().astype(str).unique().tolist()
)

selected_regions = st.sidebar.multiselect(
    "Region",
    region_options,
    default=region_options,
)

filtered_by_region = raw_df[
    raw_df["region"].astype(str).isin(selected_regions)
].copy()

district_options = sorted(
    filtered_by_region["district"]
    .dropna()
    .astype(str)
    .unique()
    .tolist()
)

selected_districts = st.sidebar.multiselect(
    "District",
    district_options,
    default=district_options,
)

filtered_df = filtered_by_region[
    filtered_by_region["district"].astype(str).isin(
        selected_districts
    )
].copy()

rep_options = sorted(filtered_df["sales_rep"].dropna().astype(str).unique().tolist())
selected_reps = st.sidebar.multiselect("Sales Rep", rep_options, default=rep_options)
filtered_df = filtered_df[filtered_df["sales_rep"].astype(str).isin(selected_reps)].copy()

st.sidebar.divider()

st.sidebar.caption(
    "PriceIQ POC | SAP Agreement Data"
)

st.sidebar.caption(
    "Agreement values are not necessarily realized transaction prices."
)


# ============================================================
# EXECUTIVE OVERVIEW 2.0
# ============================================================

if page == "Executive Overview":

    show_page_header(
        "Executive Overview",
        "Pricing visibility, agreement exposure, and areas requiring commercial review.",
    )

    data = filtered_df.copy()

    if data.empty:
        st.warning("No records available for the selected filters.")
        st.stop()

    anomalies = detect_anomalies(data)

    total_agreements = len(data)
    total_customers = data["customer"].nunique()
    total_materials = data["material"].nunique()

    anomaly_data = anomalies[
        anomalies["is_anomaly"]
    ].copy()

    anomaly_count = len(anomaly_data)

    high_count = int(
        (anomaly_data["severity"] == "High").sum()
    )

    medium_count = int(
        (anomaly_data["severity"] == "Medium").sum()
    )

    expiry_days = get_expiry_days(data)

    expired_count = int((expiry_days < 0).sum())
    expiry_30 = int(expiry_days.between(0, 30).sum())
    expiry_60 = int(expiry_days.between(31, 60).sum())
    expiry_90 = int(expiry_days.between(61, 90).sum())

    st.subheader("Agreement Portfolio")

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Agreement Records",
        f"{total_agreements:,}",
    )

    c2.metric(
        "Customers",
        f"{total_customers:,}",
    )

    c3.metric(
        "Materials",
        f"{total_materials:,}",
    )

    c4.metric(
        "Anomaly Flags",
        f"{anomaly_count:,}",
    )

    st.divider()

    st.subheader("Where Attention Is Needed")

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("High-Severity Flags", f"{high_count:,}")
    c2.metric("Medium-Severity Flags", f"{medium_count:,}")
    c3.metric("Expired Agreements", f"{expired_count:,}")
    c4.metric("Expiring in 30 Days", f"{expiry_30:,}")

    st.divider()

    st.subheader("Agreement Expiry Outlook")

    expiry_summary = pd.DataFrame({
        "Expiry Window": [
            "Already expired",
            "Next 30 days",
            "31–60 days",
            "61–90 days",
        ],
        "Agreements": [
            expired_count,
            expiry_30,
            expiry_60,
            expiry_90,
        ],
    })

    col1, col2 = st.columns([1, 2])

    with col1:
        st.dataframe(
            expiry_summary,
            hide_index=True,
            use_container_width=True,
        )

    with col2:
        st.bar_chart(
            expiry_summary.set_index("Expiry Window")
        )

    st.caption("Start a bulk action directly from an expiry window:")
    eb1, eb2, eb3 = st.columns(3)
    for _col, _label, _bucket in [
        (eb1, "Open next 30 days", "Next 30 days"),
        (eb2, "Open 31–60 days", "31–60 days"),
        (eb3, "Open 61–90 days", "61–90 days"),
    ]:
        with _col:
            if st.button(_label, key="open_expiry_" + _bucket):
                st.session_state["wf_expiry_bucket"] = _bucket
                st.session_state["priceiq_page_nav"] = "Bulk Price Change Workflow"
                st.rerun()

    st.divider()

    st.subheader("Materials with High Agreement-Value Variation")

    dispersion = get_material_unit_dispersion(data)

    if not dispersion.empty:

        display = dispersion.head(10).copy()

        display = display.rename(columns={
            "material": "Material",
            "unit": "Unit",
            "agreement_count": "Agreement Count",
            "median_value": "Median Agreement Value",
            "minimum_value": "Minimum Value",
            "maximum_value": "Maximum Value",
            "range_vs_median_pct": "Range vs Median (%)",
        })

        display["Range vs Median (%)"] = (
            display["range_vs_median_pct"].round(1)
            if "range_vs_median_pct" in display.columns
            else display["Range vs Median (%)"].round(1)
        )

        st.dataframe(
            display[
                [
                    "Material",
                    "Unit",
                    "Agreement Count",
                    "Median Agreement Value",
                    "Minimum Value",
                    "Maximum Value",
                    "Range vs Median (%)",
                ]
            ],
            hide_index=True,
            use_container_width=True,
        )

        st.caption(
            "Large variation is a review signal. It may reflect "
            "customer-specific terms, contract timing, or other "
            "commercial differences."
        )

    else:
        st.info(
            "Not enough comparable records to calculate price variation."
        )

    st.divider()

    st.subheader("Customers Requiring Agreement Review")

    if not anomaly_data.empty:

        customer_review = (
            anomaly_data.groupby("customer")
            .agg(
                flagged_agreements=("customer", "size"),
            )
            .reset_index()
            .sort_values(
                "flagged_agreements",
                ascending=False,
            )
            .head(10)
        )

        st.dataframe(
            customer_review.rename(columns={
                "customer": "Customer",
                "flagged_agreements": "Flagged Agreements",
            }),
            hide_index=True,
            use_container_width=True,
        )

    else:
        st.info("No anomaly flags found for the selected filters.")

    st.divider()

    st.subheader("Suggested Management Actions")

    a, b, c = st.columns(3)

    with a:
        st.markdown("**1. Review pricing variation**")
        st.write(
            "Investigate materials with a wide spread in maintained "
            "agreement values."
        )

    with b:
        st.markdown("**2. Prioritize renewals**")
        st.write(
            "Review expired and soon-to-expire agreements with "
            "commercial teams."
        )

    with c:
        st.markdown("**3. Investigate unusual records**")
        st.write(
            "Review outliers, repeated agreement patterns, and "
            "overlapping validity periods."
        )

    st.caption(
        "Data limitation: Currency codes, invoice quantities, realized "
        "prices, costs, rebates, and freight are not available in the "
        "current extracts. No revenue or margin impact is inferred."
    )


# ============================================================
# AGREEMENT EXPLORER
# ============================================================

elif page == "Agreement Explorer":

    show_page_header(
        "Agreement Explorer",
        "Search, filter, and inspect SAP pricing agreement records.",
    )

    data = filtered_df.copy()

    search_text = st.text_input(
        "Search customer, material, or agreement ID",
        "",
    )

    if search_text.strip():

        search = search_text.strip().lower()

        mask = (
            data["customer"].str.lower().str.contains(
                search,
                na=False,
            )
            | data["material"].str.lower().str.contains(
                search,
                na=False,
            )
            | data["agreement_id"].str.lower().str.contains(
                search,
                na=False,
            )
        )

        data = data[mask]

    col1, col2, col3 = st.columns(3)

    with col1:
        agreement_types = sorted(
            data["agreement_type"].unique().tolist()
        )

        selected_types = st.multiselect(
            "Agreement Type",
            agreement_types,
            default=agreement_types,
        )

    with col2:
        units = sorted(data["unit"].unique().tolist())

        selected_units = st.multiselect(
            "Unit",
            units,
            default=units,
        )

    with col3:
        date_filter = st.selectbox(
            "Validity",
            [
                "All Agreements",
                "Currently Valid",
                "Expired",
                "Upcoming",
            ],
        )

    data = data[
        data["agreement_type"].isin(selected_types)
        & data["unit"].isin(selected_units)
    ]

    today = get_today()

    if date_filter == "Currently Valid":
        data = data[
            (data["valid_from"].isna() | (data["valid_from"] <= today))
            & (data["valid_to"].isna() | (data["valid_to"] >= today))
        ]

    elif date_filter == "Expired":
        data = data[data["valid_to"] < today]

    elif date_filter == "Upcoming":
        data = data[data["valid_from"] > today]

    st.metric("Matching Agreement Records", f"{len(data):,}")
    data = evaluate_global_guardrails(data)
    status_counts = data["guardrail_status"].value_counts()
    gc1, gc2, gc3 = st.columns(3)
    gc1.metric("Pass", int(status_counts.get("Pass", 0)))
    gc2.metric("Warning", int(status_counts.get("Warning", 0)))
    gc3.metric("Block", int(status_counts.get("Block", 0)))

    display_columns = [
        "agreement_id", "agreement_type", "customer", "material", "description",
        "unit", "agreement_value", "retail_price", "customer_bracket_price",
        "regional_peer_median", "guardrail_status", "guardrail_reason",
        "valid_from", "valid_to", "region", "district", "sales_rep", "currency",
    ]

    st.caption("Retail, bracket and cost-related checks use clearly labelled demo assumptions until approved source extracts are supplied.")
    st.dataframe(
        data[display_columns],
        hide_index=True,
        use_container_width=True,
    )

    display_download_button(
        data[display_columns],
        "priceiq_agreement_records.csv",
    )


# ============================================================
# AI ANOMALY DETECTION
# ============================================================

elif page == "AI Anomaly Detection":

    show_page_header(
        "AI Anomaly Detection",
        "Identify unusual agreement patterns and investigate the underlying records.",
    )

    anomaly_df = detect_anomalies(filtered_df)

    flagged = anomaly_df[
        anomaly_df["is_anomaly"]
    ].copy()

    if flagged.empty:
        st.success(
            "No anomaly signals were detected for the selected filters."
        )
        st.stop()

    # Summary metrics
    high_count = int(
        (flagged["severity"] == "High").sum()
    )

    medium_count = int(
        (flagged["severity"] == "Medium").sum()
    )

    c1, c2, c3 = st.columns(3)

    c1.metric("Flagged Agreements", f"{len(flagged):,}")
    c2.metric("High Severity", f"{high_count:,}")
    c3.metric("Medium Severity", f"{medium_count:,}")

    st.divider()

    st.subheader("Filter Anomaly Signals")

    f1, f2 = st.columns(2)

    with f1:
        severity_options = ["High", "Medium"]

        selected_severity = st.multiselect(
            "Severity",
            severity_options,
            default=severity_options,
        )

    with f2:
        anomaly_categories = sorted(
            set(
                category
                for value in flagged["anomaly_type"].fillna("")
                for category in value.split("; ")
                if category
            )
        )

        selected_categories = st.multiselect(
            "Anomaly Category",
            anomaly_categories,
            default=anomaly_categories,
        )

    display = flagged[
        flagged["severity"].isin(selected_severity)
        & flagged["anomaly_type"].apply(
            lambda value: any(
                category in value.split("; ")
                for category in selected_categories
            )
        )
    ].copy()

    if display.empty:
        st.info("No records match the selected anomaly filters.")
        st.stop()

    display["source_row"] = display["_row_id"].astype(str)

    table_columns = [
        "source_row",
        "severity",
        "anomaly_type",
        "customer",
        "material",
        "unit",
        "agreement_value",
        "retail_price",
        "customer_bracket_price",
        "regional_peer_median",
        "guardrail_status",
        "guardrail_reason",
        "valid_from",
        "valid_to",
        "anomaly_score",
        "anomaly_reason",
    ]

    st.dataframe(
        display[table_columns],
        hide_index=True,
        use_container_width=True,
    )

    download_df = display[table_columns].drop(
        columns=["source_row"]
    )

    display_download_button(
        download_df,
        "priceiq_anomaly_review.csv",
        "Download Flagged Agreements",
    )

    st.divider()

    st.subheader("Investigate an Agreement")

    selected_row_id = st.selectbox(
        "Select agreement to investigate",
        display["source_row"].tolist(),
        format_func=lambda row_id: (
            display.loc[
                display["source_row"] == row_id,
                "customer",
            ].iloc[0]
            + " | "
            + display.loc[
                display["source_row"] == row_id,
                "material",
            ].iloc[0]
            + " | Row "
            + row_id
        ),
    )

    selected = display[
        display["source_row"] == selected_row_id
    ].iloc[0]

    st.markdown("**Agreement details**")

    d1, d2, d3, d4 = st.columns(4)

    d1.metric("Customer", str(selected["customer"]))
    d2.metric("Material", str(selected["material"]))
    d3.metric("Agreement Value", format_number(selected["agreement_value"]))
    d4.metric("Severity", str(selected["severity"]))

    st.markdown("**Why was this agreement flagged?**")

    st.write(selected["anomaly_reason"])

    st.caption(
        "An anomaly is a signal for investigation, not proof of an "
        "incorrect agreement or commercial policy violation."
    )

    st.divider()

    # Comparable agreements
    st.subheader("Comparable Agreement Analysis")

    peers = anomaly_df[
        (anomaly_df["material"] == selected["material"])
        & (anomaly_df["unit"] == selected["unit"])
        & (anomaly_df["_row_id"] != int(selected["_row_id"]))
        & anomaly_df["agreement_value"].notna()
        & (anomaly_df["agreement_value"] > 0)
    ].copy()

    if not peers.empty:

        peer_median = peers["agreement_value"].median()
        peer_min = peers["agreement_value"].min()
        peer_max = peers["agreement_value"].max()

        selected_value = selected["agreement_value"]

        p1, p2, p3, p4 = st.columns(4)

        p1.metric("Comparable Records", f"{len(peers):,}")
        p2.metric("Peer Median", format_number(peer_median))
        p3.metric("Peer Minimum", format_number(peer_min))
        p4.metric("Peer Maximum", format_number(peer_max))

        if pd.notna(selected_value) and peer_median > 0:

            difference = (
                (selected_value - peer_median)
                / peer_median
            ) * 100

            st.write(
                f"Selected agreement is **{difference:+.1f}%** "
                "relative to the comparable agreement median."
            )

        peer_display = peers[
            [
                "customer",
                "material",
                "unit",
                "agreement_value",
                "valid_from",
                "valid_to",
                "anomaly_type",
            ]
        ].sort_values(
            "agreement_value",
            ascending=True,
        )

        st.dataframe(
            peer_display.head(100),
            hide_index=True,
            use_container_width=True,
        )

    else:
        st.info("No comparable agreements are available.")

    st.divider()

    st.subheader("Customer and Material Agreement History")

    history = anomaly_df[
        (anomaly_df["customer"] == selected["customer"])
        & (anomaly_df["material"] == selected["material"])
        & (anomaly_df["unit"] == selected["unit"])
    ].copy()

    if not history.empty:

        history = history.sort_values("valid_from")

        st.dataframe(
            history[
                [
                    "agreement_id",
                    "agreement_value",
                    "valid_from",
                    "valid_to",
                    "severity",
                    "anomaly_type",
                ]
            ],
            hide_index=True,
            use_container_width=True,
        )

    st.divider()

    st.subheader("Suggested Review Guidance")

    if "Price dispersion" in selected["anomaly_type"]:
        st.write(
            "Review the agreement against other customer agreements "
            "for the same material and unit. Check customer-specific "
            "terms, volume commitments, and validity dates."
        )

    if "Validity overlap" in selected["anomaly_type"]:
        st.write(
            "Check whether overlapping validity periods are intentional "
            "or represent multiple active conditions."
        )

    if "Repeated pattern" in selected["anomaly_type"]:
        st.write(
            "Check whether repeated agreement patterns represent "
            "separate conditions, versions, or duplicate records."
        )

    if "Statistical outlier" in selected["anomaly_type"]:
        st.write(
            "Review the value against the original SAP condition record "
            "and comparable agreements. Statistical outliers are not "
            "automatically incorrect."
        )

    with st.expander("Anomaly Detection Methodology"):

        st.markdown("""
        **Price dispersion**

        Flags agreement values that differ by at least 50% from the
        median for the same material and unit, where at least five
        comparable records exist.

        **Isolation Forest**

        Identifies unusual agreement values relative to the overall
        agreement-value distribution. The model uses log-transformed
        agreement values. Its output is an anomaly signal, not a
        probability of error.

        **Repeated patterns**

        Identifies repeated customer, material, unit, and agreement-value
        combinations. Repetition may be valid.

        **Validity overlaps**

        Identifies overlapping validity periods for the same customer,
        material, and unit.

        **Severity**

        Severity is a rule-based prioritization aid. It is not a
        confirmed business-risk classification.
        """)


# ============================================================
# PRICING INTELLIGENCE
# ============================================================

elif page == "Pricing Intelligence":

    show_page_header(
        "Pricing Intelligence",
        "Understand agreement-value distribution and variation across materials and customers.",
    )

    data = filtered_df.copy()

    valid = data[
        data["agreement_value"].notna()
        & (data["agreement_value"] > 0)
    ].copy()

    if valid.empty:
        st.warning("No valid agreement values available.")
        st.stop()

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Records with Values",
        f"{len(valid):,}",
    )

    c2.metric(
        "Median Agreement Value",
        format_number(valid["agreement_value"].median()),
    )

    c3.metric(
        "Average Agreement Value",
        format_number(valid["agreement_value"].mean()),
    )

    c4.metric(
        "Distinct Materials",
        f"{valid['material'].nunique():,}",
    )

    st.divider()

    st.subheader("Agreement Value Distribution")

    st.bar_chart(
        valid["agreement_value"]
        .clip(upper=valid["agreement_value"].quantile(0.99))
        .value_counts(bins=20)
        .sort_index()
    )

    st.caption(
        "The chart caps values at the 99th percentile for readability. "
        "This does not change the underlying source data."
    )

    st.divider()

    st.subheader("Material-Level Price Variation")

    dispersion = get_material_unit_dispersion(valid)

    if not dispersion.empty:

        st.dataframe(
            dispersion.rename(columns={
                "material": "Material",
                "unit": "Unit",
                "agreement_count": "Agreement Count",
                "median_value": "Median Value",
                "minimum_value": "Minimum Value",
                "maximum_value": "Maximum Value",
                "range_vs_median_pct": "Range vs Median (%)",
                "coefficient_of_variation_pct": "Coefficient of Variation (%)",
            }),
            hide_index=True,
            use_container_width=True,
        )

    else:
        st.info("Insufficient records for material-level comparison.")

    st.divider()

    st.subheader("Agreement Value by Unit")

    unit_summary = (
        valid.groupby("unit")["agreement_value"]
        .agg(
            agreement_count="count",
            median_value="median",
            average_value="mean",
            minimum_value="min",
            maximum_value="max",
        )
        .reset_index()
        .sort_values("agreement_count", ascending=False)
    )

    st.dataframe(
        unit_summary,
        hide_index=True,
        use_container_width=True,
    )

    st.caption(
        "Different units should not be compared directly. "
        "The analysis is descriptive and does not account for "
        "contract-specific commercial terms."
    )


# ============================================================
# PRICING OPPORTUNITY FINDER
# ============================================================

elif page == "Pricing Opportunity Finder":

    show_page_header(
        "Pricing Opportunity Finder",
        "Identify customer-material agreements that may warrant commercial pricing review.",
    )

    data = evaluate_global_guardrails(filtered_df.copy())

    data = data[
        data["material"].notna()
        & data["unit"].notna()
        & data["customer"].notna()
        & data["agreement_value"].notna()
        & (data["agreement_value"] > 0)
    ].copy()

    if data.empty:
        st.warning(
            "No valid positive agreement values are available for comparison."
        )
        st.stop()

    customer_material = (
        data.groupby(
            ["material", "unit", "region", "customer"],
            dropna=False,
        )
        .agg(
            customer_median_value=("agreement_value", "median"),
            agreement_count=("agreement_value", "size"),
            latest_valid_to=("valid_to", "max"),
            retail_median=("retail_price", "median"),
            bracket_median=("customer_bracket_price", "median"),
            rule_status=("guardrail_status", lambda x: "Block" if (x == "Block").any() else ("Warning" if (x == "Warning").any() else "Pass")),
        )
        .reset_index()
    )

    result_rows = []

    for (material, unit, region), group in customer_material.groupby(
        ["material", "unit", "region"],
        sort=False,
    ):

        if len(group) < 6:
            continue

        values = group["customer_median_value"].to_numpy(
            dtype=float
        )

        customers = group["customer"].tolist()

        for i, row in enumerate(group.itertuples(index=False)):

            peer_values = np.delete(values, i)

            peer_values = peer_values[
                np.isfinite(peer_values)
                & (peer_values > 0)
            ]

            if len(peer_values) < 5:
                continue

            peer_median = float(np.median(peer_values))

            if peer_median <= 0:
                continue

            customer_value = float(row.customer_median_value)

            gap_pct = (
                (peer_median - customer_value)
                / peer_median
            ) * 100

            result_rows.append({
                "material": material,
                "unit": unit,
                "region": region,
                "customer": row.customer,
                "customer_value": customer_value,
                "peer_median": peer_median,
                "retail_median": float(row.retail_median),
                "bracket_median": float(row.bracket_median),
                "rule_status": row.rule_status,
                "gap_pct": gap_pct,
                "peer_customer_count": len(peer_values),
                "agreement_count": int(row.agreement_count),
                "latest_valid_to": row.latest_valid_to,
            })

    opportunity_df = pd.DataFrame(result_rows)

    if opportunity_df.empty:
        st.info(
            "There are not enough material/unit combinations with "
            "at least six distinct customers to create peer comparisons."
        )
        st.stop()

    st.subheader("Review Criteria")

    threshold = st.slider(
        "Flag agreements below peer median by at least (%)",
        min_value=5,
        max_value=50,
        value=15,
        step=5,
    )

    material_options = [
        "All Materials"
    ] + sorted(
        opportunity_df["material"].astype(str).unique().tolist()
    )

    selected_material = st.selectbox(
        "Material",
        material_options,
    )

    candidates = opportunity_df[
        (opportunity_df["gap_pct"] >= threshold)
        & (opportunity_df["rule_status"] != "Block")
    ].copy()

    if selected_material != "All Materials":
        candidates = candidates[
            candidates["material"].astype(str)
            == selected_material
        ]

    candidates = candidates.sort_values(
        "gap_pct",
        ascending=False,
    )

    total_candidates = len(candidates)

    affected_customers = (
        candidates["customer"].nunique()
        if total_candidates else 0
    )

    affected_materials = (
        candidates["material"].nunique()
        if total_candidates else 0
    )

    average_gap = (
        candidates["gap_pct"].mean()
        if total_candidates else 0
    )

    k1, k2, k3, k4 = st.columns(4)

    k1.metric("Review Candidates", f"{total_candidates:,}")
    k2.metric("Customers Affected", f"{affected_customers:,}")
    k3.metric("Materials Affected", f"{affected_materials:,}")
    k4.metric("Average Gap", f"{average_gap:.1f}%")

    st.divider()

    st.subheader("Customer-Material Review Candidates")

    if candidates.empty:
        st.success(
            "No customer-material combinations meet the selected threshold."
        )

    else:

        display = candidates.rename(columns={
            "material": "Material",
            "unit": "Unit",
            "region": "Region",
            "customer": "Customer",
            "customer_value": "Customer Median Agreement Value",
            "peer_median": "Other-Customer Median Value",
            "retail_median": "Mock Retail (ZRPM)",
            "bracket_median": "Mock Customer Bracket (ZCPG)",
            "rule_status": "Global Guardrail Status",
            "gap_pct": "Below Regional Peer Median (%)",
            "peer_customer_count": "Peer Customer Count",
            "agreement_count": "Agreement Records",
            "latest_valid_to": "Latest Valid-To Date",
        }).copy()

        display["Below Peer Median (%)"] = (
            display["Below Peer Median (%)"].round(1)
        )

        display["Customer Median Agreement Value"] = (
            display["Customer Median Agreement Value"].round(2)
        )

        display["Other-Customer Median Value"] = (
            display["Other-Customer Median Value"].round(2)
        )

        st.dataframe(
            display,
            hide_index=True,
            use_container_width=True,
        )

        display_download_button(
            display,
            "priceiq_pricing_review_candidates.csv",
            "Download Review Candidates",
        )

    st.divider()

    st.subheader("Investigate a Candidate")

    if not candidates.empty:

        candidate_labels = candidates.apply(
            lambda row: (
                f"Customer {row['customer']} | "
                f"Material {row['material']} | "
                f"{row['gap_pct']:.1f}% below peer median"
            ),
            axis=1,
        ).tolist()

        selected_label = st.selectbox(
            "Select a customer-material combination",
            candidate_labels,
        )

        selected_position = candidate_labels.index(
            selected_label
        )

        selected = candidates.iloc[selected_position]

        d1, d2, d3 = st.columns(3)

        d1.metric(
            "Customer Median Value",
            format_number(selected["customer_value"]),
        )

        d2.metric(
            "Other-Customer Median",
            format_number(selected["peer_median"]),
        )

        d3.metric(
            "Below Regional Peer Median",
            f"{selected['gap_pct']:.1f}%",
        )

        st.markdown("**Why this candidate was flagged**")

        st.write(
            f"For material **{selected['material']}**, unit "
            f"**{selected['unit']}**, customer **{selected['customer']}** "
            f"has a median maintained agreement value of "
            f"**{format_number(selected['customer_value'])}**."
        )

        st.write(
            f"The median value across "
            f"**{int(selected['peer_customer_count'])} other customers** "
            f"is **{format_number(selected['peer_median'])}**."
        )

        st.info(
            "This is a pricing review signal, not a confirmed underpricing "
            "issue or a quantified revenue opportunity. Differences may "
            "reflect volume commitments, contract terms, geography, product "
            "configuration, or other commercial conditions."
        )

    with st.expander("View Methodology and Limitations"):

        st.markdown("""
        **Comparison method**

        1. Groups agreements by material, unit, and customer.
        2. Calculates the median agreement value for each customer.
        3. Compares that value with the median of other customers for the same material and unit.
        4. Requires at least five other customers in the peer group.
        5. Flags candidates when the customer median is below the selected threshold.

        **Limitations**

        - Currency codes are not available in the current extracts.
        - Agreement values are not necessarily realized invoice prices.
        - Quantities, costs, rebates, freight, and cost-to-serve are unavailable.
        - Comparisons do not account for customer-specific contract terms or volume tiers.
        - No revenue uplift or margin improvement is calculated.
        """)


# ============================================================
# EXPIRY AND RENEWALS
# ============================================================

elif page == "Expiry & Renewals":

    show_page_header(
        "Expiry & Renewals",
        "Monitor agreement validity and prepare renewal actions.",
    )

    data = filtered_df.copy()

    today = get_today()

    data["days_to_expiry"] = (
        data["valid_to"] - today
    ).dt.days

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Expired",
        f"{int((data['days_to_expiry'] < 0).sum()):,}",
    )

    c2.metric(
        "Next 30 Days",
        f"{int(data['days_to_expiry'].between(0, 30).sum()):,}",
    )

    c3.metric(
        "31–60 Days",
        f"{int(data['days_to_expiry'].between(31, 60).sum()):,}",
    )

    c4.metric(
        "61–90 Days",
        f"{int(data['days_to_expiry'].between(61, 90).sum()):,}",
    )

    st.divider()

    expiry_filter = st.selectbox(
        "Select expiry window",
        [
            "All",
            "Expired",
            "Next 30 Days",
            "31–60 Days",
            "61–90 Days",
            "Beyond 90 Days",
        ],
    )

    if expiry_filter == "Expired":
        selected = data[data["days_to_expiry"] < 0]

    elif expiry_filter == "Next 30 Days":
        selected = data[
            data["days_to_expiry"].between(0, 30)
        ]

    elif expiry_filter == "31–60 Days":
        selected = data[
            data["days_to_expiry"].between(31, 60)
        ]

    elif expiry_filter == "61–90 Days":
        selected = data[
            data["days_to_expiry"].between(61, 90)
        ]

    elif expiry_filter == "Beyond 90 Days":
        selected = data[data["days_to_expiry"] > 90]

    else:
        selected = data

    selected = selected.sort_values(
        "valid_to",
        ascending=True,
        na_position="last",
    )

    display_columns = [
        "agreement_id",
        "customer",
        "material",
        "unit",
        "agreement_value",
        "valid_from",
        "valid_to",
        "days_to_expiry",
        "region",
        "district",
    ]

    st.metric(
        "Agreements in Selected Window",
        f"{len(selected):,}",
    )

    st.dataframe(
        selected[display_columns],
        hide_index=True,
        use_container_width=True,
    )

    display_download_button(
        selected[display_columns],
        "priceiq_expiry_renewal_list.csv",
        "Download Renewal Action List",
    )

    st.divider()

    st.subheader("Renewal Workload by Customer")

    renewal_workload = (
        selected.groupby("customer")
        .size()
        .reset_index(name="Agreements Requiring Review")
        .sort_values(
            "Agreements Requiring Review",
            ascending=False,
        )
        .head(15)
    )

    st.dataframe(
        renewal_workload,
        hide_index=True,
        use_container_width=True,
    )


# ============================================================
# PRICE BENCHMARK
# ============================================================

elif page == "Price Benchmark":

    show_page_header(
        "Price Benchmark",
        "Compare maintained agreement values for the same material and unit.",
    )

    data = filtered_df.copy()

    valid = data[
        data["agreement_value"].notna()
        & (data["agreement_value"] > 0)
    ].copy()

    if valid.empty:
        st.warning("No valid agreement values available.")
        st.stop()

    materials = sorted(
        valid["material"].unique().tolist()
    )

    selected_material = st.selectbox(
        "Select Material",
        materials,
    )

    material_data = valid[
        valid["material"] == selected_material
    ].copy()

    units = sorted(
        material_data["unit"].unique().tolist()
    )

    selected_unit = st.selectbox(
        "Select Unit",
        units,
    )

    benchmark_data = material_data[
        material_data["unit"] == selected_unit
    ].copy()

    if benchmark_data.empty:
        st.info("No comparable records available.")
        st.stop()

    median_value = benchmark_data["agreement_value"].median()
    average_value = benchmark_data["agreement_value"].mean()
    minimum_value = benchmark_data["agreement_value"].min()
    maximum_value = benchmark_data["agreement_value"].max()

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Agreement Records", f"{len(benchmark_data):,}")
    c2.metric("Median Value", format_number(median_value))
    c3.metric("Minimum Value", format_number(minimum_value))
    c4.metric("Maximum Value", format_number(maximum_value))

    st.divider()

    st.subheader("Agreement Values by Customer")

    customer_benchmark = (
        benchmark_data.groupby("customer")
        ["agreement_value"]
        .agg(
            agreement_count="count",
            median_value="median",
            minimum_value="min",
            maximum_value="max",
        )
        .reset_index()
        .sort_values("median_value")
    )

    st.dataframe(
        customer_benchmark,
        hide_index=True,
        use_container_width=True,
    )

    st.divider()

    st.subheader("Agreement-Level Comparison")

    benchmark_display = benchmark_data[
        [
            "agreement_id",
            "customer",
            "material",
            "unit",
            "agreement_value",
            "valid_from",
            "valid_to",
        ]
    ].sort_values(
        "agreement_value",
        ascending=True,
    )

    st.dataframe(
        benchmark_display,
        hide_index=True,
        use_container_width=True,
    )

    display_download_button(
        benchmark_display,
        "priceiq_material_benchmark.csv",
    )

    st.caption(
        "Benchmarking is restricted to the same material and unit. "
        "It does not normalize for customer terms, volumes, geography, "
        "currency, or other commercial conditions."
    )


# ============================================================
# CUSTOMER PROFILE
# ============================================================

elif page == "Customer Profile":

    show_page_header(
        "Customer Profile",
        "View agreement coverage and pricing patterns for an individual customer.",
    )

    data = filtered_df.copy()

    customers = sorted(
        data["customer"].unique().tolist()
    )

    if not customers:
        st.warning("No customers available.")
        st.stop()

    selected_customer = st.selectbox(
        "Select Customer",
        customers,
    )

    customer_data = data[
        data["customer"] == selected_customer
    ].copy()

    customer_data["days_to_expiry"] = (
        customer_data["valid_to"] - get_today()
    ).dt.days

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Agreement Records",
        f"{len(customer_data):,}",
    )

    c2.metric(
        "Materials",
        f"{customer_data['material'].nunique():,}",
    )

    c3.metric(
        "Expired Agreements",
        f"{int((customer_data['days_to_expiry'] < 0).sum()):,}",
    )

    c4.metric(
        "Expiring in 30 Days",
        f"{int(customer_data['days_to_expiry'].between(0, 30).sum()):,}",
    )

    st.divider()

    st.subheader("Customer Agreement History")

    st.dataframe(
        customer_data[
            [
                "agreement_id",
                "agreement_type",
                "material",
                "description",
                "unit",
                "agreement_value",
                "valid_from",
                "valid_to",
                "region",
                "district",
            ]
        ].sort_values(
            "valid_from",
            ascending=False,
        ),
        hide_index=True,
        use_container_width=True,
    )

    display_download_button(
        customer_data,
        f"priceiq_customer_{selected_customer}.csv",
        "Download Customer Agreements",
    )

    st.divider()

    st.subheader("Agreement Records by Material")

    material_summary = (
        customer_data.groupby("material")
        .agg(
            agreement_count=("agreement_value", "size"),
            median_value=("agreement_value", "median"),
            minimum_value=("agreement_value", "min"),
            maximum_value=("agreement_value", "max"),
        )
        .reset_index()
        .sort_values(
            "agreement_count",
            ascending=False,
        )
    )

    st.dataframe(
        material_summary,
        hide_index=True,
        use_container_width=True,
    )

    st.divider()

    st.subheader("Customer Agreement Value Distribution")

    customer_values = customer_data[
        customer_data["agreement_value"].notna()
        & (customer_data["agreement_value"] > 0)
    ]

    if not customer_values.empty:

        st.bar_chart(
            customer_values["agreement_value"]
            .value_counts(bins=15)
            .sort_index()
        )

    else:
        st.info("No valid agreement values available for this customer.")


# ============================================================
# MARGIN GUARDRAIL SANDBOX
# ============================================================

elif page == "Margin Guardrail Sandbox":

    show_page_header(
        "Margin Guardrail Sandbox",
        "Test hypothetical pricing guardrails using user-supplied commercial assumptions.",
    )

    st.info(
        "This is a scenario calculator. The current SAP extracts do not "
        "contain product costs or list prices, so these values must be "
        "entered by the user. Results are hypothetical, not actual margins."
    )

    st.subheader("Scenario Inputs")

    col1, col2 = st.columns(2)

    with col1:

        product_cost = st.number_input(
            "Assumed Product Cost",
            min_value=0.0,
            value=50.0,
            step=1.0,
        )

        list_price = st.number_input(
            "Assumed List Price",
            min_value=0.0,
            value=100.0,
            step=1.0,
        )

        proposed_price = st.number_input(
            "Proposed Agreement Price",
            min_value=0.0,
            value=85.0,
            step=1.0,
        )

    with col2:

        minimum_margin_pct = st.slider(
            "Minimum Margin (%)",
            min_value=0,
            max_value=90,
            value=25,
        )

        maximum_discount_pct = st.slider(
            "Maximum Discount (%)",
            min_value=0,
            max_value=90,
            value=20,
        )

    st.divider()

    if list_price <= 0:
        st.error("List price must be greater than zero.")

    elif product_cost < 0:
        st.error("Product cost cannot be negative.")

    else:

        minimum_margin = minimum_margin_pct / 100
        maximum_discount = maximum_discount_pct / 100

        margin_floor = (
            product_cost / (1 - minimum_margin)
            if minimum_margin < 1
            else float("inf")
        )

        discount_floor = (
            list_price * (1 - maximum_discount)
        )

        recommended_floor = max(
            margin_floor,
            discount_floor,
        )

        proposed_discount = (
            (list_price - proposed_price) / list_price
        ) * 100

        proposed_margin = (
            (proposed_price - product_cost) / proposed_price
            * 100
            if proposed_price > 0
            else np.nan
        )

        st.subheader("Scenario Results")

        r1, r2, r3 = st.columns(3)

        r1.metric(
            "Margin-Based Floor",
            format_number(margin_floor),
        )

        r2.metric(
            "Discount-Based Floor",
            format_number(discount_floor),
        )

        r3.metric(
            "Recommended Price Floor",
            format_number(recommended_floor),
        )

        st.divider()

        result1, result2, result3 = st.columns(3)

        result1.metric(
            "Proposed Discount",
            f"{proposed_discount:.1f}%",
        )

        result2.metric(
            "Hypothetical Margin",
            (
                f"{proposed_margin:.1f}%"
                if pd.notna(proposed_margin)
                else "N/A"
            ),
        )

        result3.metric(
            "Price vs Guardrail",
            (
                f"{proposed_price - recommended_floor:,.2f}"
                if np.isfinite(recommended_floor)
                else "N/A"
            ),
        )

        if proposed_price < recommended_floor:

            st.error(
                "The proposed price is below the calculated guardrail. "
                "Review the scenario before approval."
            )

        else:

            st.success(
                "The proposed price meets the entered hypothetical guardrails."
            )

        scenario = pd.DataFrame({
            "Metric": [
                "Product Cost",
                "List Price",
                "Proposed Price",
                "Minimum Margin (%)",
                "Maximum Discount (%)",
                "Margin-Based Floor",
                "Discount-Based Floor",
                "Recommended Price Floor",
                "Proposed Discount (%)",
                "Hypothetical Margin (%)",
            ],
            "Value": [
                product_cost,
                list_price,
                proposed_price,
                minimum_margin_pct,
                maximum_discount_pct,
                margin_floor,
                discount_floor,
                recommended_floor,
                proposed_discount,
                proposed_margin,
            ],
        })

        st.dataframe(
            scenario,
            hide_index=True,
            use_container_width=True,
        )

        display_download_button(
            scenario,
            "priceiq_margin_scenario.csv",
            "Download Scenario",
        )

    st.caption(
        "Guardrail formula: maximum of cost divided by one minus "
        "minimum margin, and list price multiplied by one minus "
        "maximum discount. Assumptions are supplied by the user."
    )


# ============================================================
# DATA READINESS
# ============================================================

elif page == "Data Readiness":

    show_page_header(
        "Data Readiness",
        "Assess the available data and identify what is needed for advanced pricing analytics.",
    )

    data = filtered_df.copy()

    total_records = len(data)

    if total_records == 0:
        st.warning("No data available for the selected filters.")
        st.stop()

    st.subheader("Current Data Coverage")

    coverage_fields = [
        "customer",
        "material",
        "unit",
        "agreement_value",
        "valid_from",
        "valid_to",
        "region",
        "district",
        "agreement_type",
        "agreement_id",
        "currency",
    ]

    coverage_rows = []

    for column in coverage_fields:

        if column not in data.columns:
            populated = 0
        else:
            if column == "agreement_value":
                populated = int(data[column].notna().sum())

            elif column in ["valid_from", "valid_to"]:
                populated = int(data[column].notna().sum())

            else:
                populated = int(
                    data[column]
                    .notna()
                    .astype(int)
                    .sum()
                )

        missing = total_records - populated

        coverage_rows.append({
            "Field": column,
            "Populated Records": populated,
            "Missing Records": missing,
            "Coverage (%)": round(
                safe_percentage(populated, total_records),
                1,
            ),
        })

    coverage_df = pd.DataFrame(coverage_rows)

    st.dataframe(
        coverage_df,
        hide_index=True,
        use_container_width=True,
    )

    st.divider()

    st.subheader("Data Quality Checks")

    quality_checks = []

    quality_checks.append({
        "Check": "Missing Customer ID",
        "Records": int(
            data["customer"].isin(["Unknown", "", "nan"]).sum()
        ),
    })

    quality_checks.append({
        "Check": "Missing Material ID",
        "Records": int(
            data["material"].isin(["Unknown", "", "nan"]).sum()
        ),
    })

    quality_checks.append({
        "Check": "Missing Agreement Value",
        "Records": int(
            data["agreement_value"].isna().sum()
        ),
    })

    quality_checks.append({
        "Check": "Missing Unit",
        "Records": int(
            data["unit"].isin(["Unknown", "", "nan"]).sum()
        ),
    })

    quality_checks.append({
        "Check": "Missing Valid-From Date",
        "Records": int(data["valid_from"].isna().sum()),
    })

    quality_checks.append({
        "Check": "Missing Valid-To Date",
        "Records": int(data["valid_to"].isna().sum()),
    })

    quality_checks.append({
        "Check": "Invalid Validity Period",
        "Records": int(
            (
                data["valid_from"].notna()
                & data["valid_to"].notna()
                & (data["valid_from"] > data["valid_to"])
            ).sum()
        ),
    })

    duplicate_count = int(
        data.duplicated(
            subset=[
                "customer",
                "material",
                "unit",
                "agreement_value",
            ],
            keep=False,
        ).sum()
    )

    quality_checks.append({
        "Check": "Repeated Customer-Material-Unit-Value Patterns",
        "Records": duplicate_count,
    })

    quality_df = pd.DataFrame(quality_checks)

    st.dataframe(
        quality_df,
        hide_index=True,
        use_container_width=True,
    )

    st.divider()

    st.subheader("Data Needed for Advanced Pricing Capabilities")

    readiness = pd.DataFrame([
        {
            "Capability": "Agreement Lookup and Visibility",
            "Additional Data Needed": "Not required for basic POC",
            "Current Readiness": "Available",
        },
        {
            "Capability": "Agreement Expiry and Renewal Monitoring",
            "Additional Data Needed": "Accurate validity dates and agreement status",
            "Current Readiness": "Partially available",
        },
        {
            "Capability": "Descriptive Price Benchmarking",
            "Additional Data Needed": "Currency, unit normalization, and commercial terms",
            "Current Readiness": "Partially available",
        },
        {
            "Capability": "True Price Elasticity Modelling",
            "Additional Data Needed": "Historical realized prices, quantities, and demand",
            "Current Readiness": "Not available",
        },
        {
            "Capability": "Demand Forecasting",
            "Additional Data Needed": "Historical sales, volume, seasonality, and demand drivers",
            "Current Readiness": "Not available",
        },
        {
            "Capability": "Actual Gross or Pocket Margin",
            "Additional Data Needed": "Product costs, rebates, freight, and cost-to-serve",
            "Current Readiness": "Not available",
        },
        {
            "Capability": "Competitor Price Intelligence",
            "Additional Data Needed": "Competitor pricing and market reference data",
            "Current Readiness": "Not available",
        },
        {
            "Capability": "Quote Win/Loss Analysis",
            "Additional Data Needed": "Quote history, quoted price, outcome, and competitor context",
            "Current Readiness": "Not available",
        },
    ])

    st.dataframe(
        readiness,
        hide_index=True,
        use_container_width=True,
    )

    st.divider()

    st.subheader("Recommended Data Enrichment")

    st.markdown("""
    **Priority 1: Transaction and sales data**

    - Invoice-level realized selling prices
    - Sales quantities
    - Invoice dates
    - Customer and material identifiers
    - Currency and unit of measure

    **Priority 2: Margin data**

    - Standard and actual product cost
    - Rebates and discounts
    - Freight and logistics
    - Cost-to-serve

    **Priority 3: Commercial intelligence**

    - Quote history
    - Quote win/loss outcomes
    - Competitor pricing
    - Contract and volume-tier terms
    - Customer segmentation

    These datasets will enable more reliable elasticity modelling,
    margin analysis, pricing simulation, and pricing recommendations.
    """)

    st.caption(
        "Readiness assessments reflect the fields available in the "
        "current agreement extracts, not the full SAP environment."
    )


# ============================================================
# UPLOADED DATA PREVIEW
# ============================================================

elif page == "Uploaded Data Preview":

    show_page_header(
        "Uploaded Data Preview",
        "Inspect the normalized agreement records currently loaded in this session.",
    )
    st.caption("Uploaded files are session-only and are not written to GitHub or persisted by this application.")
    c1, c2, c3 = st.columns(3)
    c1.metric("Loaded rows", f"{len(raw_df):,}")
    c2.metric("Customers", f"{raw_df['customer'].nunique():,}")
    c3.metric("Materials", f"{raw_df['material'].nunique():,}")

    if "source_file" in raw_df.columns:
        st.subheader("Source files")
        summary = raw_df.groupby("source_file", dropna=False).size().reset_index(name="Rows")
        st.dataframe(summary.sort_values("Rows", ascending=False), hide_index=True, use_container_width=True)

    st.subheader("Normalized data")
    st.dataframe(raw_df.head(500), hide_index=True, use_container_width=True)

    coverage = pd.DataFrame({
        "Column": raw_df.columns,
        "Non-null rows": [int(raw_df[c].notna().sum()) for c in raw_df.columns],
        "Missing rows": [int(raw_df[c].isna().sum()) for c in raw_df.columns],
        "Data type": [str(raw_df[c].dtype) for c in raw_df.columns],
    })
    st.subheader("Column coverage")
    st.dataframe(coverage, hide_index=True, use_container_width=True)
    display_download_button(raw_df, "priceiq_normalized_agreements.csv", "Download normalized data")


# ============================================================
# GUARDRAIL SETTINGS
# ============================================================

elif page == "Guardrail Settings":

    show_page_header(
        "Global Guardrail Settings",
        "One shared set of commercial rules for agreement review, opportunity analysis and bulk price changes.",
    )
    st.info(
        "All default values below are demo placeholders. Retail, bracket, Expo, secondary discount and cost values "
        "are mocked because they are not present in the supplied A933 agreement extract."
    )
    role = st.selectbox(
        "Demo role",
        ["Pricing Manager", "Sales Admin User"],
        index=0 if st.session_state.get("priceiq_guardrail_role", "Pricing Manager") == "Pricing Manager" else 1,
        key="priceiq_role_switch",
    )
    st.session_state["priceiq_guardrail_role"] = role
    can_edit = role == "Pricing Manager"
    if not can_edit:
        st.warning("Sales Admin User view: settings are read-only. Only Pricing Manager can edit in this demo.")
    else:
        st.caption("Pricing Manager view: editable settings. Production access control must use enterprise identity and role-based authorization.")

    current = guardrail_settings()
    with st.form("priceiq_global_guardrail_form"):
        st.subheader("Global pricing rules")
        min_margin = st.slider("Minimum margin (%)", 0, 90, int(current["minimum_margin_pct"]), 1, disabled=not can_edit)
        max_discount = st.slider("Maximum discount from retail (%)", 0, 90, int(current["maximum_discount_pct"]), 1, disabled=not can_edit)
        peer_variance = st.slider("Regional peer variance threshold (%)", 5, 100, int(current["peer_variance_pct"]), 5, disabled=not can_edit)
        size_min, size_max = st.slider("5GL / 1GL price ratio range", 1.0, 8.0, (float(current["size_ratio_min"]), float(current["size_ratio_max"])), 0.1, disabled=not can_edit)
        stacked_max = st.slider("Maximum combined stacked discount (%)", 0, 80, int(current["maximum_stacked_discount_pct"]), 1, disabled=not can_edit)
        submitted = st.form_submit_button("Save global settings", type="primary", disabled=not can_edit)
    if submitted and can_edit:
        new_values = {
            "minimum_margin_pct": float(min_margin),
            "maximum_discount_pct": float(max_discount),
            "peer_variance_pct": float(peer_variance),
            "size_ratio_min": float(size_min),
            "size_ratio_max": float(size_max),
            "maximum_stacked_discount_pct": float(stacked_max),
        }
        old_values = guardrail_settings()
        changed_at = pd.Timestamp.now(INDIA_TZ).strftime("%Y-%m-%d %H:%M:%S %Z")
        for key, value in new_values.items():
            st.session_state["priceiq_guardrail_" + key] = value
        st.session_state["priceiq_guardrail_audit"].append({
            "Changed By": role,
            "Changed At": changed_at,
            "Old Values": str(old_values),
            "New Values": str(new_values),
        })
        st.success("Global demo guardrails updated. Reopen the other pages to see refreshed flags.")
    st.divider()
    st.subheader("Stacking policy")
    st.caption("Illustrative sequence: retail → bracket price → agreement → Expo → lowest eligible price → allowed ZPRA/ZPRP secondary discounts → net price → margin.")
    customer = st.selectbox("Demo customer", sorted(raw_df["customer"].astype(str).unique())[:100], key="stack_customer")
    material = st.selectbox("Demo material", sorted(raw_df["material"].astype(str).unique())[:100], key="stack_material")
    row = raw_df[(raw_df["customer"].astype(str) == customer) & (raw_df["material"].astype(str) == material)]
    base_price = float(pd.to_numeric(row["agreement_value"], errors="coerce").dropna().median()) if not row.empty and pd.to_numeric(row["agreement_value"], errors="coerce").notna().any() else 100.0
    retail_demo = base_price * 1.18
    bracket_demo = retail_demo * 0.92
    expo_demo = retail_demo * 0.95
    agreement_demo = base_price
    eligible = min(bracket_demo, agreement_demo, expo_demo)
    secondary = min(eligible * (guardrail_settings()["maximum_stacked_discount_pct"] / 100), eligible * 0.05)
    net_demo = eligible - secondary
    cost_demo = base_price * 0.55
    margin_demo = ((net_demo - cost_demo) / net_demo * 100) if net_demo > 0 else 0
    stack = pd.DataFrame([
        ["Retail (ZRPM)", retail_demo, "Mock value"],
        ["Customer bracket (ZCPG)", bracket_demo, "Mock value"],
        ["Agreement", agreement_demo, "SAP agreement value"],
        ["Expo", expo_demo, "Mock value"],
        ["Lowest eligible price", eligible, "Calculated"],
        ["Allowed secondary discounts (ZPRA/ZPRP)", secondary, "Mock 5% illustration; configurable policy ceiling"],
        ["Net price", net_demo, "Calculated"],
        ["Product cost", cost_demo, "Mock value"],
        ["Illustrative margin (%)", margin_demo, "Calculated using mock cost"],
    ], columns=["Stacking step", "Value", "Data status"])
    st.dataframe(stack, hide_index=True, use_container_width=True)
    st.caption("The stacking sequence is a workflow illustration only. Confirm exact ZPRA/ZPRP eligibility, precedence and formulas with Sales Admin before production.")

    st.divider()
    st.subheader("Global rule impact preview")
    checked = evaluate_global_guardrails(raw_df)
    counts = checked["guardrail_status"].value_counts()
    c1, c2, c3 = st.columns(3)
    c1.metric("Pass", f"{int(counts.get('Pass', 0)):,}")
    c2.metric("Warning", f"{int(counts.get('Warning', 0)):,}")
    c3.metric("Block", f"{int(counts.get('Block', 0)):,}")
    st.dataframe(checked[checked["guardrail_status"] != "Pass"][["customer", "material", "unit", "agreement_value", "retail_price", "customer_bracket_price", "regional_peer_median", "guardrail_status", "guardrail_reason"]].head(100), hide_index=True, use_container_width=True)
    if st.session_state["priceiq_guardrail_audit"]:
        st.subheader("Guardrail settings audit history")
        st.dataframe(pd.DataFrame(st.session_state["priceiq_guardrail_audit"]), hide_index=True, use_container_width=True)


# ============================================================
# BULK PRICE CHANGE WORKFLOW (DEMO MOCKUP)
# ============================================================

elif page == "Bulk Price Change Workflow":

    show_page_header(
        "Bulk Price Change Workflow",
        "Move from agreement insight to controlled action: select, change, validate, approve and simulate SAP posting.",
    )
    st.warning("DEMO WORKFLOW ONLY. Price changes, approvals and SAP posting are held in this Streamlit session. No SAP API is called and no source agreement is changed.")
    tabs = st.tabs(["1 · Identify", "2 · Choose action", "3 · Bulk increase", "4 · Guardrail check", "5 · Approval", "6 · SAP posting"])

    with tabs[0]:
        st.subheader("Step 1 — Identify expiring agreements")
        expiry_bucket = st.selectbox("Expiry window", ["Next 30 days", "31–60 days", "61–90 days", "All expiring"], key="wf_expiry_bucket")
        today = get_today()
        days = (pd.to_datetime(raw_df["valid_to"], errors="coerce") - today).dt.days
        if expiry_bucket == "Next 30 days":
            eligible = raw_df[days.between(0, 30)].copy()
        elif expiry_bucket == "31–60 days":
            eligible = raw_df[days.between(31, 60)].copy()
        elif expiry_bucket == "61–90 days":
            eligible = raw_df[days.between(61, 90)].copy()
        else:
            eligible = raw_df[days.between(0, 90)].copy()
        district33_available = eligible["district"].astype(str).str.contains("33", na=False).any()
        use_district33 = st.checkbox("Use A933 demo sample (District 33)", value=bool(district33_available), key="wf_a933_sample")
        if use_district33:
            eligible = eligible[eligible["district"].astype(str).str.contains("33", na=False)].copy()
        fc1, fc2, fc3, fc4 = st.columns(4)
        with fc1:
            cust_q = st.text_input("Customer contains", key="wf_customer_filter")
        with fc2:
            mat_q = st.text_input("Material contains", key="wf_material_filter")
        with fc3:
            region_q = st.selectbox("Region", ["All"] + sorted(eligible["region"].astype(str).unique().tolist()), key="wf_region_filter")
        with fc4:
            rep_q = st.selectbox("Sales rep", ["All"] + sorted(eligible["sales_rep"].astype(str).unique().tolist()), key="wf_rep_filter")
        if cust_q: eligible = eligible[eligible["customer"].astype(str).str.contains(cust_q, case=False, na=False)]
        if mat_q: eligible = eligible[eligible["material"].astype(str).str.contains(mat_q, case=False, na=False)]
        if region_q != "All": eligible = eligible[eligible["region"].astype(str) == region_q]
        if rep_q != "All": eligible = eligible[eligible["sales_rep"].astype(str) == rep_q]
        if "district" in eligible.columns:
            districts = ["All"] + sorted(eligible["district"].astype(str).unique().tolist())
            district_q = st.selectbox("District", districts, key="wf_district_filter")
            if district_q != "All": eligible = eligible[eligible["district"].astype(str) == district_q]
        eligible = eligible.copy()
        eligible["selection_id"] = eligible["_row_id"].astype(str)
        eligible["days_to_expiry"] = (pd.to_datetime(eligible["valid_to"], errors="coerce") - today).dt.days
        st.caption(f"{len(eligible):,} matching agreement records. Select records using the checkboxes below. The A933 / District 33 option uses the available district field; the separate ZSVU rep-to-region extract is still required to validate the mapping.")
        selection_grid = eligible[["selection_id", "customer", "material", "unit", "agreement_value", "valid_from", "valid_to", "region", "district", "sales_rep", "days_to_expiry"]].head(100).copy()
        selection_grid.insert(0, "Select", selection_grid["selection_id"].isin(st.session_state["priceiq_workflow_selected"]))
        editable_selection = st.data_editor(
            selection_grid,
            hide_index=True,
            use_container_width=True,
            num_rows="fixed",
            disabled=[c for c in selection_grid.columns if c != "Select"],
            column_config={"Select": st.column_config.CheckboxColumn("Select", help="Select this agreement for the batch")},
            key="wf_checkbox_selection",
        )
        if st.button("Save selected agreements", key="wf_save_selection"):
            st.session_state["priceiq_workflow_selected"] = editable_selection.loc[editable_selection["Select"], "selection_id"].astype(str).tolist()
            st.success(f"{len(st.session_state['priceiq_workflow_selected'])} agreement(s) selected.")
        st.caption(f"{len(st.session_state['priceiq_workflow_selected'])} agreement(s) selected. Up to 100 rows are shown at a time.")

    with tabs[1]:
        st.subheader("Step 2 — Choose action")
        selected = raw_df[raw_df["_row_id"].astype(str).isin(st.session_state["priceiq_workflow_selected"])].copy()
        if selected.empty:
            st.info("Select agreements in Step 1 first.")
        else:
            action = st.radio("Action", ["Extend agreement", "Update price"], horizontal=True, key="wf_action")
            if action == "Extend agreement":
                new_valid_to = st.date_input("New Valid To date", value=(get_today() + pd.Timedelta(days=365)).date(), key="wf_extend_date")
                if st.button("Preview extension", key="wf_extend_preview"):
                    batch = selected.copy()
                    batch["new_valid_to"] = pd.Timestamp(new_valid_to)
                    batch["as_is_price"] = pd.to_numeric(batch["agreement_value"], errors="coerce").fillna(0)
                    batch["new_price"] = batch["as_is_price"]
                    batch["retail_price"] = batch["as_is_price"] * 1.18
                    batch["bracket_price"] = batch["retail_price"] * 0.92
                    batch["expo_price"] = batch["retail_price"] * 0.95
                    batch["product_cost"] = batch["as_is_price"] * 0.55
                    st.session_state["priceiq_workflow_batch"] = batch
                    st.success(f"Prepared extension preview for {len(batch)} agreements.")
            else:
                grid = selected[["customer", "material", "unit", "agreement_value", "valid_from", "valid_to", "_row_id"]].copy()
                grid = grid.rename(columns={"agreement_value": "as_is_price"})
                grid["new_price"] = grid["as_is_price"]
                edited = st.data_editor(grid, use_container_width=True, hide_index=True, num_rows="fixed", key="wf_price_grid")
                if st.button("Save price grid", key="wf_save_grid"):
                    batch = edited.copy()
                    batch["new_valid_from"] = pd.to_datetime(batch["valid_from"], errors="coerce")
                    batch["new_valid_to"] = pd.to_datetime(batch["valid_to"], errors="coerce")
                    batch["retail_price"] = pd.to_numeric(batch["as_is_price"], errors="coerce").fillna(0) * 1.18
                    batch["bracket_price"] = batch["retail_price"] * 0.92
                    batch["expo_price"] = batch["retail_price"] * 0.95
                    batch["product_cost"] = pd.to_numeric(batch["as_is_price"], errors="coerce").fillna(0) * 0.55
                    st.session_state["priceiq_workflow_batch"] = batch
                    st.success("Editable price grid saved to the session workflow.")

    with tabs[2]:
        st.subheader("Step 3 — Apply bulk price increase")
        selected = raw_df[raw_df["_row_id"].astype(str).isin(st.session_state["priceiq_workflow_selected"])].copy()
        if selected.empty:
            st.info("Select agreements in Step 1 first.")
        else:
            sku_options = sorted(selected["material"].astype(str).unique().tolist())
            selected_skus = st.multiselect("Select SKUs", sku_options, default=sku_options, key="wf_skus")
            increase_pct = st.number_input("Price increase (%)", min_value=-50.0, max_value=100.0, value=3.0, step=0.5, key="wf_increase_pct")
            effective_date = st.date_input("Effective date", value=(get_today() + pd.Timedelta(days=30)).date(), key="wf_effective_date")
            hold_ids = st.multiselect("Hold agreements (rep / DSM requested)", st.session_state["priceiq_workflow_selected"], key="wf_hold_ids")
            hold_note = st.text_input("Hold — requested by", value="Sales Rep / DSM (demo)", key="wf_hold_note")
            batch = selected[selected["material"].astype(str).isin(selected_skus)].copy()
            batch["as_is_price"] = pd.to_numeric(batch["agreement_value"], errors="coerce")
            batch["new_price"] = (batch["as_is_price"] * (1 + increase_pct / 100)).round(2)
            batch["retail_price"] = batch["as_is_price"] * 1.18
            batch["bracket_price"] = batch["retail_price"] * 0.92
            batch["expo_price"] = batch["retail_price"] * 0.95
            batch["product_cost"] = batch["as_is_price"] * 0.55
            batch["new_valid_from"] = pd.Timestamp(effective_date)
            batch["hold_requested"] = batch["_row_id"].astype(str).isin(hold_ids)
            batch["hold_note"] = np.where(batch["hold_requested"], "Hold — requested by " + hold_note, "")
            batch.loc[batch["hold_requested"], "new_price"] = batch.loc[batch["hold_requested"], "as_is_price"]
            st.session_state["priceiq_workflow_batch"] = batch
            st.dataframe(batch[["customer", "material", "unit", "as_is_price", "new_price", "new_valid_from", "valid_to", "hold_requested", "hold_note"]].head(300), hide_index=True, use_container_width=True)
            st.caption("Hold rows are excluded from the proposed increase and remain unchanged.")

    with tabs[3]:
        st.subheader("Step 4 — Guardrail and anomaly check")
        batch = st.session_state.get("priceiq_workflow_batch")
        if batch is None or batch.empty:
            st.info("Prepare a price or extension batch in Step 2 or Step 3.")
        else:
            checked = workflow_line_checks(batch)
            st.dataframe(checked[["customer", "material", "unit", "as_is_price", "new_price", "check_status", "check_reason", "hold_note"]].head(300), hide_index=True, use_container_width=True)
            flags = checked[checked["check_status"] != "Pass"]
            c1, c2, c3 = st.columns(3)
            c1.metric("Pass", int((checked["check_status"] == "Pass").sum()))
            c2.metric("Warning", int((checked["check_status"] == "Warning").sum()))
            c3.metric("Block", int((checked["check_status"] == "Block").sum()))
            if not flags.empty:
                st.subheader("Review flagged lines")
                review_ids = st.multiselect("Select flagged rows to accept with comment", flags.index.tolist(), key="wf_accept_flag_ids")
                review_comment = st.text_input("Reviewer comment", key="wf_review_comment")
                rca, rcb = st.columns(2)
                with rca:
                    if st.button("Accept selected flags", key="wf_accept_flags"):
                        if not review_comment.strip():
                            st.error("Enter a comment before accepting flags.")
                        else:
                            st.session_state["priceiq_workflow_review"] = {"rows": review_ids, "comment": review_comment, "reviewer": st.session_state.get("priceiq_guardrail_role", "Pricing Manager")}
                            st.success("Selected flags accepted with reviewer comment (demo audit).")
                with rcb:
                    if st.button("Return selected lines", key="wf_return_flags"):
                        st.session_state["priceiq_workflow_returned"] = {"rows": review_ids, "reason": review_comment or "Returned for commercial review"}
                        st.warning("Selected lines returned for changes (demo workflow).")
            st.session_state["priceiq_workflow_checked"] = checked

    with tabs[4]:
        st.subheader("Step 5 — Send to approval")
        checked = st.session_state.get("priceiq_workflow_checked")
        if checked is None or checked.empty:
            st.info("Complete Step 4 before submitting.")
        else:
            flags = int((checked["check_status"] != "Pass").sum())
            impact = float((pd.to_numeric(checked["new_price"], errors="coerce").fillna(0) - pd.to_numeric(checked["as_is_price"], errors="coerce").fillna(0)).sum())
            c1, c2, c3 = st.columns(3)
            c1.metric("Records in batch", f"{len(checked):,}")
            c2.metric("Total agreement value change", f"{impact:,.2f}")
            c3.metric("Warnings / blocks", f"{flags:,}")
            if st.button("Submit batch for approval", type="primary", key="wf_submit"):
                st.session_state["priceiq_workflow_batch_summary"] = {"Submitted By": st.session_state.get("priceiq_guardrail_role", "Sales Admin User"), "Submitted At": pd.Timestamp.now(INDIA_TZ).strftime("%Y-%m-%d %H:%M:%S %Z"), "Records": len(checked), "Price Impact": impact, "Flags": flags, "Status": "Pending approval"}
                st.success("Batch submitted to the mock approval queue.")
            summary = st.session_state.get("priceiq_workflow_batch_summary")
            if summary:
                st.dataframe(pd.DataFrame([summary]), hide_index=True, use_container_width=True)
                approver = st.selectbox("Approver decision", ["Pending", "Approve", "Reject", "Return for changes"], key="wf_approval_decision")
                approval_comment = st.text_input("Approver comments", key="wf_approval_comment")
                if st.button("Record approval decision", key="wf_record_decision"):
                    st.session_state["priceiq_workflow_approval"] = {"Decision": approver, "Approver": "Pricing Manager (demo)", "When": pd.Timestamp.now(INDIA_TZ).strftime("%Y-%m-%d %H:%M:%S %Z"), "Comments": approval_comment}
                    st.success("Approval decision recorded in the demo audit trail.")
            audit_rows = []
            if summary:
                audit_rows.append({"Event": "Submitted", "Who": summary.get("Submitted By"), "When": summary.get("Submitted At"), "Why / details": "Batch submitted for approval"})
            if approval:
                audit_rows.append({"Event": approval.get("Decision"), "Who": approval.get("Approver"), "When": approval.get("When"), "Why / details": approval.get("Comments")})
            review = st.session_state.get("priceiq_workflow_review")
            if review:
                audit_rows.append({"Event": "Flag accepted", "Who": review.get("reviewer"), "When": "Current session", "Why / details": review.get("comment")})
            returned = st.session_state.get("priceiq_workflow_returned")
            if returned:
                audit_rows.append({"Event": "Lines returned", "Who": "Reviewer", "When": "Current session", "Why / details": returned.get("reason")})
            if audit_rows:
                st.subheader("Workflow audit trail")
                st.dataframe(pd.DataFrame(audit_rows), hide_index=True, use_container_width=True)

    with tabs[5]:
        st.subheader("Step 6 — Post to SAP (mock)")
        summary = st.session_state.get("priceiq_workflow_batch_summary")
        approval = st.session_state.get("priceiq_workflow_approval")
        if not summary or not approval or approval.get("Decision") != "Approve":
            st.info("A batch must be submitted and approved before the mock SAP posting step.")
        else:
            st.warning("This is a simulated confirmation. No SAP connection or pricing API is configured.")
            if st.button("Simulate SAP posting", type="primary", key="wf_post"):
                batch = st.session_state.get("priceiq_workflow_checked", pd.DataFrame())
                st.session_state["priceiq_workflow_posted"] = True
                posted = batch.copy()
                posted["posting_status"] = "Success (simulated)"
                posted["new_condition_record"] = ["DEMO-" + str(i+1).zfill(6) for i in range(len(posted))]
                st.session_state["priceiq_workflow_posting_result"] = posted
                st.success(f"{len(posted):,} records simulated as posted.")
            result = st.session_state.get("priceiq_workflow_posting_result")
            if result is not None:
                c1, c2, c3 = st.columns(3)
                c1.metric("Records", len(result))
                c2.metric("Success", len(result))
                c3.metric("Failures", 0)
                st.dataframe(result[["customer", "material", "new_price", "posting_status", "new_condition_record"]].head(300), hide_index=True, use_container_width=True)
                st.caption("Audit trail: submitted by, approver, timestamps and comments are retained in this browser session only.")

# ============================================================
# FOOTER
# ============================================================

st.sidebar.divider()

st.sidebar.caption(
    "Dunn-Edwards | PriceIQ Customer POC"
)

st.sidebar.caption(
    "Pricing Intelligence & Margin Governance"
)





