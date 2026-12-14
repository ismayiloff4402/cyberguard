# Scoring model

CyberGuard's score is deliberately simple so that every customer can check the arithmetic.

```
score = max(0, 100 − sum of deductions)
```

| Severity | Points deducted per issue | Meaning |
|---|---|---|
| Critical | 30 | Directly exposes the business: no HTTPS, expired certificate, publicly readable Git repository or .env file. |
| High | 15 | Serious weakness that is commonly abused: no HTTP→HTTPS redirect, no DMARC, missing SPF, open DNS zone transfer, certificate expiring within 14 days. |
| Medium | 7 | Missing defence in depth: no HSTS, no CSP, no clickjacking protection, deprecated TLS versions. |
| Low | 3 | Hardening: version disclosure, missing Referrer-Policy, no CAA, no DNSSEC. |
| Informational | 0 | Useful context that is not a weakness by itself. |

Grades: **A** 90–100, **B** 80–89, **C** 65–79, **D** 50–64, **F** 0–49.

Rules:

* Each outcome has one fixed severity (`backend/app/scoring/registry.py`). The same configuration always gets the same score.
* A check reports at most one outcome per assessment, so an issue is never counted twice.
* **Not assessed** (the check could not run: timeout, no answer, no website) and **Informational** outcomes never lower the score. Coverage (`assessed of total checks`) is shown next to every score.
* Area scores (Website, TLS / certificate, E-mail, DNS) use the same formula restricted to that area's issues.
* The dashboard's overall score is the average of each domain's latest completed assessment.
* The score covers what can be observed from the public internet at the time of the assessment. It does **not** guarantee that a website, its software or internal systems are secure. This statement is shown on every result page, in every PDF report and on the landing page.

Where users see the calculation:

* Results page: the score ledger lists the starting score, every deduction with its severity and area, and the final score.
* Each finding page shows its effect on the score and its history across assessments.
* PDF reports contain the same ledger, plus a comparison with the previous assessment.

## DKIM

DKIM selectors are not published in DNS, so they cannot be listed. CyberGuard tries a set of common selectors plus any the customer adds on the domain page. When none is found the result is **Informational**: "No DKIM selector discovered (this does not mean DKIM is missing)". It never deducts points.

## Every outcome

Generated from the registry. "Points" is what the outcome deducts.

### Website

| Check | Outcome | Result | Severity | Points |
|---|---|---|---|---|
| HTTPS availability | Website is available over HTTPS | Pass | — | 0 |
| HTTPS availability | Website is not available over HTTPS | Issue | Critical | −30 |
| HTTPS availability | HTTPS works but browsers show a certificate warning | Informational | — | 0 |
| HTTP to HTTPS redirect | HTTP visitors are redirected to HTTPS | Pass | — | 0 |
| HTTP to HTTPS redirect | HTTP is not redirected to HTTPS | Issue | High | −15 |
| HTTP to HTTPS redirect | Port 80 (HTTP) is not served | Informational | — | 0 |
| HTTP Strict Transport Security (HSTS) | HSTS is enabled | Pass | — | 0 |
| HTTP Strict Transport Security (HSTS) | HSTS is not enabled | Issue | Medium | −7 |
| HTTP Strict Transport Security (HSTS) | HSTS duration is too short | Issue | Low | −3 |
| Content Security Policy (CSP) | Content Security Policy is set | Pass | — | 0 |
| Content Security Policy (CSP) | No Content Security Policy | Issue | Medium | −7 |
| Content Security Policy (CSP) | Content Security Policy is weak | Issue | Low | −3 |
| Content Security Policy (CSP) | Content Security Policy is only in report mode | Issue | Low | −3 |
| X-Content-Type-Options | MIME sniffing is disabled | Pass | — | 0 |
| X-Content-Type-Options | X-Content-Type-Options header is missing | Issue | Low | −3 |
| Clickjacking protection (X-Frame-Options / frame-ancestors) | Clickjacking protection is enabled | Pass | — | 0 |
| Clickjacking protection (X-Frame-Options / frame-ancestors) | No clickjacking protection | Issue | Medium | −7 |
| Referrer-Policy | Referrer-Policy is set | Pass | — | 0 |
| Referrer-Policy | Referrer-Policy header is missing | Issue | Low | −3 |
| Referrer-Policy | Referrer-Policy leaks full URLs | Issue | Medium | −7 |
| Permissions-Policy | Permissions-Policy is set | Pass | — | 0 |
| Permissions-Policy | Permissions-Policy header is not set | Informational | — | 0 |
| Software version disclosure | No software versions disclosed | Pass | — | 0 |
| Software version disclosure | Server software versions are disclosed | Issue | Low | −3 |
| Cookie security flags | Cookies use secure flags | Pass | — | 0 |
| Cookie security flags | No cookies set on the homepage | Pass | — | 0 |
| Cookie security flags | Cookies can be sent without encryption | Issue | Medium | −7 |
| Cookie security flags | Cookies are missing HttpOnly or SameSite | Issue | Low | −3 |
| Mixed content | No active mixed content found | Pass | — | 0 |
| Mixed content | Homepage loads resources over HTTP | Issue | Medium | −7 |
| Cross-origin resource sharing (CORS) | No permissive CORS policy detected | Pass | — | 0 |
| Cross-origin resource sharing (CORS) | CORS allows any website with credentials | Issue | Medium | −7 |
| security.txt contact file | security.txt is published | Pass | — | 0 |
| security.txt contact file | No security.txt contact file | Informational | — | 0 |
| Exposed Git repository | Git repository is not exposed | Pass | — | 0 |
| Exposed Git repository | Git repository is publicly accessible | Issue | Critical | −30 |
| Exposed environment file | Environment file is not exposed | Pass | — | 0 |
| Exposed environment file | Environment file (.env) is publicly accessible | Issue | Critical | −30 |
| Redirect to another domain | Homepage redirects to another domain | Informational | — | 0 |
| Website assessment | Website checks could not be completed | Not assessed | — | 0 |

