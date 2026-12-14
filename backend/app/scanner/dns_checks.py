"""Basic DNS posture: address records, nameservers, CAA, DNSSEC, IPv6 and (verified domains
only) a zone-transfer (AXFR) exposure test against the domain's own nameservers."""
from __future__ import annotations

from dataclasses import dataclass, field

import dns.exception
import dns.query
import dns.rdatatype

from app.scanner.netguard import PublicResolver, ResolvedHost, is_public_ip, registrable_domain
from app.scanner.result import CheckResult, r


@dataclass
class DnsScanOutput:
    results: list[CheckResult]
    summary: dict
    host: ResolvedHost | None = None
    public_ip: str | None = None
    blocked: bool = False
    nameservers: list[str] = field(default_factory=list)


def _caa_records(resolver: PublicResolver, hostname: str) -> tuple[list[str], str | None]:
    """RFC 8659 tree climbing from the hostname up to the registrable domain."""
    org = registrable_domain(hostname)
    labels = hostname.split(".")
    for i in range(len(labels)):
        name = ".".join(labels[i:])
        recs = [rr.to_text() for rr in resolver.query(name, "CAA")]
        if recs:
            return recs, name
        if name == org:
            break
    return [], None


def test_axfr(resolver: PublicResolver, zone: str, nameservers: list[str], timeout: float = 6.0) -> dict | None:
    """Attempt a zone transfer from each public nameserver. Returns details if one succeeds."""
    for ns in nameservers[:4]:
        try:
            ips = [rr.to_text() for rr in resolver.query(ns, "A")]
        except dns.exception.DNSException:
            continue
        for ip in ips[:1]:
            if not is_public_ip(ip):
                continue
            try:
                count = 0
                for message in dns.query.xfr(ip, zone, timeout=timeout, lifetime=timeout * 2):
                    count += sum(len(rrset) for rrset in message.answer)
                    if count > 2:
                        return {"nameserver": ns, "records_seen": count}
                if count > 2:
                    return {"nameserver": ns, "records_seen": count}
            except Exception:  # noqa: BLE001 - refused/timeout/formerr all mean "not open"
                continue
    return None


def run_dns_checks(hostname: str, resolver: PublicResolver, extended: bool = False) -> DnsScanOutput:
    results: list[CheckResult] = []
    summary: dict = {"hostname": hostname}
    org = registrable_domain(hostname)
    out = DnsScanOutput(results=results, summary=summary)

    try:
        host = resolver.resolve_host(hostname)
    except Exception:  # noqa: BLE001
        results.append(r("dns.assessment.not_assessed", {"reason": "DNS lookup failed"}))
        summary["error"] = "dns"
        return out
    out.host = host
    summary["a"] = host.ipv4
    summary["aaaa"] = host.ipv6
    if not host.addresses:
        results.append(r("dns.resolution.no_address", {"domain": hostname}))
    else:
        non_public = [ip for ip in host.addresses if not is_public_ip(ip)]
        if non_public:
            out.blocked = True
            results.append(r("dns.resolution.private", {"addresses": ", ".join(non_public[:4])}, addresses=non_public[:10]))
        else:
            out.public_ip = host.preferred
            results.append(r("dns.resolution.ok", {"ipv4": ", ".join(host.ipv4[:4]), "ipv6": ", ".join(host.ipv6[:4])}))
            results.append(r("dns.ipv6.ok", {}) if host.ipv6 else r("dns.ipv6.missing", {}))

    try:
        ns = sorted(rr.target.to_text().rstrip(".").lower() for rr in resolver.query(org, "NS"))
        out.nameservers = ns
        summary["nameservers"] = ns
        if len(ns) >= 2:
            results.append(r("dns.nameservers.ok", {"count": len(ns), "zone": org}, nameservers=ns))
        elif len(ns) == 1:
            results.append(r("dns.nameservers.single", {"zone": org}, nameservers=ns))
    except dns.exception.DNSException:
        pass

    try:
        caa, at = _caa_records(resolver, hostname)
        summary["caa"] = caa
        results.append(r("dns.caa.ok", {"records": "; ".join(caa[:4]), "at": at}) if caa else r("dns.caa.missing", {"domain": org}))
    except dns.exception.DNSException:
        pass

    try:
        ds = resolver.query(org, "DS")
        summary["dnssec"] = bool(ds)
        results.append(r("dns.dnssec.ok", {"zone": org}) if ds else r("dns.dnssec.missing", {"zone": org}))
    except dns.exception.DNSException:
        pass

    if extended and out.nameservers:
        leak = test_axfr(resolver, org, out.nameservers)
        results.append(r("dns.axfr.open", {"nameserver": leak["nameserver"], "zone": org}, **leak) if leak
                       else r("dns.axfr.ok", {"zone": org}))
    return out
