# Dunn-Edwards | PriceIQ

Customer-branded PriceIQ proof of concept for SAP pricing agreement visibility, pricing exception investigation and a mock Sales Admin bulk price-change workflow. This is a customer-specific demonstration workspace, not an official Dunn-Edwards corporate product.

## Current demo capabilities

- Executive agreement overview and expiry outlook
- Agreement explorer with global region, district and sales-rep filters
- Statistical anomaly investigation with shared global guardrail flags
- Descriptive peer comparison scoped within material, unit and selected region
- Pricing opportunity review candidates, with Block-level guardrail candidates excluded
- Expiry and renewal monitoring
- Customer agreement profiles
- Multi-file CSV / XLSX / XLS upload on non-overview pages; uploads are session-only
- Uploaded Data Preview
- Global Guardrail Settings page with demo role switch, editable placeholder thresholds, settings audit history and stacking illustration
- Six-step Bulk Price Change Workflow mockup:
  1. Identify expiring agreements by 30 / 31–60 / 61–90 day windows, customer, material, region, district and sales rep; checkbox selection and District 33 A933 demo sample filter
  2. Extend agreements or edit new prices and validity dates
  3. Apply a bulk percentage increase to selected SKUs, set effective date and exclude rep / DSM hold lines
  4. Run Pass / Warning / Block checks with reasons; accept flags with comments or return lines
  5. Submit batch for approval, record approve / reject / return decision and audit trail
  6. Simulate SAP posting with success/failure summary and demo condition record numbers

## Run locally

Python 3.11 is recommended.

```bash
python -m venv .venv
# Windows:
.venv\\Scripts\\activate
# macOS/Linux:
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Demo workflow notes

- Start on Executive Overview and use the expiry-window action buttons to open Bulk Price Change Workflow.
- Use District 33 / A933 sample checkbox where records are available.
- Select rows using the checkboxes, then preview an extension or price change.
- For the bulk price increase example, select the relevant material/SKU set, enter +3%, choose an effective date and mark held rows.
- Visit Guardrail Settings to change the minimum margin live. The shared rules are used by Agreement Explorer, AI Anomaly Detection, Pricing Opportunity Finder and Workflow Step 4.
- Switch between Pricing Manager and Sales Admin User to demonstrate editable versus read-only guardrail settings.
- Workflow approval and SAP posting are simulated only. No source agreement or SAP record is changed.

## Data mapping and outstanding source dependencies

The app maps common employee-number columns (including EmplNo / Employee_No) to the sales-rep field when present in an uploaded extract. Region and district filters use the fields already present in the agreement extract.

The separate Patricia-provided ZSVU rep-to-region/district mapping extract was not present in the repository at build time. Therefore the customer → assigned rep → ZSVU region/district lookup chain is not yet validated against that source. The demo must not represent the current region/rep mapping as production-verified.

The current sample does not include confirmed ZRPM retail, ZCPG bracket, Expo, ZPRA/ZPRP secondary discount or product cost fields, nor the actual rep / DSM hold list. Those fields are mocked in the demo and are labelled as such in the UI. The 50% minimum margin, 20% maximum discount, 50% peer variance, 4.0–5.5 size ratio and 25% stacked discount are placeholder defaults for Sales Admin review, not approved policy.

## Important controls and limitations

- All guardrail settings are Streamlit session state for demonstration. Audit entries are not persisted to a durable database.
- Demo role switch (Pricing Manager / Sales Admin User) is not production authorization. Production must use enterprise identity and server-side RBAC.
- Workflow approval, condition record IDs and SAP posting are mockups. No SAP API is called.
- No POS explosion changes are made. Phase 1 POS ETL remains outside this prototype.
- Agreement values are SAP-maintained condition/agreement values, not necessarily realized invoice prices.
- The supplied extract does not establish validated price elasticity, demand response, actual gross/pocket margin, realized revenue uplift or optimized selling prices.
- Mock retail, bracket, Expo, secondary discount and cost figures are deterministic illustrations only. Replace them with approved source data before business decisions.
- Use approved and anonymized data for demonstrations. Keep the GitHub repository private if it contains customer SAP extracts.

## Dependencies

Streamlit, pandas, NumPy, scikit-learn, openpyxl and xlrd. No external AI API key is required.
