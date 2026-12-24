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

Choose **Explore demo café** on the sign-in page to open the seeded workspace.
The sample account is shared, so use a separate workspace for any real café.

### Working on the UI locally

Start Docker Desktop, then run these commands from the repository root.

```bash
docker compose up --build -d api worker
cd apps/web
npm ci
npm run dev
```

Open [the sign-in screen](http://localhost:3000/login). Use the same hostname for
the API and frontend so browser session cookies work. To test a production build,
stop the development server and run `npm run build` in `apps/web`.

The weekly overview compares the latest seven dates with the previous seven.
Channel and menu figures use up to 30 days. Contribution covers only items
with recorded costs. The operating estimate requires all channels, complete
current-period sales coverage by cost, monthly fixed expenses and no linked
café refunds in the period. A missing estimate is shown as a dash.

When reviewing the UI, try switching the trend between sales and orders, opening
the weekly action plan, filtering the menu by channel and previewing the sample
workbook in Uploads. Previewing a file does not commit it.

## Pilot Kit (`pilot-kit/`)
- `pilot-kit/kompally_cafe_pilot_workbook.xlsx` — 5-sheet owner workbook (`Setup`, `Daily`, `Sales`, `Costs`, `Adjustments`) with data validation dropdowns and the worked `Bill 0042` receipt example.
- `pilot-kit/sample_kompally_56d.xlsx` — 56-day realistic Kompally demo dataset used to seed the demo workspace.
- `pilot-kit/pilot_agreement.md` — 1-page written Confidentiality & Data Use Agreement.

## Running Automated Tests (Accounting + PostgreSQL RLS Isolation)

```bash
docker compose exec api pytest -v
```