### TLS / certificate

| Check | Outcome | Result | Severity | Points |
|---|---|---|---|---|
| Certificate expiry | Certificate is valid | Pass | — | 0 |
| Certificate expiry | Certificate has expired | Issue | Critical | −30 |
| Certificate expiry | Certificate expires very soon | Issue | High | −15 |
| Certificate expiry | Certificate expires within 30 days | Issue | Medium | −7 |
| Certificate trust | Certificate is trusted | Pass | — | 0 |
| Certificate trust | Certificate is not trusted | Issue | Critical | −30 |
| Certificate name match | Certificate matches the domain | Pass | — | 0 |
| Certificate name match | Certificate does not match the domain | Issue | Critical | −30 |
| Certificate key strength | Strong certificate key | Pass | — | 0 |
| Certificate key strength | Weak certificate key | Issue | High | −15 |
| Certificate signature algorithm | Modern signature algorithm | Pass | — | 0 |
| Certificate signature algorithm | Obsolete certificate signature | Issue | High | −15 |
| SSL 2.0 / SSL 3.0 | SSL 2.0 and 3.0 are disabled | Pass | — | 0 |
| SSL 2.0 / SSL 3.0 | Obsolete SSL protocol enabled | Issue | Critical | −30 |
| TLS 1.0 / TLS 1.1 | TLS 1.0 and 1.1 are disabled | Pass | — | 0 |
| TLS 1.0 / TLS 1.1 | Deprecated TLS versions enabled | Issue | Medium | −7 |
| TLS 1.2 / TLS 1.3 support | Modern TLS is supported | Pass | — | 0 |
| TLS 1.2 / TLS 1.3 support | No modern TLS version supported | Issue | High | −15 |
| TLS 1.3 support | TLS 1.3 is supported | Pass | — | 0 |
| TLS 1.3 support | TLS 1.3 is not supported | Issue | Low | −3 |
| Weak cipher suites | No weak cipher suites | Pass | — | 0 |
| Weak cipher suites | Weak cipher suites accepted | Issue | Medium | −7 |
| OCSP stapling | OCSP stapling is enabled | Pass | — | 0 |
| OCSP stapling | OCSP stapling is not enabled | Informational | — | 0 |
| TLS assessment | TLS checks could not be completed | Not assessed | — | 0 |

### E-mail

