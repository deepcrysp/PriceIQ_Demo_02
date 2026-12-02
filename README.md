
# PriceIQ 2.0

AI-powered pricing intelligence proof of concept using SAP pricing agreement data.

## Features

- Executive pricing agreement overview
- SAP agreement explorer
- Machine-learning pricing anomaly detection
- Material and unit price benchmarking
- Agreement expiry and renewal monitoring
- Customer agreement profiles
- Hypothetical margin guardrail sandbox
- Data readiness assessment

## AI and analytics

PriceIQ uses local Python machine learning, including Isolation Forest, along with statistical and rule-based checks.

No external AI API key is required.

Anomaly flags are review indicators, not confirmed pricing violations.

## Data

Place the normalized customer agreement CSV here:

data/customer_agreements.csv

The application also searches nested folders for this file.

## Run locally

Install dependencies:

pip install -r requirements.txt

Start the application:

streamlit run app.py

## Deploy on Streamlit Community Cloud

1. Push the project to GitHub.
2. Open Streamlit Community Cloud.
3. Select the GitHub repository.
4. Set the main file path to app.py.
5. Deploy.

## Data limitations

The current SAP agreement extracts do not contain invoice quantities,
realized selling prices, product costs, rebates, freight or competitor
pricing.

Therefore, this version does not claim to calculate validated price
elasticity, actual customer profitability or optimized selling prices.

These capabilities require additional source data.

## Dec 8 Sales Admin demo branch

See `DEMO_FEEDBACK_IMPLEMENTATION.md` for the implementation checklist and limitations. The `priceiq-dec8-sales-admin-demo` branch adds:

- A six-step price-change workflow (expiry selection, extend/update, bulk increase, guardrail review, approval, simulated SAP posting).
- Global guardrail settings shared by agreement review, anomaly detection, opportunity screening and the workflow.
- Demo Pricing Manager / Sales Admin role switch and session audit of rule changes.
- Region/district filters and PE / EmplNo rep normalization.
- Optional ZSVU lookup file at `data/rep_region_lookup.csv`; use `data/rep_region_lookup_template.csv` as the header template.
- Optional hold file at `data/demo_holds.csv`; use `data/demo_holds_template.csv` as the header template.

**Mock data notice:** Retail (ZRPM), customer bracket (ZCPG), Expo, secondary discounts (ZPRA/ZPRP), product cost and fallback rep/DSM holds are demo assumptions unless the corresponding customer extracts are supplied. All such fields are labelled as mock in the demo. Live SAP posting, production database persistence and production RBAC are not implemented.
