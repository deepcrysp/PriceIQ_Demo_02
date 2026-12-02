# Dunn-Edwards | PriceIQ Sales Admin Demo

Customer-branded pricing intelligence proof of concept. This branch adds a Sales Admin bulk price-change workflow and shared guardrail settings on top of the Dunn-Edwards PriceIQ prototype.

## New Sales Admin capabilities

- Executive Overview hides the file upload control; upload remains available on other pages.
- Global Region, District and Sales Rep filters.
- Optional ZSVU mapping upload for EmplNo/employee_no to Region and District. A933 PE partner-function employee number is used as the assigned-rep lookup key.
- Region-specific material/unit peer medians in anomaly and pricing opportunity analysis.
- Retail (ZRPM), bracket (ZCPG), Expo, secondary discount and product cost demonstration fields. Missing source fields are populated with deterministic illustrative values and are explicitly labelled as mock/demo assumptions.
- Guardrail Settings page with configurable minimum margin, maximum discount, stacked-discount, peer variance, 5GL/1GL consistency and stacking toggles.
- Demo role switch: Pricing Manager can edit settings; Sales Admin user sees them read-only. This is a UI demonstration only, not production identity/RBAC.
- Guardrail settings audit history showing who changed settings, when, and old/new values.
- Price Change Workflow with six steps: identify expiring agreements, extend validity or update price, bulk increase selected SKUs, exclude rep/DSM holds, run guardrails, review warnings/blocks, submit for approval, and simulate SAP posting with generated demo condition record numbers.
- Shared guardrail evaluator used by agreement display, anomaly signals, pricing opportunity screening and the workflow.

## Run locally

Python 3.11 is recommended.

```bash
python -m venv .venv
# Windows PowerShell:
.venv\\Scripts\\Activate.ps1
# If script execution is blocked, use:
.venv\\Scripts\\activate.bat
pip install -r requirements.txt
streamlit run app.py
```

## Data and mappings

The bundled `data/customer_agreements.csv` contains A933 sample agreement rows and includes customer, material, unit, agreement value, validity dates, region, district, employee number, sales rep and partner function. The workflow is seeded from this sample, including District 33 rows.

For an external ZSVU mapping file, upload a CSV or Excel file from a non-Executive page. Expected columns: `EmplNo` (or `employee_no`), `Region`, `District`. The app joins by employee number. Only PE partner-function rows are treated as the assigned sales-rep link when a rep name is absent.

## Guardrail defaults and interpretation

All defaults are placeholders for demo discussion and require confirmation by Sales Admin:
- Minimum margin: 50%
- Maximum discount vs retail: 20%
- Maximum combined stacked discount: 25%
- Peer variance: 50% within Region + Material + Unit
- 5GL/1GL ratio: 4.0–5.5
- Stacking controls for Expo, ZPRA and ZPRP

Where actual ZRPM, ZCPG, Expo, ZPRA/ZPRP or product cost values are missing, the app generates illustrative values. The UI labels these as mock/demo assumptions. Do not interpret them as approved commercial prices or actual margin.

## Workflow limitations

- Workflow state, settings, role selection and audit records are session-scoped and reset when the session restarts.
- The role switch is for demonstration only. Production must use enterprise identity and role-based authorization.
- Approval is simulated. No notification, SAP update, condition record creation or SAP API call occurs.
- Step 6 generates simulated condition record IDs only.
- SKU-to-POS explosion remains in the existing ETL for Phase 1.
- Live SAP posting and production database choice remain out of scope for this demo.
- Real cost and ZSVU/ZRPM/ZCPG/ZPRA/ZPRP/Expo data must be supplied and validated before business use.

## Deploy to Streamlit Community Cloud

Use repository `deepcrysp/PriceIQ_Demo_02`, branch `priceiq-sales-admin-workflow-upgrade`, main file `app.py`. Keep the repository private when it contains customer SAP extracts, subject to company data-handling approval.

This is a customer-specific proof of concept, not an official Dunn-Edwards corporate product.