| Check | Outcome | Result | Severity | Points |
|---|---|---|---|---|
| Mail servers (MX) | Mail servers configured | Pass | — | 0 |
| Mail servers (MX) | Domain does not receive e-mail | Informational | — | 0 |
| Mail servers (MX) | Domain explicitly accepts no e-mail | Informational | — | 0 |
| SPF policy | SPF policy is set | Pass | — | 0 |
| SPF policy | No SPF record | Issue | High | −15 |
| SPF policy | Multiple SPF records | Issue | High | −15 |
| SPF policy | SPF allows every server (+all) | Issue | Critical | −30 |
| SPF policy | SPF does not reject unauthorised servers | Issue | Medium | −7 |
| SPF policy | SPF only soft-fails and DMARC is not enforcing | Issue | Low | −3 |
| SPF DNS lookup limit | SPF lookup count is within limits | Pass | — | 0 |
| SPF DNS lookup limit | SPF exceeds the 10 DNS lookup limit | Issue | Medium | −7 |
| SPF record syntax | SPF syntax is valid | Pass | — | 0 |
| SPF record syntax | SPF record has syntax errors | Issue | Medium | −7 |
| SPF record syntax | SPF uses the deprecated ptr mechanism | Issue | Low | −3 |
| DMARC policy | DMARC policy rejects spoofed mail | Pass | — | 0 |
| DMARC policy | DMARC policy quarantines spoofed mail | Pass | — | 0 |
| DMARC policy | DMARC is in monitoring mode only (p=none) | Issue | Medium | −7 |
| DMARC policy | No DMARC record | Issue | High | −15 |
| DMARC policy | DMARC record is invalid | Issue | High | −15 |
| DMARC policy | Multiple DMARC records | Issue | High | −15 |
| DMARC coverage (pct) | DMARC applies to all mail | Pass | — | 0 |
| DMARC coverage (pct) | DMARC applies only to part of the mail | Issue | Low | −3 |
| DMARC reporting | DMARC reports are collected | Pass | — | 0 |
| DMARC reporting | DMARC reports are not collected | Issue | Low | −3 |
| DMARC subdomain policy | Subdomains are protected | Pass | — | 0 |
| DMARC subdomain policy | Subdomains are excluded from DMARC | Issue | Low | −3 |
| DKIM signing keys | DKIM keys found | Pass | — | 0 |
| DKIM signing keys | No DKIM selector discovered (this does not mean DKIM is missing) | Informational | — | 0 |
| DKIM signing keys | DKIM key is too weak | Issue | High | −15 |
| DKIM signing keys | DKIM key should be upgraded to 2048 bits | Issue | Low | −3 |
| MTA-STS | MTA-STS is enforced | Pass | — | 0 |
| MTA-STS | MTA-STS is not configured | Informational | — | 0 |
| MTA-STS | MTA-STS is in … mode | Informational | — | 0 |
| MTA-STS | MTA-STS is misconfigured | Issue | Medium | −7 |
| SMTP TLS reporting (TLS-RPT) | TLS reporting is enabled | Pass | — | 0 |
| SMTP TLS reporting (TLS-RPT) | SMTP TLS reporting is not configured | Informational | — | 0 |
| E-mail assessment | E-mail checks could not be completed | Not assessed | — | 0 |

### DNS

| Check | Outcome | Result | Severity | Points |
|---|---|---|---|---|
| Domain address records | Domain resolves to public addresses | Pass | — | 0 |
| Domain address records | Domain has no web address | Informational | — | 0 |
| Domain address records | Domain points to private addresses | Not assessed | — | 0 |
| Nameserver redundancy | Redundant nameservers | Pass | — | 0 |
| Nameserver redundancy | Only one nameserver | Issue | Medium | −7 |
| CAA records | CAA records restrict certificate issuance | Pass | — | 0 |
| CAA records | No CAA records | Issue | Low | −3 |
| DNSSEC | DNSSEC is enabled | Pass | — | 0 |
| DNSSEC | DNSSEC is not enabled | Issue | Low | −3 |
| IPv6 availability | IPv6 is available | Pass | — | 0 |
| IPv6 availability | No IPv6 address | Informational | — | 0 |
| DNS zone transfer | Zone transfer is refused | Pass | — | 0 |
| DNS zone transfer | DNS zone transfer is open | Issue | High | −15 |
| DNS assessment | DNS checks could not be completed | Not assessed | — | 0 |
