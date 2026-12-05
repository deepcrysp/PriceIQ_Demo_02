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

---

## Pricing Workbench — M1 database foundation

M1 adds a database foundation without changing the existing Streamlit PriceIQ pages or their current CSV/upload behaviour.

### Technology

- SQLAlchemy 2.x ORM
- PostgreSQL via psycopg 3 for the target deployment
- Alembic schema migrations
- SQLite supported for local schema tests
- Streamlit secrets or `DATABASE_URL` for connection configuration

### Schema

The initial migration creates:

- `reps`, `customers`, `materials`, `agreements`
- `secondary_discounts`, `holds`
- `batches`, `batch_lines`
- `settings`, `audit_log`

Agreement money is stored as integer cents. Percentage values are stored as percentage points (25 means 25%). The agreement explorer indexes include customer + valid-to, material + unit + valid-to, and valid-to. Customer rep, material line/sheen and agreement unit are indexed for the planned filter paths.

PostgreSQL enforces append-only audit history with a database trigger that rejects UPDATE and DELETE. The M1 SQLite schema tests exercise table creation and constraints; they do not simulate PostgreSQL trigger semantics.

### Configure a local PostgreSQL database

Create a database named `priceiq`, then set the connection string:

PowerShell:
```powershell
$env:DATABASE_URL = "postgresql+psycopg://priceiq:YOUR_PASSWORD@localhost:5432/priceiq"
```

macOS/Linux:
```bash
export DATABASE_URL="postgresql+psycopg://priceiq:YOUR_PASSWORD@localhost:5432/priceiq"
```

Install dependencies and apply the initial migration:

```bash
pip install -r requirements.txt
alembic upgrade head
```

For Streamlit Community Cloud, add the connection under app Secrets:

```toml
[database]
url = "postgresql+psycopg://priceiq:YOUR_PASSWORD@YOUR_HOST:5432/priceiq"
```

The committed `.streamlit/secrets.toml.example` is a template only. Never commit real credentials.

### Generate synthetic demo data

```bash
python -m pricing_workbench.seed --agreements 1000 --seed 33
```

The seed creates demo reps, customers, materials, agreements, secondary discounts and holds. Every seeded source row is marked `data_origin='synthetic'`. It also inserts the agreed default guardrail settings. The seed refuses to run when agreements already exist; use a fresh demo database rather than mixing synthetic and customer records.

### Import a normalized SAP/CSV extract

```bash
python -m pricing_workbench.import_csv path/to/agreements.csv
```

Required headers:

`customer_name,rep_name,material_code,line,sheen,size_suffix,unit,price,retail,cost,valid_from,valid_to,condition_no`

Optional headers: `expo_price,bracket_pct`.

Money values in the CSV are decimal currency amounts (for example, `12.34`), converted to integer cents on import. Imported dimension and agreement records are marked `data_origin='imported'`. This is an initial-load utility, not a live SAP connector.

### M1 validation

```bash
python -m compileall -q pricing_workbench migrations tests
pytest -q tests/test_m1_schema.py
```

GitHub Actions also runs the migration and schema tests against SQLite on pushes to the M1 branch. PostgreSQL-specific behaviour, including the immutable audit trigger, must additionally be validated against a PostgreSQL instance before production use.

### M1 boundaries

M1 creates schema, migrations, seed data and a CSV initial-load utility. It does not yet connect the existing PriceIQ pages to these tables, implement authentication/RBAC, build the guardrail engine, or introduce workflow screens. Those are later approved milestones. The existing `app.py` and its current user experience are intentionally unchanged.

## M2 — Guardrail engine

The pure engine lives in `pricing_workbench/guardrails.py`. It accepts integer-cent prices and percentage-point settings, and returns the flag bitmask, per-flag explanations, block/acknowledgement classification, and waterfall values. It has no Streamlit or database dependency, so it can be used by a server-side submit/approval service and by a UI preview. Enforcement endpoints are not wired until the workflow milestone.

Run the tests:

```bash
pytest -q tests/test_guardrails.py
pytest -q tests
```

### Flag bit definitions

