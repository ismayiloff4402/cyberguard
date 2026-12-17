# Deployment

The supported production setup is one Linux server (2 vCPU, 4 GB RAM is enough for hundreds of
customers) running the bundled `docker-compose.yml` behind Caddy, plus a Supabase project for
sign-in. Everything else (PostgreSQL, Redis, API, worker, scheduler, web app) runs in containers.

```
Internet ──443──▶ Caddy ──/api/*──▶ api (FastAPI, 2 workers)
                        └──other──▶ web (Next.js)
                 worker (Celery: scans, alerts)   beat (scheduler)
                 db (PostgreSQL 17)                redis (queue, rate limits)
```

There are two supported setups:

* **One server with Docker** (sections 1–9): everything on a Linux server you rent.
* **Netlify + Render** (section 10): managed hosting, no server to look after. The web app runs
  on Netlify, the API, scan worker, PostgreSQL and Redis on Render.

## 1. Prerequisites

* A server with Docker Engine and the Compose plugin, ports 80 and 443 open.
* A DNS `A`/`AAAA` record for the app hostname (for example `app.example.az`) pointing at it.
* A Supabase project (free tier works).
* An SMTP account for alerts and transactional e-mail (any provider: Amazon SES, Mailgun,
  Postmark, Google Workspace SMTP relay, a local provider…). Optional, but without it no e-mail
  is sent and the app says so.
* Outbound access from the server to the internet on TCP 80/443 and DNS (UDP/TCP 53) to the
  resolvers in `DNS_RESOLVERS`: the scanner needs both.

## 2. Supabase

1. Create a project. Under **Authentication → Providers** keep **Email** enabled and
   **Confirm email** on.
2. **Authentication → URL Configuration**
   * Site URL: `https://app.example.az`
   * Redirect URLs: `https://app.example.az/auth/callback**`
   (sign-up confirmation and password reset both return through `/auth/callback`).
3. **Authentication → SMTP Settings**: set your SMTP account, so confirmation and reset e-mails
   are not limited by Supabase's built-in sender.
4. **Project Settings → API**: copy the Project URL (`SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_URL`)
   and the anon / publishable key (`NEXT_PUBLIC_SUPABASE_ANON_KEY`).
5. **Project Settings → JWT Keys**: projects that use asymmetric signing keys need nothing more:
   the API fetches the public keys from `<SUPABASE_URL>/auth/v1/.well-known/jwks.json`. Projects
   still on the legacy shared secret must also set `SUPABASE_JWT_SECRET`.
6. Optional: the service-role key (`SUPABASE_SERVICE_ROLE_KEY`) lets "Delete my account" also
   delete the Supabase sign-in. Keep it on the server only.

CyberGuard stores its own data in its own PostgreSQL database; Supabase is used for
authentication only.

## 3. Configure

```bash
git clone <your repository> cyberguard && cd cyberguard
cp .env.example .env
```

Edit `.env`. At minimum:

| Variable | Value |
|---|---|
| `ENVIRONMENT` | `production` |
| `APP_DOMAIN` | `app.example.az` |
| `POSTGRES_PASSWORD` | output of `openssl rand -hex 24` |
| `SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_URL` | the project URL |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | the anon key |
| `SUPABASE_JWT_SECRET` | only for legacy HS256 projects |
| `FRONTEND_URL`, `CORS_ORIGINS`, `NEXT_PUBLIC_SITE_URL`, `NEXT_PUBLIC_API_URL` | `https://app.example.az` |
| `TRUSTED_PROXY_COUNT` | `1` (Caddy) |
| `ADMIN_EMAILS` | your e-mail, to get the admin dashboard |
| `SMTP_*`, `SUPPORT_EMAIL` | your SMTP account and support inbox |

The API and worker refuse to start in production if a setting is unsafe (http URLs, the example
database password, inline scans, missing Supabase URL) and print which one.

## 4. Start

```bash
docker compose --profile tls up -d --build
docker compose ps
docker compose logs -f api worker
```

Order: `db` and `redis` become healthy → `migrate` runs `alembic upgrade head` and exits →
`api`, `worker`, `beat` start → `web` → `caddy` obtains the certificate.

Check:

```bash
curl -s https://app.example.az/api/v1/health/ready      # {"status":"ready"}
```

Then open `https://app.example.az`, register with an address listed in `ADMIN_EMAILS`, confirm
the e-mail, and open **Administration**.

