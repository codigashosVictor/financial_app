# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Private personal-finance web app (Mexican user, MXN, Spanish UI/comments/commit messages): credit cards and billing cycles, expenses (card, OCR receipts, cash), income, budgets, subscriptions, MSI installment plans, card payments, net worth, cash-flow projection, push alerts, and a Gemini-based AI assistant. Server-rendered FastAPI + Jinja; Supabase is the database and auth provider. Deployed on Railway.

## Commands

```bash
source venv/bin/activate                 # venv lives in ./venv (Python version in .python-version)
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000   # dev server
python3 -m compileall app                # cheap syntax check over everything (routers have no tests)
pytest                                   # all tests
pytest tests/test_billing_cycle.py       # one file
pytest tests/test_alerts.py::test_payment_alert_fires_when_due_today   # one test
```

There is no linter, formatter, or frontend build step. Running the app requires a populated `.env` (see `.env.example`); `app/config.py` instantiates `Settings()` at import time and fails without the required Supabase/Gemini/SECRET_KEY vars. Tests only import `app.core.*` pure functions, so they run without `.env` or network.

## Architecture

**Request flow.** `app/main.py` wires middleware and mounts one router per feature under `app/api/` with a URL prefix (e.g. `/expenses`, `/card-payments`, `/net-worth`). Middleware order matters: Starlette's `SessionMiddleware` (signed cookie) must wrap the app's own `app/core/session.py` middleware, which redirects unauthenticated requests to `/login` (or returns 401 JSON for `/api` / JSON-accepting requests) and refreshes the Supabase access token 5 minutes before expiry. New public routes must be added to `PUBLIC_ROUTES` there.

**Session user.** `request.session["user"]` holds `id`, `email`, `access_token`, `refresh_token`, `expires_at`. Routers read it via a local `require_user(request)` helper and create a per-request client with `get_supabase(user["access_token"])` so Supabase RLS applies. `get_supabase_admin()` (service role, bypasses RLS) is only for cross-user jobs like `app/api/cron.py`.

**Router conventions** (follow these when adding endpoints):
- Each router builds its own `templates = configure_templates(Jinja2Templates(directory="app/templates"))` so the `csrf_token()` global is available in templates.
- Every mutating endpoint takes `_csrf: None = Depends(verify_csrf)`; forms include a hidden `csrf_token` field, JS fetches send the `X-CSRF-Token` header. CORS only allows GET/POST.
- Do not rely on RLS alone: every query filters `.eq("user_id", user["id"])`, and single-record lookups go through the `get_owned_*` helpers in `app/core/ownership.py` (404 if not owned). Add a new helper there for new owned tables.
- Supabase calls are made directly from routers with the query builder; `app/db/repositories/` exists but is not used.

**Business logic in `app/core/`.** Date/money calculations are pure functions (take data + `today`, return dicts/lists) so they can be unit-tested; routers fetch rows from Supabase and pass them in. Key concepts spread across several modules:
- `billing_cycle.py`: an expense belongs to period `YYYY-MM` of the current month if `day <= cut_day`, else next month. `expenses.billing_period` is stored at insert time from the card's `cut_day`; payment due date is derived from period + `cut_day` + `payment_due_day`. Cash expenses have `card_id = NULL` and an `account_id` (net-worth account) instead.
- `recurring.py`: subscription and MSI expenses are materialized as rows in `expenses` (`source` = `subscription` / `installment`) lazily when the subscriptions/installments pages load — there is no background job for this.
- `card_payments.py` / `card_schedule.py` / `payment_strategy.py`: pending balance per card/period and payment planning.
- `cashflow.py`, `income_projection.py`, `month_timeline.py`, `affordability.py`: "Mi mes financiero" projection and purchase simulator.
- `alerts.py` + `push_dispatch.py`: alert building and Web Push (VAPID). Triggered on app open via `POST /push/send-alerts` (once/day/user) and for all users via `POST /cron/send-alerts` (header `X-Cron-Secret`), scheduled by `.github/workflows/send-alerts-cron.yml`.
- `ocr_processor.py`: Gemini-based receipt OCR.

**Time.** Always use `app.core.clock.today()` / `now()` (America/Mexico_City), never `date.today()` — Railway runs in UTC and naive dates shift billing periods.

**Database schema.** There are no migrations tooling; `supabase/*.sql` are hand-run scripts for the Supabase SQL editor (only the newer tables/changes are captured). When adding columns or enum values (e.g. the `expenses.source` CHECK constraint), add a new SQL script there and note it must be run manually.

**Frontend.** Jinja templates in `app/templates/` extend `base.html`, which loads Tailwind (CDN with inline config), Alpine.js, and Plotly from CDNs. `static/` holds the PWA manifest, service worker (`static/js/sw.js`, handles push), and small JS helpers. Mobile-first layout with a bottom nav plus "more" menu in `base.html` — new sections need links added there.

**Components (atomic design, in progress).** Reusable Jinja macros live in `app/templates/components/{atoms,molecules}/`: atoms `button`, `input`, `select`, `textarea`, `field_label`, `panel` (section container — not named `card` because routers pass a `card` variable), `csrf_field`; molecule `category_picker`. Import them with `{% from "components/..." import ... %}` instead of copying Tailwind markup. Field atoms take `size` = md (dedicated forms) / sm (forms inside list pages) / xs (inline actions); shared field classes are in `atoms/field_styles.html`. Expense categories come from `app/core/categories.py` (`EXPENSE_CATEGORIES`, `SUBSCRIPTION_CATEGORIES`, `CATEGORY_EMOJI` registered as Jinja globals in `configure_templates`; `budgets.py` uses `CATEGORY_NAMES`/`category_emoji`) — add new categories there, not in templates. The vehicle category is "Carro" ("Transporte" was retired; `supabase/categoria_carro.sql` migrates old rows). Still hardcoded: the short OCR category subset in `ocr_processor.py` and the `scan.html` dropdown. Macro rendering is tested in `tests/test_components.py`.

## Other docs

- `docs/card-payments-spec.md` and `codex/specs/hardening-base-financiera.md` are design specs for past work (card payments, CSRF/ownership hardening); useful context for the conventions above.
