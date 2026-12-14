"""E-mail authentication checks: MX, SPF, DMARC, DKIM, MTA-STS, TLS-RPT.

Everything here is read from public DNS (plus the public MTA-STS policy file over HTTPS).
DKIM selectors cannot be enumerated through DNS: a selector that is not discovered does NOT
mean DKIM is missing, and results say so explicitly.
"""
from __future__ import annotations

import base64
import ipaddress
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import dns.exception
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa

from app.scanner.netguard import PublicResolver, registrable_domain
from app.scanner.result import CheckResult, r

COMMON_DKIM_SELECTORS = [
    "default", "dkim", "mail", "selector1", "selector2", "google", "k1", "k2", "k3", "s1", "s2",
    "smtp", "email", "key1", "key2", "mx", "mandrill", "mailjet", "mxvault", "zoho", "zmail",
    "protonmail", "protonmail2", "fm1", "fm2", "sig1", "everlytickey1", "dkim1", "mailo", "yandex",
]
SPF_LOOKUP_LIMIT = 10
_SELECTOR_RE = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62})$", re.I)


def valid_selector(selector: str) -> bool:
    return bool(_SELECTOR_RE.match(selector)) and ".." not in selector


# ======================================================================= SPF
@dataclass
class SpfTerm:
    qualifier: str
    name: str
    value: str | None


