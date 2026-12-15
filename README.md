# CyberGuard

Website and e-mail security monitoring for small and medium-sized businesses, built for
Azerbaijan first (English and Azerbaijani) and ready for other markets.

A business owner adds their domain, confirms they are authorized to assess it, and gets a 0–100
score with every issue explained in plain language: what was found, why it matters, and the exact
fix. Verified domains can be re-assessed on a schedule, with e-mail alerts when something important
changes, history charts, comparisons and PDF reports in both languages.

* **Website**: HTTPS availability, HTTP→HTTPS redirect, HSTS, Content-Security-Policy,
  X-Content-Type-Options, clickjacking protection, Referrer-Policy, Permissions-Policy, cookie flags,
  permissive CORS, software version disclosure, mixed content, `security.txt`; on verified domains,
  exposed `.git` and `.env`.
* **TLS / certificate** (SSLyze): validity, trust chain, hostname match, expiry, issuer, key
  strength, signature algorithm, SSL 2/3 and TLS 1.0/1.1 support, TLS 1.2/1.3 support, weak cipher
  suites, OCSP stapling.
* **E-mail**: SPF (syntax, `all` qualifier, DNS lookup limit), DMARC (presence, policy, enforcement,
  reporting), DKIM (common selectors plus customer-supplied ones; *not finding a selector is never
  reported as DKIM missing*), MTA-STS, TLS-RPT, MX, a clear spoofing verdict.
* **DNS**: resolution, IPv6, name server redundancy, CAA, DNSSEC; on verified domains, zone-transfer exposure.
* **Score**: `score = max(0, 100 − Σ deductions)`, Critical 30 · High 15 · Medium 7 · Low 3 ·
  Informational 0, grades A–F. Every deduction is listed on the results page and in the PDF.
  See [docs/SCORING.md](docs/SCORING.md). A score never claims a site is secure.

Everything shown comes from real checks. There are no sample results, and integrations that are
not configured (SMTP, card payments) say so in the UI instead of pretending to work.

## Contents

| | |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design, folder structure, tenancy, scanning model |
| [docs/SECURITY.md](docs/SECURITY.md) | Authorization to scan, SSRF guard, auth, rate limits, secrets, audit log |
| [docs/SCORING.md](docs/SCORING.md) | Scoring rules and every possible finding with its severity |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Production deployment, Supabase setup, backups, scaling |
| [.env.example](.env.example) | Every environment variable, documented |

## Stack

| Layer | Technology |
|---|---|
| Web app | Next.js 16 (App Router) · TypeScript · Tailwind CSS 4 · shadcn/ui (Radix) · Recharts · SWR |
| Auth | Supabase Auth (e-mail + password, confirmation, password reset) |
| API | Python 3.13 · FastAPI · SQLAlchemy 2 · Alembic · Pydantic |
| Database | PostgreSQL (16+) |
| Jobs | Celery worker + beat on Redis |
| Scanning | dnspython · SSLyze · httpx with a custom egress guard |
| Reports | ReportLab (DejaVu fonts for Azerbaijani characters) |

## Folder structure

```
cyberguard/
├── backend/                FastAPI API, Celery worker, scanner, scoring, PDF, migrations, tests
│   ├── app/{api,core,db,models,schemas,scanner,scoring,i18n,reports,services,worker}
│   ├── alembic/            database schema migrations (0001 creates every table and seeds plans)
│   ├── scripts/manage.py   make-admin, scan, test-email, enqueue-due
│   └── tests/              pytest suite (runs on PostgreSQL)
├── frontend/               Next.js app
│   └── src/{app,components,lib}
├── deploy/Caddyfile        HTTPS reverse proxy
├── docs/                   architecture, security, scoring, deployment
├── docker-compose.yml      db, redis, migrate, api, worker, beat, web, caddy (tls profile)
├── render.yaml             Render Blueprint: API, worker, PostgreSQL, Redis
├── netlify.toml            Netlify build for the web app
└── .github/workflows/ci.yml
```

## Pages

Landing (with a free e-mail spoofing check) · Register · Sign in · Forgot / reset password ·
Overview dashboard · Domains · Domain detail (verification, monitoring, DKIM selectors, history) ·
Assessment results · Finding detail · Monitoring · Reports (PDF in EN/AZ, Pro comparisons) ·
Plan and billing · Settings · Support · Administration (analytics, customers, upgrade requests,
support tickets, plans and pricing, audit log, e-mail log).

## Plans

