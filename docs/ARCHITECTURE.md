# CyberGuard — Architecture

## 1. System overview

```
                ┌──────────────────────────┐
  Browser ─────▶│  Next.js 16 (frontend)   │── Supabase Auth (email/password, sessions)
                │  App Router, Tailwind,   │
                │  shadcn/ui, Recharts     │
                └────────────┬─────────────┘
                             │  HTTPS  Authorization: Bearer <Supabase JWT>
                ┌────────────▼─────────────┐
                │  FastAPI (backend API)   │── verifies Supabase JWT (HS256 secret or JWKS)
                │  /api/v1/*               │── tenant-scoped queries, plan limits, audit log
                └───┬──────────────┬───────┘
                    │ SQLAlchemy   │ Celery tasks
            ┌───────▼──────┐  ┌────▼──────────────┐      ┌────────────────────────┐
            │ PostgreSQL   │  │ Redis (broker,    │◀────▶│ Celery worker + beat   │
            │ (all data)   │  │ rate limits)      │      │ scans, monitoring,     │
            └──────────────┘  └───────────────────┘      │ notifications, cleanup │
                                                         └───────────┬────────────┘
                                                                     │ SSRF-guarded egress only
                                                       public DNS · public HTTP(S) · public TLS
```

* **Frontend** never talks to the database. It authenticates with Supabase and sends the
  Supabase access token to the API.
* **API** owns all business logic: tenancy, authorization, plan limits, usage tracking,
  scan dispatch, reports, billing requests, admin.
* **Worker** executes scans (DNS, e-mail, HTTP headers, SSLyze TLS), computes the score,
  diffs against the previous scan, sends notifications. **Beat** enqueues due monitoring
  scans every minute and runs daily retention cleanup.

## 2. Folder structure

```
cyberguard/
├── README.md                     Overview, quick start
├── .env.example                  All environment variables (backend + frontend)
├── docker-compose.yml            postgres, redis, api, worker, beat, frontend
├── deploy/Caddyfile              TLS reverse proxy for production
├── .github/workflows/ci.yml      Backend tests on Postgres + frontend typecheck/test/build
├── docs/
│   ├── ARCHITECTURE.md           (this file)
│   ├── SCORING.md                Scoring model, severities, weights
│   ├── SECURITY.md               Threat model and controls (SSRF, authz, rate limits…)
│   └── DEPLOYMENT.md             Production deployment guide
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt / requirements-dev.txt / pyproject.toml
│   ├── alembic.ini, alembic/     Migrations (0001 schema + plan seed)
│   ├── scripts/manage.py         CLI: create admin, run scan, send test e-mail
│   ├── app/
│   │   ├── main.py               App factory, middleware, error handling
│   │   ├── core/                 config, logging, auth (JWT), rate limiting, client IP
│   │   ├── db/                   engine/session, declarative base
│   │   ├── models/               ORM models (tenancy, domains, scans, billing, audit…)
│   │   ├── schemas/              Pydantic request/response models
│   │   ├── api/                  deps (auth context, admin guard) + route modules
│   │   ├── scanner/              netguard (SSRF), DNS, HTTP client, web/TLS/DNS/e-mail checks,
│   │   │                         orchestrator
│   │   ├── scoring/              Finding registry (severity per outcome) + scoring engine
│   │   ├── i18n/                 English + Azerbaijani texts for every finding and e-mails
│   │   ├── reports/              ReportLab PDF generator (+ bundled DejaVu fonts for AZ glyphs)
│   │   ├── services/             plans/limits, usage, audit, verification, comparison,
│   │   │                         notifications, mailer, billing providers
│   │   └── worker/               Celery app, tasks, beat schedule
│   └── tests/                    pytest suite (SSRF guard, parsers, scoring, API, PDF…)
└── frontend/
    ├── Dockerfile, next.config.ts (security headers + CSP)
    ├── src/proxy.ts              Supabase session refresh + route protection
    ├── src/app/                  Landing, auth, app pages (dashboard, domains, scans,
    │                             findings, monitoring, reports, billing, settings, admin, support)
    ├── src/components/ui/        shadcn/ui components
    ├── src/components/           App shell, charts, score gauge, severity badges…
    └── src/lib/                  API client, Supabase clients, formatting helpers
```

## 3. Multi-tenancy & authorization

* `users.id` = Supabase `auth.users.id` (JWT `sub`). On first authenticated request the API
  creates the user row and a personal **organization** with an `owner` membership.
* Every tenant table carries `org_id`; every query filters by the caller's `org_id`. Objects
  of another tenant return **404** (not 403) so IDs cannot be probed.
* Platform admins (`users.is_platform_admin`) are set from `ADMIN_EMAILS` or `scripts/manage.py`.

## 4. Scanning model

| Profile    | When                          | What                                                         |
|------------|-------------------------------|--------------------------------------------------------------|
| `baseline` | any domain + ownership attestation | Public DNS, e-mail DNS (SPF/DKIM/DMARC/MTA-STS/TLS-RPT), homepage + `/.well-known/security.txt` over HTTP(S), SSLyze certificate + protocol support |
| `extended` | **verified** domains only     | baseline + exposed `/.git/HEAD` and `/.env` detection (status/signature only, bodies never stored) + DNS zone-transfer (AXFR) test |
| monitoring | **verified** domains, paid plans | scheduled `extended` scans + change detection + e-mail alerts |

Ownership verification: DNS TXT `cyberguard-verification=<token>` on the domain or
`_cyberguard.<domain>`, or HTTP file `/.well-known/cyberguard-verification.txt`.

All egress goes through `scanner/netguard.py`: hostname validation, public-resolver DNS,
rejection of any non-public address (private, loopback, link-local/metadata, CGNAT,
multicast, reserved, NAT64/6to4/Teredo-embedded private), IP pinning (no DNS rebinding),
default ports only, redirect re-validation on every hop, timeouts and response size caps.

## 5. Scoring

`score = max(0, 100 − Σ deductions)` with Critical −30, High −15, Medium −7, Low −3,
Informational 0. Every deduction is stored with the finding and shown to the user. Checks
that could not run are reported as *not assessed* and never deducted. See `SCORING.md`.

## 6. Plans & billing

Plans live in the `plans` table (seeded by migration, editable in the admin dashboard):
limits, feature flags and prices. Billing goes through a provider interface
(`services/billing/base.py`). The bundled `manual` provider creates invoice requests that an
admin approves (bank transfer — common for B2B in Azerbaijan). Stripe or a local gateway
is added by implementing the same interface; nothing is hardcoded to a provider.

## 7. Data model (main tables)

`organizations`, `users`, `memberships`, `plans`, `domains`, `scans`, `findings`,
`notifications`, `email_log`, `usage_events`, `audit_logs`, `support_tickets`,
`billing_requests`. See `backend/alembic/versions/0001_initial_schema.py`.
