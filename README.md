# Dunn-Edwards | PriceIQ

A Dunn-Edwards customer-branded PriceIQ proof of concept for exploring SAP pricing agreement extracts. The interface uses the supplied Dunn-Edwards logo and an original orange, charcoal and warm-neutral visual theme inspired by the public Dunn-Edwards website. It is a customer-specific POC, not an official Dunn-Edwards corporate product.

## Included capabilities

- Executive agreement overview
- Agreement explorer with region and district filters
- Statistical and Isolation Forest anomaly investigation signals
- Descriptive material/unit agreement-value benchmarking
- Expiry and renewal monitoring
- Customer agreement profiles
- Hypothetical margin guardrail sandbox using user-entered cost, list price and policy assumptions
- Data readiness assessment
- Multi-file CSV, XLSX and XLS upload
- Uploaded Data Preview with source-file summary, normalized rows, column coverage and CSV export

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

## Upload agreement data

Use **Upload agreement data (CSV or Excel)** in the sidebar. One or more CSV, XLSX or XLS files can be uploaded in the same session. The app maps common SAP aliases to normalized fields and combines readable files. Open **Uploaded Data Preview** to inspect the combined data and download a normalized CSV.

Uploads are session-only. They are not saved to GitHub, disk or a persistent database. If no upload is selected, the app reads `data/customer_agreements.csv`.

A sample header and three dummy rows are provided in `data/upload_template.csv`.

## Expected fields

The app recognizes common aliases for customer, material, unit/UOM, agreement value/price, validity dates, region, district, condition/agreement type, agreement/condition record ID, currency and description. Missing optional fields are defaulted for display. Check mappings and data quality before relying on the results. An absent currency value is not assumed to be USD.

## Dunn-Edwards visual direction

The interface applies:
- Supplied Dunn-Edwards logo in the sidebar
- Orange accent, charcoal typography and warm off-white surfaces
- More spacious KPI cards and restrained borders
- Pricing workspace language and customer-facing navigation

This is an original adaptation of broad visual cues from the public Dunn-Edwards site, not a reproduction of its page layouts or proprietary assets beyond the customer logo supplied for this project.

## Streamlit Community Cloud

1. Upload the extracted files to a GitHub repository.
2. Keep any customer data repository private, subject to your organization's approvals.
3. In Streamlit Community Cloud, select the repository and branch.
4. Set main file path to `app.py`.
5. Deploy.

## Data interpretation and limitations

The bundled SAP source is agreement/condition data, not invoice-level transaction history. Agreement values are SAP-maintained values and are not necessarily realized transaction prices.

The extracts do not provide invoice quantities, realized selling prices, product costs, rebates, freight, cost-to-serve, competitor prices or quote history. Therefore:
- Agreement comparisons are descriptive, not market price benchmarks.
- Anomaly flags are review signals, not confirmed pricing violations.
- This POC does not calculate validated price elasticity, demand response, actual gross/pocket margin, realized revenue forecasts or optimized selling prices.
- Margin guardrail scenarios are hypothetical and use assumptions entered by the user.

Use the Data Readiness page to identify the additional data needed for advanced pricing analytics.

## Dependencies

See `requirements.txt`. No external AI API key is required.