@dataclass
class SpfRecord:
    raw: str
    terms: list[SpfTerm] = field(default_factory=list)
    modifiers: dict[str, str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    @property
    def all_qualifier(self) -> str | None:
        for t in self.terms:
            if t.name == "all":
                return t.qualifier
        return None

    def mechanisms(self, name: str) -> list[SpfTerm]:
        return [t for t in self.terms if t.name == name]


_SPF_MECHANISMS = {"all", "include", "a", "mx", "ptr", "ip4", "ip6", "exists"}


def is_spf(txt: str) -> bool:
    low = txt.strip().lower()
    return low == "v=spf1" or low.startswith("v=spf1 ")


def parse_spf(raw: str) -> SpfRecord:
    rec = SpfRecord(raw=raw.strip())
    parts = raw.strip().split()
    for token in parts[1:]:
        if "=" in token and token.split("=", 1)[0].lower() not in _SPF_MECHANISMS and ":" not in token.split("=", 1)[0]:
            name, value = token.split("=", 1)
            name = name.lower()
            if name in rec.modifiers:
                rec.errors.append(f"duplicate modifier '{name}'")
            rec.modifiers[name] = value
            if name in ("redirect", "exp") and not value:
                rec.errors.append(f"empty {name}= modifier")
            continue
        qualifier = "+"
        if token[0] in "+-~?":
            qualifier, token = token[0], token[1:]
        name, sep, value = token.partition(":")
        if not sep and "/" in name:
            name, _, cidr = name.partition("/")
            value = None
        name = name.lower()
        if name not in _SPF_MECHANISMS:
            rec.errors.append(f"unknown mechanism '{token}'")
            continue
        val = value if sep else None
        if name in ("ip4", "ip6"):
            try:
                net = ipaddress.ip_network(val or "", strict=False)
                if (name == "ip4") != (net.version == 4):
                    rec.errors.append(f"wrong address family in '{token}'")
            except ValueError:
                rec.errors.append(f"invalid network '{token}'")
        elif name in ("include", "exists") and not val:
            rec.errors.append(f"'{name}' requires a domain")
        elif name == "all" and val:
            rec.errors.append("'all' takes no argument")
        rec.terms.append(SpfTerm(qualifier=qualifier, name=name, value=val))
    if rec.all_qualifier is not None:
        idx = next(i for i, t in enumerate(rec.terms) if t.name == "all")
        if idx != len(rec.terms) - 1:
            rec.errors.append("mechanisms after 'all' are ignored")
    return rec


class SpfEvaluator:
    """Counts DNS-querying terms recursively (RFC 7208 §4.6.4) with hard safety caps."""

    def __init__(self, resolver: PublicResolver, max_queries: int = 40):
        self.resolver = resolver
        self.max_queries = max_queries
        self.queries = 0
        self.lookups = 0
        self.void_lookups = 0
        self.errors: list[str] = []
        self.visited: set[str] = set()

    def _fetch(self, domain: str) -> SpfRecord | None:
        if self.queries >= self.max_queries:
            self.errors.append("query budget exhausted")
            return None
        self.queries += 1
        try:
            records = [t for t in self.resolver.query_txt(domain) if is_spf(t)]
        except dns.exception.DNSException:
            self.errors.append(f"lookup failed for {domain}")
            return None
        if not records:
            self.void_lookups += 1
            self.errors.append(f"no SPF record at {domain}")
            return None
        if len(records) > 1:
            self.errors.append(f"multiple SPF records at {domain}")
        return parse_spf(records[0])

    def count(self, record: SpfRecord, depth: int = 0) -> None:
        if depth > 10:
            self.errors.append("include depth exceeded")
            return
        for term in record.terms:
            if term.name in ("include", "a", "mx", "ptr", "exists"):
                self.lookups += 1
            if term.name == "include" and term.value and "%" not in term.value:
                target = term.value.lower().rstrip(".")
                if target in self.visited:
                    continue
                self.visited.add(target)
                child = self._fetch(target)
                if child:
                    self.count(child, depth + 1)
            if self.lookups > SPF_LOOKUP_LIMIT + 5:
                return
        redirect = record.modifiers.get("redirect")
        if redirect and record.all_qualifier is None:
            self.lookups += 1
            target = redirect.lower().rstrip(".")
            if target not in self.visited and "%" not in target:
                self.visited.add(target)
                child = self._fetch(target)
                if child:
                    self.count(child, depth + 1)


def effective_all(resolver: PublicResolver, record: SpfRecord) -> tuple[str | None, str | None]:
    """Return (qualifier of the effective 'all', the redirect domain used if any)."""
    if record.all_qualifier is not None:
        return record.all_qualifier, None
    redirect = record.modifiers.get("redirect")
    hops = 0
    while redirect and hops < 5 and "%" not in redirect:
        hops += 1
        try:
            records = [t for t in resolver.query_txt(redirect) if is_spf(t)]
        except dns.exception.DNSException:
            return None, redirect
        if len(records) != 1:
            return None, redirect
        target = parse_spf(records[0])
        if target.all_qualifier is not None:
            return target.all_qualifier, redirect
        redirect = target.modifiers.get("redirect")
    return None, None


# ======================================================================= DMARC
@dataclass
class DmarcRecord:
    raw: str
    tags: dict[str, str]
    errors: list[str]

    @property
    def policy(self) -> str | None:
        p = self.tags.get("p", "").lower()
        return p if p in ("none", "quarantine", "reject") else None

    @property
    def subdomain_policy(self) -> str | None:
        sp = self.tags.get("sp", "").lower()
        return sp if sp in ("none", "quarantine", "reject") else None

    @property
    def pct(self) -> int:
        try:
            return max(0, min(100, int(self.tags.get("pct", "100"))))
        except ValueError:
            return 100


def is_dmarc(txt: str) -> bool:
    return txt.strip().lower().replace(" ", "").startswith("v=dmarc1")


def parse_dmarc(raw: str) -> DmarcRecord:
    tags: dict[str, str] = {}
    errors: list[str] = []
    parts = [p.strip() for p in raw.strip().split(";") if p.strip()]
    for i, part in enumerate(parts):
        if "=" not in part:
            errors.append(f"malformed tag '{part}'")
            continue
        k, v = part.split("=", 1)
        k, v = k.strip().lower(), v.strip()
        if i == 0 and (k != "v" or v.upper() != "DMARC1"):
            errors.append("record must start with v=DMARC1")
        tags[k] = v
    if "p" not in tags:
        errors.append("required tag p= is missing")
    elif tags["p"].lower() not in ("none", "quarantine", "reject"):
        errors.append(f"invalid policy p={tags['p']}")
    if "sp" in tags and tags["sp"].lower() not in ("none", "quarantine", "reject"):
        errors.append(f"invalid subdomain policy sp={tags['sp']}")
    if "pct" in tags:
        try:
            if not 0 <= int(tags["pct"]) <= 100:
                errors.append("pct must be between 0 and 100")
        except ValueError:
            errors.append("pct must be a number")
    return DmarcRecord(raw=raw.strip(), tags=tags, errors=errors)


# ======================================================================= DKIM
def parse_dkim(raw: str) -> dict:
    tags: dict[str, str] = {}
    for part in raw.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            tags[k.strip().lower()] = re.sub(r"\s+", "", v)
    info: dict = {"key_type": tags.get("k", "rsa").lower(), "revoked": False, "bits": None, "valid": True}
    p = tags.get("p")
    if p is None:
        info["valid"] = False
        return info
    if p == "":
        info["revoked"] = True
        return info
    try:
        der = base64.b64decode(p + "=" * (-len(p) % 4), validate=False)
    except ValueError:
        info["valid"] = False
        return info
    if info["key_type"] == "ed25519":
        info["bits"] = 256 if len(der) == 32 else None
        return info
    try:
        key = serialization.load_der_public_key(der)
        if isinstance(key, rsa.RSAPublicKey):
            info["bits"] = key.key_size
        elif isinstance(key, ed25519.Ed25519PublicKey):
            info["key_type"], info["bits"] = "ed25519", 256
    except Exception:  # noqa: BLE001 - malformed or unsupported key material
        info["valid"] = False
    return info


# ======================================================================= runner
@dataclass
class EmailScanOutput:
    results: list[CheckResult]
    summary: dict


def _txt(resolver: PublicResolver, name: str) -> list[str]:
    return resolver.query_txt(name)


def run_email_checks(hostname: str, resolver: PublicResolver, dkim_selectors: list[str] | None = None,
                     http_client=None) -> EmailScanOutput:
    results: list[CheckResult] = []
    summary: dict = {"domain": hostname}
    org_domain = registrable_domain(hostname)

    # ------------------------------------------------------------- MX
    try:
        mx_rrs = resolver.query(hostname, "MX")
    except dns.exception.DNSException:
        return EmailScanOutput(
            [r("email.assessment.not_assessed", {"reason": "DNS lookup timed out"})],
            {"domain": hostname, "error": "dns_timeout"},
        )
    mx_hosts = sorted((rr.preference, rr.exchange.to_text().rstrip(".")) for rr in mx_rrs)
    null_mx = len(mx_hosts) == 1 and mx_hosts[0][1] in ("", ".")
    has_mx = bool(mx_hosts) and not null_mx
    summary["mx"] = [{"preference": p, "host": h} for p, h in mx_hosts]
    if null_mx:
        results.append(r("email.mx.null", {"domain": hostname}))
    elif not mx_hosts:
        results.append(r("email.mx.none", {"domain": hostname}))
    else:
        results.append(r("email.mx.ok", {"count": len(mx_hosts)}, mx=[h for _, h in mx_hosts]))

    # ------------------------------------------------------------- DMARC (needed to grade SPF ~all)
    dmarc_policy: str | None = None
    dmarc_pct = 100
    dmarc_source = None
    dmarc_records: list[str] = []
    try:
        dmarc_records = [t for t in _txt(resolver, f"_dmarc.{hostname}") if is_dmarc(t)]
        dmarc_source = f"_dmarc.{hostname}"
        inherited = False
        if not dmarc_records and org_domain != hostname:
            dmarc_records = [t for t in _txt(resolver, f"_dmarc.{org_domain}") if is_dmarc(t)]
            dmarc_source = f"_dmarc.{org_domain}"
            inherited = True
    except dns.exception.DNSException:
        dmarc_records, inherited = [], False
        results.append(r("email.assessment.not_assessed", {"reason": "DMARC lookup timed out"}))
        dmarc_source = None
    if dmarc_source:
        if not dmarc_records:
            results.append(r("email.dmarc.missing", {"domain": hostname}))
        elif len(dmarc_records) > 1:
            results.append(r("email.dmarc.multiple", {"count": len(dmarc_records)}, records=dmarc_records))
        else:
            rec = parse_dmarc(dmarc_records[0])
            summary["dmarc"] = {"record": rec.raw, "source": dmarc_source, "tags": rec.tags}
            if rec.errors or rec.policy is None:
                results.append(r("email.dmarc.invalid", {"errors": "; ".join(rec.errors)}, record=rec.raw))
            else:
                policy = rec.policy
                if inherited and rec.subdomain_policy:
                    policy = rec.subdomain_policy
                dmarc_policy, dmarc_pct = policy, rec.pct
                params = {"policy": policy, "source": dmarc_source, "domain": hostname}
                key = {"reject": "email.dmarc.reject", "quarantine": "email.dmarc.quarantine", "none": "email.dmarc.none"}[policy]
                results.append(r(key, params, record=rec.raw, source=dmarc_source))
                if policy != "none":
                    results.append(r("email.dmarc_pct.ok" if rec.pct == 100 else "email.dmarc_pct.partial",
                                     {"pct": rec.pct}, record=rec.raw))
                    if not inherited and rec.subdomain_policy == "none":
                        results.append(r("email.dmarc_subdomain.weak", {"policy": policy}, record=rec.raw))
                    elif not inherited:
                        results.append(r("email.dmarc_subdomain.ok", {"policy": rec.subdomain_policy or policy}))
                if rec.tags.get("rua"):
                    results.append(r("email.dmarc_reporting.ok", {"rua": rec.tags["rua"]}))
                else:
                    results.append(r("email.dmarc_reporting.missing", {"domain": hostname}, record=rec.raw))
    dmarc_enforced = dmarc_policy in ("quarantine", "reject")

    # ------------------------------------------------------------- SPF
    spf_qualifier: str | None = None
    spf_raw: str | None = None
    try:
        spf_records = [t for t in _txt(resolver, hostname) if is_spf(t)]
    except dns.exception.DNSException:
        spf_records = None
        results.append(r("email.assessment.not_assessed", {"reason": "SPF lookup timed out"}))
    if spf_records is not None:
        if not spf_records:
            results.append(r("email.spf.missing", {"domain": hostname, "has_mx": has_mx}))
        elif len(spf_records) > 1:
            results.append(r("email.spf.multiple", {"count": len(spf_records)}, records=spf_records))
        else:
            spf_raw = spf_records[0]
            rec = parse_spf(spf_raw)
            summary["spf"] = {"record": spf_raw}
            spf_qualifier, via_redirect = effective_all(resolver, rec)
            ev = {"record": spf_raw}
            if via_redirect:
                ev["redirect"] = via_redirect
            if spf_qualifier == "+":
                results.append(r("email.spf.plus_all", {"record": spf_raw}, **ev))
            elif spf_qualifier in (None, "?"):
                results.append(r("email.spf.neutral", {"qualifier": "?all" if spf_qualifier else "none"}, **ev))
            elif spf_qualifier == "~":
                if dmarc_enforced:
                    results.append(r("email.spf.ok", {"qualifier": "~all", "dmarc": dmarc_policy}, **ev))
                else:
                    results.append(r("email.spf.softfail", {"qualifier": "~all"}, **ev))
            else:
                results.append(r("email.spf.ok", {"qualifier": "-all"}, **ev))
            # lookup budget
            evaluator = SpfEvaluator(resolver)
            evaluator.count(rec)
            summary["spf"]["dns_lookups"] = evaluator.lookups
            if evaluator.lookups > SPF_LOOKUP_LIMIT:
                results.append(r("email.spf_lookups.exceeded", {"lookups": evaluator.lookups, "limit": SPF_LOOKUP_LIMIT},
                                 record=spf_raw, notes=evaluator.errors[:10]))
            else:
                results.append(r("email.spf_lookups.ok", {"lookups": evaluator.lookups, "limit": SPF_LOOKUP_LIMIT}))
            if rec.errors:
                results.append(r("email.spf_mechanisms.invalid", {"errors": "; ".join(rec.errors[:5])}, record=spf_raw))
            elif rec.mechanisms("ptr"):
                results.append(r("email.spf_mechanisms.ptr", {}, record=spf_raw))
            else:
                results.append(r("email.spf_mechanisms.ok", {}))

    # ------------------------------------------------------------- DKIM
    selectors: list[str] = []
    for s in [*(dkim_selectors or []), *COMMON_DKIM_SELECTORS]:
        s = s.strip().lower()
        if valid_selector(s) and s not in selectors:
            selectors.append(s)
    found: list[dict] = []

    def probe(selector: str) -> dict | None:
        try:
            txts = _txt(resolver, f"{selector}._domainkey.{hostname}")
        except dns.exception.DNSException:
            return None
        for t in txts:
            compact = t.replace(" ", "")
            if compact.startswith("v=DKIM1") or compact.startswith("p=") or ";p=" in compact:
                info = parse_dkim(t)
                info["selector"] = selector
                return info
        return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        for info in pool.map(probe, selectors):
            if info:
                found.append(info)
    summary["dkim"] = {"selectors_checked": len(selectors), "found": found}
    active = [f for f in found if f["valid"] and not f["revoked"]]
    if active:
        names = ", ".join(f["selector"] for f in active)
        results.append(r("email.dkim.found", {"selectors": names, "count": len(active)}, keys=active))
        weak = [f for f in active if f["key_type"] == "rsa" and f["bits"] and f["bits"] < 1024]
        short = [f for f in active if f["key_type"] == "rsa" and f["bits"] and 1024 <= f["bits"] < 2048]
        if weak:
            results.append(r("email.dkim.weak_key", {"selectors": ", ".join(f["selector"] for f in weak),
                                                     "bits": min(f["bits"] for f in weak)}, keys=weak))
        elif short:
            results.append(r("email.dkim.short_key", {"selectors": ", ".join(f["selector"] for f in short),
                                                      "bits": min(f["bits"] for f in short)}, keys=short))
    else:
        results.append(r("email.dkim.not_discovered", {"count": len(selectors), "domain": hostname},
                         selectors_checked=selectors, revoked=[f["selector"] for f in found if f["revoked"]]))

    # ------------------------------------------------------------- MTA-STS / TLS-RPT (receiving domains only)
    if has_mx:
        try:
            sts = [t for t in _txt(resolver, f"_mta-sts.{hostname}") if t.lower().replace(" ", "").startswith("v=stsv1")]
        except dns.exception.DNSException:
            sts = None
        if sts is not None:
            if not sts:
                results.append(r("email.mta_sts.missing", {"domain": hostname}))
            else:
                results.append(_check_mta_sts_policy(hostname, http_client, sts[0]))
        try:
            rpt = [t for t in _txt(resolver, f"_smtp._tls.{hostname}") if t.lower().replace(" ", "").startswith("v=tlsrptv1")]
            results.append(r("email.tls_rpt.ok", {}, record=rpt[0]) if rpt else r("email.tls_rpt.missing", {"domain": hostname}))
        except dns.exception.DNSException:
            pass

    # ------------------------------------------------------------- spoofing verdict
    if spf_qualifier == "+" or not dmarc_records or dmarc_policy is None:
        verdict = "vulnerable"
    elif dmarc_enforced and dmarc_pct == 100 and spf_raw:
        verdict = "protected"
    else:
        verdict = "partial"
    summary["spoofing_protection"] = verdict
    summary["has_mx"] = has_mx
    return EmailScanOutput(results=results, summary=summary)


def _check_mta_sts_policy(hostname: str, http_client, txt: str) -> CheckResult:
    if http_client is None:
        return r("email.mta_sts.invalid", {"reason": "policy not fetched"}, record=txt)
    from app.scanner.http_client import FetchError

    url = f"https://mta-sts.{hostname}/.well-known/mta-sts.txt"
    try:
        res = http_client.fetch(url, follow_redirects=False, max_bytes=64 * 1024)
    except FetchError as exc:
        return r("email.mta_sts.invalid", {"reason": f"policy file unreachable ({exc.kind})"}, record=txt, url=url)
    if res.status != 200:
        return r("email.mta_sts.invalid", {"reason": f"policy file returned HTTP {res.status}"}, record=txt, url=url)
    fields: dict[str, list[str]] = {}
    for line in res.text.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fields.setdefault(k.strip().lower(), []).append(v.strip())
    mode = (fields.get("mode") or [""])[0].lower()
    if (fields.get("version") or [""])[0] != "STSv1" or mode not in ("enforce", "testing", "none") or not fields.get("max_age"):
        return r("email.mta_sts.invalid", {"reason": "policy file is malformed"}, record=txt, url=url)
    if mode == "enforce":
        return r("email.mta_sts.ok", {"mode": mode}, record=txt, policy=fields)
    return r("email.mta_sts.testing", {"mode": mode}, record=txt, policy=fields)
