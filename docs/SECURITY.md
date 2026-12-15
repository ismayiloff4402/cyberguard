# Security model

CyberGuard makes outbound connections to hosts that customers name. That makes the scanner the
most sensitive part of the system: it must never become a tool for attacking third parties or
for reaching CyberGuard's own internal network. This document lists the controls and where they
live in the code.

## 1. Who may assess what

| Action | Requirement | Code |
|---|---|---|
| Add a domain | Signed in, within the plan's domain limit, and the user ticks "I confirm that my company owns this domain, or that I have written permission…". The attestation is stored (`authorization_attested_by/at`) and written to the audit log. | `api/routes/domains.py`, `schemas` |
| Baseline assessment | Attested domain. Reads public DNS, the public homepage over HTTP and HTTPS, `/.well-known/security.txt`, and the TLS handshake (certificate and supported protocol versions). The same requests any visitor's browser makes. | `scanner/orchestrator.py` |
| Extended assessment | Ownership **verified**. Adds `GET /.git/HEAD` and `GET /.env` (status code and a signature match only; the body is never stored) and a DNS zone-transfer (AXFR) request to the domain's own name servers. | `scanner/web_checks.py`, `scanner/dns_checks.py` |
| Scheduled monitoring | Ownership verified **and** a paid plan. | `services/plans.py`, `worker/tasks.py` |
| Free public e-mail check (landing page) | Anyone, rate limited per IP. Reads public DNS TXT records only. Nothing about the domain is stored. | `api/routes/public.py` |

Ownership verification: a DNS TXT record `cyberguard-verification=<random 128-bit token>` on the
domain or on `_cyberguard.<domain>`, or the same text at
`https://<domain>/.well-known/cyberguard-verification.txt`. Tokens are generated with `secrets`.

No check exploits anything, guesses passwords, submits forms, follows links beyond redirects
of the requested URL, or sends load. SSLyze runs only certificate retrieval and protocol / cipher
support enumeration (handshakes), never vulnerability plugins.

## 2. Egress guard (SSRF, DNS rebinding, redirects)

Every outbound connection goes through `scanner/netguard.py` and `scanner/http_client.py`:

* **Hostname validation**: lowercase IDNA, 253 characters max, at least one dot, a public suffix
  from the Public Suffix List, no IP literals, ports, user-info, paths or internal names
  (`localhost`, `.local`, `.internal`, `.lan`, `.corp`, `.home.arpa`, `cluster.local`, `.svc` …).
* **Public resolvers only**: lookups go to `DNS_RESOLVERS` (default Cloudflare, Google, Quad9),
  never the host's resolver, so split-horizon DNS cannot return internal answers.
* **Address policy**: a host is rejected if *any* of its A/AAAA addresses is non-public:
  `0.0.0.0/8, 10/8, 100.64/10 (CGNAT), 127/8, 169.254/16 (link-local and cloud metadata),
  172.16/12, 192.0.0/24, 192.0.2/24, 192.88.99/24, 192.168/16, 198.18/15, 198.51.100/24,
  203.0.113/24, 224/4, 240/4, 255.255.255.255`, IPv6 `::, ::1, ::ffff:0:0/96, 64:ff9b:1::/48,
  100::/64, 2001::/23, 2001:db8::/32, 2002::/16 (6to4), fc00::/7, fe80::/10, fec0::/10, ff00::/8`,
  plus IPv4 addresses embedded in NAT64, 6to4 and Teredo addresses, plus `SCANNER_EXTRA_BLOCKED_CIDRS`.
* **IP pinning**: the HTTP client connects to the validated IP (with SNI and `Host` set to the
  hostname). A second, different DNS answer is never used, which defeats DNS rebinding.
* **Redirects**: followed manually, at most `HTTP_MAX_REDIRECTS`; every hop is re-validated
  (scheme http/https only, default ports 80/443 only, hostname and address policy again).
* **Limits**: connect, read and total timeouts; response bodies capped at `HTTP_MAX_BODY_BYTES`
  (and 512 B / 4 KB for the extended probes); a whole assessment is capped at
  `SCAN_TOTAL_TIMEOUT_SECONDS`, and the Celery task has a hard time limit.
* **Zone transfer** is only attempted against the domain's own NS hosts (at most four, first
  address each), and only when that address passes the same public-address check.
* **Per-target cooldown**: one assessment of the same host per `SCAN_DOMAIN_COOLDOWN_SECONDS`
  across *all* customers, manual and scheduled, so the platform can never flood a site.

Tests: `tests/test_netguard.py` and `tests/test_http_client.py` cover private ranges, metadata
addresses, embedded IPv4, rebinding (pinned IP), redirect to an internal address, non-default
ports and oversized bodies.

Optional defence in depth: run the worker on a network that has no route to internal services,
or set `SCANNER_HTTP_PROXY` to an egress proxy such as Smokescreen that enforces the same policy.

