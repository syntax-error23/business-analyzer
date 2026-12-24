# Café Growth Analyser

A profit-first weekly business intelligence and decision platform for independent cafés (initially targeting growth-stage cafés in Kompally, Hyderabad).

## Key Design Principles
- **One primary decision per week:** Opens on a 60-second mobile reading surface (`This week`) with previous test follow-up on top, one reversible experiment, up to two supporting observations, and on-demand evidence.
- **Exact integer-paise financial math:** All amounts use integer paise / `Decimal` with deterministic largest-remainder allocation for bill-level discounts and order commissions, exact Volume vs. AOV decomposition, and business-day cutoff support (`Asia/Kolkata`).
- **5-level financial waterfall & aggregator economics:** Strictly distinguishes Gross Revenue, Net Sales (ex-GST), Realised Revenue (post Swiggy/Zomato commissions), Covered Direct Contribution, and Estimated Operating Profit (Tier 4b only, never extrapolated).
- **Same-basis reconciliation:** Keeps `daily_control_totals` strictly separate from transaction lines to verify uploaded orders against POS daily close totals.
- **Strict multi-tenant PostgreSQL RLS:** Enforces default-deny `FORCE ROW LEVEL SECURITY` on every business table via a dedicated `NOBYPASSRLS` runtime role (`cafe_app`) and transaction-local `set_config('app.current_tenant_id', ..., true)`.
- **Deterministic first, optional Gemini phrasing:** Runs 100% deterministically without an API key; external Gemini phrasing is OFF by default per café consent and guarded by a strict numeric post-validator rejecting ungrounded ₹ or `%` figures.

## Quick Start (Docker Compose)

```bash
cp .env.example .env
docker compose up --build -d
```

- **Web App (3-destination mobile-first UI):** http://localhost:3000
- **API & OpenAPI Docs:** http://localhost:8000/docs
- **Pre-seeded Demo Kompally Café:** `owner@roastandcrumb.in` / `PilotDemo123!`

## Pilot Kit (`pilot-kit/`)
- `pilot-kit/kompally_cafe_pilot_workbook.xlsx` — 5-sheet owner workbook (`Setup`, `Daily`, `Sales`, `Costs`, `Adjustments`) with data validation dropdowns and the worked `Bill 0042` receipt example.
- `pilot-kit/sample_kompally_56d.xlsx` — 56-day realistic Kompally demo dataset used to seed the demo workspace.
- `pilot-kit/pilot_agreement.md` — 1-page written Confidentiality & Data Use Agreement.

## Running Automated Tests (Accounting + PostgreSQL RLS Isolation)

```bash
docker compose exec api pytest -v
```