| | Free | Business | Pro |
|---|---|---|---|
| Domains | 1 | 5 | 20 |
| Manual assessments / month | 10 | 150 | 600 |
| Scheduled monitoring | – | daily or weekly | down to every 6 hours |
| E-mail alerts | – | ✓ | ✓ |
| PDF reports | basic | detailed + previous-vs-current | detailed + previous-vs-current |
| Compare any two assessments | – | – | ✓ |
| History | 30 days | 1 year | 2 years |
| Priority support | – | – | ✓ |

All values, prices and the currency are stored in the database and editable in the admin
dashboard. Billing goes through a provider interface; the bundled provider is invoice / bank
transfer approved by an admin, and Stripe or a local gateway can be added without touching the
rest of the app (see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#6-plans--billing)).

## Run locally

Requirements: Python 3.13, Node 22, PostgreSQL 16+, Redis 7, a Supabase project (or the
[Supabase CLI](https://supabase.com/docs/guides/local-development) local stack).

### 1. Database and Redis

```bash
createdb cyberguard        # or: docker compose up -d db redis
```

### 2. Backend

```bash
cd backend
python3.13 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
cp ../.env.example .env
```

In `backend/.env` set at least:

```
ENVIRONMENT=development
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/cyberguard
REDIS_URL=redis://localhost:6379/0
SCAN_DISPATCH=inline            # scans run inside the API process; use "celery" to test the worker
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_JWT_SECRET=            # only for legacy HS256 projects (or the Supabase CLI stack)
FRONTEND_URL=http://localhost:3000
CORS_ORIGINS=http://localhost:3000
ADMIN_EMAILS=you@example.com
```

```bash
alembic upgrade head
uvicorn app.main:app --reload --port 8000
# optional, with SCAN_DISPATCH=celery:
celery -A app.worker.celery_app:celery_app worker --loglevel=INFO
celery -A app.worker.celery_app:celery_app beat --loglevel=INFO
```

API docs: http://localhost:8000/api/docs (development only).

### 3. Frontend

```bash
cd frontend
npm ci
cp .env.example .env.local      # fill in NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY
npm run dev
```

Open http://localhost:3000. In Supabase, add `http://localhost:3000/auth/callback**` to the
redirect URLs.

### Run everything with Docker

```bash
cp .env.example .env            # set ENVIRONMENT=development and http://localhost URLs for a local trial
docker compose up -d --build    # web on http://localhost:3000, API on http://localhost:8000
```

## Tests

```bash
# backend: needs PostgreSQL; the suite recreates the schema in TEST_DATABASE_URL
createdb cyberguard_test
cd backend && TEST_DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/cyberguard_test pytest
ruff check app tests

# frontend
cd frontend && npm run typecheck && npm run lint && npm test && npm run build
```

The backend suite (165 tests) covers the SSRF guard (private, metadata and embedded addresses,
DNS rebinding, redirects, ports, body caps), SPF/DMARC/DKIM/MTA-STS parsing, header and TLS
analysis with simulated server responses, scoring, both languages, PDF generation, tenant isolation,
plan limits, scan quotas and refunds, monitoring scheduler and alerts, billing approval,
admin access, rate limits, sign-up races and production configuration checks. Scanner tests
never contact real third-party hosts. CI runs both suites and builds both Docker images.

## Deploy

Two supported setups, both described in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md):

* **Netlify + Render** (managed): web app on Netlify (`netlify.toml`), API, worker, PostgreSQL and
  Redis on Render (`render.yaml` Blueprint). See section 10.
* **One server with Docker**: point a DNS record at a server, fill `.env`, run
  `docker compose --profile tls up -d --build`. Caddy obtains the HTTPS certificate.

## Operations

```bash
docker compose exec api python -m scripts.manage make-admin you@example.az
docker compose exec api python -m scripts.manage test-email you@example.az
docker compose exec api python -m scripts.manage scan your-own-domain.az          # baseline checks, printed to the terminal
```

## Known limitations

* Card payments are not integrated: the bundled billing provider is invoice / bank transfer with
  admin approval. The provider interface is ready for Stripe or a local gateway.
* Without SMTP settings no e-mail is sent; alerts are still recorded in the app and the e-mail
  log marks them as not sent.
* The interface text is English; findings, PDF reports and e-mails are available in English and
  Azerbaijani (chosen per user in Settings).
* The scanner sees what the public internet sees. It does not test application logic,
  authenticated areas, internal networks or third-party services the site relies on.
