# PriceIQ — Pricing Workbench

PriceIQ is a Streamlit pricing workbench for the Dunn-Edwards District 33 demo. It includes agreement analytics, a five-step price-change workflow, guardrail review, manager approvals, a simulated SAP posting adapter, hold management, settings, and an audit trail.

The interface uses the supplied Dunn-Edwards logo, a black/orange/white palette drawn from the brand mark and live site, warm neutral work surfaces, and a Montserrat-led sans-serif UI. Montserrat is a web font with local system fallbacks.

## Run locally

Use Python 3.11, then run these commands from the project directory:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
streamlit run app.py
```

On macOS or Linux, activate the environment with `source .venv/bin/activate` instead. The bundled Parquet file is ready to use. To reconvert the original parallel-array JSON when it is available, run:

```text
python data/convert_data.py <path-to-data.json>
```

## Verify the project

```text
python -m compileall -q app.py core data tests views
python -m unittest discover -s tests -v
```

The test suite covers the guardrail engine, analytics transforms, state and permissions, workflow review, approvals, and simulated postings. GitHub Actions runs compilation and the unit suite on pushes and pull requests.

## Demo roles and data

Use **Signed in as** in the sidebar to switch between Sales Admin and Pricing Manager. This selector is for demonstrating role-dependent controls; it is not user authentication. Pricing Manager actions include changing guardrail settings, releasing holds, resetting demo state, deciding on batches, and posting approved batches.

Agreement IDs, prices, and validity dates come from the bundled District 33 snapshot. Retail, bracket, cost, Expo, and secondary discount fields are illustrative synthetic values. Account and sales-rep names are masked. The **Data & assumptions** page describes the demo boundaries in the app.

The SAP adapter is a local simulation. Posting creates new condition records in app state and applies them to the analysis views. It makes no network request to SAP and does not change the bundled Parquet file.

## State persistence

Local runs mirror state to `data/state.db`; that file is ignored by Git. Streamlit Community Cloud does not guarantee persistence of files written to its local filesystem. A restart or redeploy can remove holds, settings, workflow drafts, approvals, simulated SAP posts, and audit history saved there.

Before restarting or redeploying a Cloud app, download **Export state** from the sidebar. After it comes back up, use **Import state** to restore the JSON backup. Keep backups somewhere outside the app. **Reset demo** clears demo settings, holds, batches, and simulated posts for Pricing Manager role while retaining the audit record of the reset.

## Deploy to Streamlit Community Cloud

1. Push this project directory to a GitHub repository. Keep `app.py`, `requirements.txt`, `.streamlit/config.toml`, `core/`, `views/`, and `data/` together.
2. In Streamlit Community Cloud, create an app and choose the repository and branch.
3. Set the entrypoint file to `app.py` when this directory is the repository root. If it is nested in another repository, use `priceiq/app.py` (or the actual folder name).
4. In Advanced settings, choose Python 3.11 to match local development.
5. Deploy, open the app, and verify the overview, workflow, approvals, and state export/import controls.
6. Export state before any planned restart or redeploy; Cloud local files are temporary.

Streamlit’s deployment guide covers repository, branch, and entrypoint selection, and its dependency guide recommends a `requirements.txt` beside the app entrypoint. Community Cloud does not guarantee persistence for local files: [deployment guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy), [dependency guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies), [data connection persistence note](https://docs.streamlit.io/develop/concepts/connections/connecting-to-data).

## Project layout

```text
app.py
assets/
  DE_logo.webp
core/
  analytics.py     # shared analysis transforms
  data.py          # bundled data loading and cache
  engine.py        # pure guardrail calculations
  sap.py           # adapter contract and mock SAP posting
  state.py         # session state, SQLite, holds, audit, backup
  workflow.py      # price-change and review rules
data/
  agreements.parquet
  convert_data.py
  demo_seeds.json
  seed_synthetic.py
tests/
views/
  about.py
  admin.py
  analysis.py
  approvals.py
  state_tools.py
  workflow.py
.github/workflows/ci.yml
```

## Existing repository files

The original repository's data/customer_agreements.csv, assessment workbook, and anomaly engine are retained on this feature branch. This workbench app reads the bundled data/agreements.parquet dataset instead.