Send a test e-mail:

```bash
docker compose exec api python -m scripts.manage test-email you@example.az
```

Make an existing user an admin later:

```bash
docker compose exec api python -m scripts.manage make-admin someone@example.az
```

## 5. Plans and prices

The migration seeds Free, Business (29 AZN / month) and Pro (79 AZN / month). Change limits,
features, prices, currency and yearly discounts in **Administration → Plans and pricing**; changes
apply immediately and are audited.

Payment is by invoice / bank transfer: a customer requests an upgrade, you invoice them, and when
the money arrives you approve the request in **Administration → Upgrade requests** with the invoice
number. The plan activates for the paid period, and the customer gets an e-mail. To add card
payments, implement `backend/app/services/billing/base.py` (for example a Stripe provider using
Checkout and the `/api/v1/billing/webhooks/{provider}` endpoint) and set `BILLING_PROVIDER`.

## 6. Updating

```bash
git pull
docker compose --profile tls up -d --build
```

`migrate` runs again automatically before the API starts.

## 7. Backups

```bash
docker compose exec -T db pg_dump -U cyberguard -Fc cyberguard > backup-$(date +%F).dump
# restore
docker compose exec -T db pg_restore -U cyberguard -d cyberguard --clean < backup-YYYY-MM-DD.dump
```

Schedule the dump daily (cron) and copy it off the server. Redis holds no durable data.

## 8. Scaling and hardening

* More scanning capacity: raise `WORKER_CONCURRENCY` or run more `worker` replicas
  (`docker compose up -d --scale worker=3`). Keep exactly one `beat`.
* Managed services: point `DATABASE_URL` at a managed PostgreSQL (and remove `db`) and
  `REDIS_URL` at a managed Redis. Run `alembic upgrade head` once per release.
* Network isolation for the scanner: run `worker` on a host or network with no route to private
  services, or set `SCANNER_HTTP_PROXY` to an egress proxy (for example Smokescreen) that only
  allows public destinations. The application-level guard is always on regardless.
* Firewall: only 80/443 need to be reachable. The compose file binds the web and API ports to
  `127.0.0.1`.
* Logs are JSON on stdout; ship them with your Docker logging driver.

## 9. Without Docker

* Backend (Python 3.13): `pip install -r requirements.txt`, `alembic upgrade head`, then
  `uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 2 --no-server-header`,
  `celery -A app.worker.celery_app:celery_app worker` and
  `celery -A app.worker.celery_app:celery_app beat` under systemd.
* Frontend (Node 22): `npm ci && NEXT_STANDALONE=1 npm run build`, copy `public/` and
  `.next/static/` into `.next/standalone/`, run `node .next/standalone/server.js`.
* Put any TLS reverse proxy in front (see `deploy/Caddyfile` for the routes).

The frontend can also be deployed to Vercel or Netlify (set the `NEXT_PUBLIC_*` variables) with
the backend on a server; then set `NEXT_PUBLIC_API_URL` to the API's public URL and add the
frontend origin to `CORS_ORIGINS`.

## 10. Netlify + Render (managed hosting)

```
Browser ──▶ Netlify (Next.js web app)  https://cyberguard-az.netlify.app
   └──────▶ Render  cyberguard-az-api     (FastAPI)  https://cyberguard-az-api.onrender.com
            Render  cyberguard-az-worker  (Celery worker + scheduler)
            Render  cyberguard-db         (PostgreSQL 17)   cyberguard-redis (Key Value)
```

The repository holds both configurations: `netlify.toml` (web app) and `render.yaml` (Render
Blueprint for everything else). Both rebuild automatically on every push to `main`.

**Cost.** Netlify's free plan covers the web app at low traffic. On Render the Blueprint uses
two Starter services, a Basic-256mb database and a free Key Value instance: about 20 USD a month
at Render's list prices (check render.com/pricing). Render's free web plan sleeps and its free
database expires, so they are not used.

### 10.1 Supabase

As in section 2, with the Netlify address:

* Site URL: `https://cyberguard-az.netlify.app`
* Redirect URLs: `https://cyberguard-az.netlify.app/auth/callback**`

### 10.2 Render (API, worker, database, Redis)

1. Open https://dashboard.render.com/blueprint/new?repo=https://github.com/ismayiloff4402/cyberguard
   and sign in with GitHub. Give Render access to the repository if asked.
