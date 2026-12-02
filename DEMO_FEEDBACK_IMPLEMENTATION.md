# PriceIQ Dec 8 Sales Admin Demo - Implementation Notes

This branch implements the requested prototype workflow. It is a demo only: approval, audit and SAP posting state are held in Streamlit session memory and are not persisted to a production database.

## Included

- Executive Overview expiry buckets include shortcuts into the Price Change Workflow.
- Region and district filters remain available in the global sidebar and on workflow screens.
- Sales representative is normalized from common source columns including PE / EmplNo / Employee No.
- Optional PE EmplNo to ZSVU lookup: place Patricia's extract at `data/rep_region_lookup.csv` with columns `employee_no,region,district`. A starter header is in `data/rep_region_lookup_template.csv`.
- Global Guardrail Settings with adjustable minimum margin, maximum retail discount, stacking discount cap, peer variance, 5GL/1GL ratio, and ZPRA/ZPRP stacking toggles.
- Demo role switch: Pricing Manager can edit settings; Sales Admin user sees read-only values.
- Session audit for guardrail setting changes.
- AI Anomaly Detection includes global guardrail flags.
- Pricing Opportunity Finder screens peer-price suggestions against global rules and excludes Block recommendations.
- Agreement Explorer displays Pass / Warning / Block, reason, and mock retail/bracket values.
- Six-step workflow: identify expiring agreements, choose Extend or Update price, bulk price increase, guardrail review, approval, and simulated SAP posting.
- Optional hold feed: place `data/demo_holds.csv` with `customer,material,hold_requested_by,hold_reason,hold_until`; otherwise a deterministic demo hold sample is shown.

## Mocked data

The current agreement extract does not include ZRPM retail, ZCPG bracket, Expo, ZPRA/ZPRP secondary discounts, product cost, or the Sales Rep / DSM hold decisions. The prototype generates clearly labelled MOCK values for these fields. Replace the templates with Patricia's region mapping and approved hold examples when supplied. Do not present mock values as SAP-sourced data.

## A933 / District 33

The workflow defaults to District 33 when that value exists in the loaded extract. It does not invent A933 condition records. Confirm the loaded source is the A933 District 33 sample before the customer walkthrough.

## Not implemented (explicitly out of scope for demo)

- Live SAP posting / standard pricing API integration.
- Production database persistence.
- Production identity and role-based authorization.
- SKU explosion to POS, which remains in the current ETL for Phase 1.
- Actual cost and profitability from SAP cost data.

## Run

```bash
pip install -r requirements.txt
streamlit run app.py
```