## 3. Authentication and authorization

* Sign-in is handled by Supabase Auth. The API accepts only `Authorization: Bearer <access token>`
  and verifies it locally: signature (project JWKS, ES256/RS256, or the legacy HS256 secret),
  `exp`, issuer `<SUPABASE_URL>/auth/v1`, audience `authenticated`, role `authenticated`.
  Tokens with `alg: none` or an unexpected algorithm are rejected.
* No cookies are used by the API (`allow_credentials=False`), so CSRF does not apply. CORS allows
  only `CORS_ORIGINS`.
* **Multi-tenancy**: every customer table carries `org_id`; every query filters on the caller's
  organization. Another tenant's object returns 404, so IDs cannot be probed. Tests:
  `tests/test_api.py::test_tenant_isolation*`.
* **Admin**: platform admins are set from `ADMIN_EMAILS` or `scripts/manage.py make-admin`. Admin
  routes are guarded by `require_admin`; non-admins get 404 and the attempt is logged as
  `admin.access_denied`.
* Users disabled by an admin are refused on every request. Organization-level actions
  (billing, deleting the organization's data) require the owner role.

## 4. Input validation and output safety

* Pydantic schemas validate every body and query parameter (lengths, enums, hostnames, DKIM
  selectors `^[a-z0-9][a-z0-9._-]{0,62}$` without `..`, e-mail addresses). Request bodies over 64 KB are rejected.
* Validation errors return the field and message only. Unhandled errors return
  `{"detail": "An internal error occurred.", "request_id": …}`; stack traces stay in the logs.
  Scan failures shown to users use fixed, non-technical messages.
* API docs (`/api/docs`) are disabled outside development unless `EXPOSE_API_DOCS=true`, and the
  bundled Caddy configuration blocks them regardless.
* PDF reports escape all scanned values before they reach ReportLab markup.
* The web app sends a per-request nonce CSP (`script-src 'self' 'nonce-…' 'strict-dynamic'`,
  `frame-ancestors 'none'`, `connect-src` limited to the API and Supabase), `X-Frame-Options: DENY`,
  `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`, COOP, and HSTS when served
  over HTTPS. The API sends `default-src 'none'` and `no-store`.
* The post-login redirect (`?next=`) accepts same-site relative paths only.

## 5. Rate limits

Redis fixed-window limits (in-process fallback in development), configurable via environment:

| Limit | Default |
|---|---|
| API requests per user | 240 / minute |
| Assessments requested per user | 30 / hour (plus the plan's monthly allowance per organization) |
| Ownership verification attempts per user | 30 / hour |
| Public e-mail check per IP | 15 / hour |
| Contact form per IP, support messages per user | 5 / hour (plus a honeypot field on the public form) |

Client IPs are taken from `X-Forwarded-For` only for the number of proxies set in
`TRUSTED_PROXY_COUNT`, so the header cannot be spoofed to evade limits. Behind an edge that
overwrites a dedicated header on every request (Render: `CF-Connecting-IP`), `CLIENT_IP_HEADER`
names it instead; a value that is not a valid IP address is ignored.

## 6. Secrets

* Secrets are read from environment variables only (`.env` is git-ignored; `.env.example` has no
  real values). The browser receives only `NEXT_PUBLIC_*` values: the site URL, API URL,
  Supabase URL and the public anon key. The Supabase service-role key, JWT secret, SMTP password
  and database password stay on the backend.
* Production start-up is refused when settings are unsafe (`Settings.production_problems`):
  missing Supabase URL, non-HTTPS URLs or origins, a default database password, inline scans, or a
  custom scanner CA bundle. Messages name the setting, never its value.
* Logs never contain tokens, passwords or response bodies.

## 7. Audit and security logging

Structured JSON logs with a request ID on every line. The `audit_logs` table (visible to admins)
records: `user.created/updated/deleted`, `domain.added/updated/deleted`,
`domain.verification_succeeded`, `scan.requested`, `report.downloaded`, `org.updated`,
`billing.checkout_started/request_canceled`, `support.ticket_created`, and every admin action
(`admin.org_updated`, `admin.user_updated`, `admin.plan_updated`, `admin.billing_approved`,
`admin.ticket_updated`, `admin.access_denied`). HTTP 401/403/429 responses are logged as
`security.http_denied`. Every e-mail is recorded in `email_log`, including e-mails skipped because
SMTP is not configured.

## 8. Data handled

Stored per assessment: the findings (status, severity, parameters and small technical evidence
such as header values, certificate subject and expiry, DNS records). Not stored: page bodies,
`.env` or Git contents, cookie values, or anything from the free public e-mail check. Retention
follows the plan's history setting and is enforced by a scheduled cleanup task.

## 9. Reporting a vulnerability

Contact the address in `SUPPORT_EMAIL`. Please do not test against other customers' data.