2. Fill in the two values Render asks for:
   * `SUPABASE_URL`: the Supabase Project URL.
   * `ADMIN_EMAILS`: the e-mail you will register with (comma-separated for several admins).
3. Click **Deploy Blueprint**. The first build takes about 10 minutes. Database migrations run
   automatically before each API release.
4. Check the API address on the `cyberguard-az-api` service page. If it is not
   `https://cyberguard-az-api.onrender.com`, use the real one for `NEXT_PUBLIC_API_URL` below.
5. Legacy Supabase projects only (shared JWT secret instead of signing keys): add
   `SUPABASE_JWT_SECRET` to the `cyberguard-az-api` service's environment.
6. Optional: add `SUPABASE_SERVICE_ROLE_KEY` to `cyberguard-az-api` (account deletion also
   removes the Supabase sign-in).
7. E-mail: add `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` and
   `SUPPORT_EMAIL` to the **cyberguard-settings** environment group. Both services read it.
   Without SMTP the app works and says that e-mail is not configured.

The API refuses to start with unsafe production settings and names the setting in its log.
`CLIENT_IP_HEADER=CF-Connecting-IP` makes rate limits use the visitor's IP as set by Render's
edge; do not copy it to setups where clients can reach the API directly.

Run only **one** worker instance: it also runs the scheduler.

### 10.3 Netlify (web app)

1. In the `cyberguard-az` project: **Project configuration → Build & deploy → Continuous
   deployment → Link repository**, choose GitHub and `ismayiloff4402/cyberguard`, branch `main`.
   Build settings come from `netlify.toml`; Netlify adds its Next.js runtime automatically.
2. **Project configuration → Environment variables**:

   | Variable | Value |
   | --- | --- |
   | `NEXT_PUBLIC_SITE_URL` | `https://cyberguard-az.netlify.app` |
   | `NEXT_PUBLIC_API_URL` | the Render API address from 10.2 |
   | `NEXT_PUBLIC_SUPABASE_URL` | the Supabase Project URL |
   | `NEXT_PUBLIC_SUPABASE_ANON_KEY` | the Supabase anon / publishable key |

   These are built into the pages, so **redeploy** after changing them (Deploys → Trigger
   deploy).
3. Open `https://cyberguard-az.netlify.app`, register with the e-mail from `ADMIN_EMAILS` and
   confirm it.

### 10.4 Your own domain

Add the domain in Netlify (**Domain management**), then change `FRONTEND_URL` and
`CORS_ORIGINS` in the Render **cyberguard-settings** group, `NEXT_PUBLIC_SITE_URL` in Netlify,
and the Site URL and Redirect URL in Supabase to the new address. For the API on your own
domain (for example `api.example.az`), add it under the API service's **Custom Domains** in
Render and update `NEXT_PUBLIC_API_URL`.

## 11. Cloudflare Workers + Render (replaces Netlify)

The web app is built with [vinext](https://github.com/cloudflare/vinext) (Next.js API on Vite) and
runs on Cloudflare Workers at `https://cyberguard.cyberguard-az.workers.dev`. The API stays on Render.

* Config: `frontend/vite.config.ts` and `frontend/cloudflare.config.ts` (Worker `cyberguard`).
* Deploys: `.github/workflows/deploy-cloudflare.yml`, on every push to `main` that touches `frontend/`.
  It needs the repository secret `CLOUDFLARE_API_TOKEN` (Cloudflare dashboard, **My Profile > API Tokens >
  Create Token > Edit Cloudflare Workers**). The `NEXT_PUBLIC_*` values are set in the workflow and can be
  overridden with repository variables of the same name.
* Local: `npm run dev:vinext`, `npm run build:vinext`, `npm run start:vinext`. `next dev`/`next build` still work.
* Headers: `next.config.ts` and `src/proxy.ts` (CSP nonce) run unchanged on Workers; no `_headers` file needed.
* Supabase: add `https://cyberguard.cyberguard-az.workers.dev/**` to **Authentication > URL Configuration >
  Redirect URLs**, and set it as the Site URL.
* Render: `FRONTEND_URL` and `CORS_ORIGINS` in `render.yaml` point at the Workers address.
* Own domain: add it to the Cloudflare account as a zone, then attach it to the Worker under
  **Workers & Pages > cyberguard > Settings > Domains & Routes**, and update the URLs above.