| Bit | Severity | Meaning |
|---:|---|---|
| 1 | BLOCK | Winning price below margin floor |
| 2 | BLOCK | Stacked discount exceeds maximum |
| 4 | BLOCK | Net price below floor, only when bit 1 is not set |
| 8 | WARN | Proposed price above retail |
| 16 | WARN | Proposed price above bracket |
| 32 | WARN | Direct discount exceeds maximum |
| 64 | WARN | Price differs from peer median beyond allowed variance |
| 128 | WARN | 5GL/1GL ratio outside configured band |
| 256 | WARN | Unit does not match material size suffix |
| 512 | WARN | Secondary discount type is not allowed |

Blocking mask is `flags_mask & 7`. Warning acknowledgement is required when `flags_mask & ~7` is non-zero. Exact thresholds are treated as passing; flags trigger only when the value is strictly beyond the configured boundary.

### Pricing calculation conventions

- Winning price is the minimum of proposed agreement price, customer bracket price, and expo price when present.
- Multiple secondary discounts are compounded sequentially, not added. For example, 10% followed by 20% is a combined 28%.
- Stacked discount is measured from retail to net price; direct discount is measured from retail to proposed agreement price.
- Margin floor is `cost / (1 - min_margin / 100)`.
- The peer median is calculated from the peer prices supplied to the pure function; the caller is responsible for selecting live agreements for the same material and unit.
- The 5GL/1GL comparison price is supplied by the caller for the matching customer/base-material pair. Pair resolution is intentionally not guessed in this milestone because the source schema does not yet define a canonical base-material key.
- Unit suffix mapping is FIVES → 5GL, ONES → 1GL, QTS → QT. Other suffixes are not mapped by the reference rules and therefore do not trigger this flag.

### M2 scope

This milestone implements the calculation engine and automated tests for every flag and exact-boundary behaviour. It does not yet connect the engine to batch submission/approval, persist warning acknowledgements, or build the UI preview. Those are addressed in the workflow milestone after review.


## M3 — Read-only Pricing Workbench views

The existing PriceIQ navigation now includes **Pricing Workbench (M3)**. It is an additive entry point; the original PriceIQ pages, upload workflow and visual identity remain in place.

The M3 workspace contains:
- Executive overview: agreement totals, live/expired/expiring counts, active holds, submitted batches and agreement coverage by rep.
- Agreement explorer: PostgreSQL-side filters, stable ordering, 50-row pagination and current-page CSV export.
- Guardrail flags: applies the M2 pure engine to a bounded analytical sample (first 5,000 agreements by ID), with severity filtering and CSV export.
- Opportunity finder: ranks agreement prices below the same material/unit peer median. It does not estimate revenue upside because quantities are not present in the M1 schema.
- Price waterfall: shows retail, bracket, optional expo cap, agreement/winning price, net after secondary discounts, cost and margin for a selected agreement.

### Configure and run M3

1. Configure PostgreSQL using `DATABASE_URL` or Streamlit secrets `[database].url`.
2. Apply migrations: `alembic upgrade head`.
3. Seed synthetic demo data on an empty database: `python -m pricing_workbench.seed --agreements 1000 --seed 33`, or load a normalized CSV using the M1 import utility.
4. Start the existing app: `streamlit run app.py`.
5. Select **Pricing Workbench (M3)** from the sidebar.

### M3 data and calculation boundaries

- The explorer performs filtering, counting, ordering and pagination in PostgreSQL. It materializes only the selected 50-row page.
- Guardrail and opportunity views currently evaluate a bounded 5,000-agreement sample, not the entire database. Full-scale analytical execution and optimized peer lookup remain future work.
- Peer comparison is based on agreement prices grouped by material and unit in that sample. It is descriptive and does not normalize for volume, geography, contract terms or currency.
- The 5GL/1GL pair check is not inferred in this view because a canonical base-material mapping is not present in the schema.
- Opportunity ranking is based on price gap only. Revenue upside is intentionally omitted without transaction quantity data.
- The waterfall is illustrative from the maintained master and agreement fields, not invoice-level realized economics.
- These M3 views are read-only. Holds management, settings changes, batch creation, approvals, audit actions and SAP posting are not enabled here.
