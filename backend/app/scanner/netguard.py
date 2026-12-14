"""Egress guard for every outbound connection the scanner makes.

Controls (see docs/SECURITY.md):
* strict hostname validation (no IP literals, ports, credentials, internal TLDs)
* DNS resolution through *public* resolvers only (avoids split-horizon internal answers)
* a host is rejected if ANY of its addresses is non-public (private, loopback, link-local /
  cloud metadata, CGNAT, multicast, reserved, documentation, NAT64/6to4/Teredo-embedded…)
* connections are pinned to the validated IP, so a second DNS answer (rebinding) is never used
* only ports 80/443, only http/https; redirects are re-validated hop by hop by the HTTP client
"""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass, field
from functools import lru_cache

import dns.exception
import dns.resolver
import idna
from publicsuffixlist import PublicSuffixList

from app.core.config import get_settings

_psl = PublicSuffixList()

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address

_BLOCKED_NETWORKS_RAW = [
    # IPv4
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12",
    "192.0.0.0/24", "192.0.2.0/24", "192.88.99.0/24", "192.168.0.0/16", "198.18.0.0/15",
    "198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/4", "240.0.0.0/4", "255.255.255.255/32",
    # IPv6
    "::/128", "::1/128", "::ffff:0:0/96", "64:ff9b:1::/48", "100::/64", "2001::/23", "2001:db8::/32",
    "2002::/16", "fc00::/7", "fe80::/10", "fec0::/10", "ff00::/8",
]
_BLOCKED_NETWORKS = [ipaddress.ip_network(n) for n in _BLOCKED_NETWORKS_RAW]
_NAT64_WKP = ipaddress.ip_network("64:ff9b::/96")

_BLOCKED_SUFFIXES = (
    "localhost", "local", "localdomain", "internal", "intranet", "lan", "home", "corp", "private",
    "test", "example", "invalid", "onion", "arpa", "home.arpa", "kubernetes", "cluster.local", "svc",
)
_LABEL_RE = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")


class TargetValidationError(ValueError):
    """The user-supplied target is not an acceptable public hostname."""


class BlockedTargetError(Exception):
    """The target resolves to an address the scanner must never contact."""

    def __init__(self, message: str, addresses: list[str] | None = None):
        super().__init__(message)
        self.addresses = addresses or []


class ResolutionError(Exception):
    """The hostname has no usable address records."""


@lru_cache
def _extra_blocked() -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    nets = []
    for raw in get_settings().extra_blocked_cidr_list:
        try:
            nets.append(ipaddress.ip_network(raw, strict=False))
        except ValueError:
            continue
    return tuple(nets)


def _embedded_ipv4(ip: ipaddress.IPv6Address) -> ipaddress.IPv4Address | None:
    if ip.ipv4_mapped:
        return ip.ipv4_mapped
    if ip.sixtofour:
        return ip.sixtofour
    if ip.teredo:
        return ip.teredo[1]
    if ip in _NAT64_WKP:
        return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return None


def is_public_ip(value: str | IPAddress) -> bool:
    """True only for globally routable unicast addresses that are safe to contact."""
    try:
        ip = ipaddress.ip_address(value) if isinstance(value, str) else value
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        embedded = _embedded_ipv4(ip)
        if embedded is not None and not is_public_ip(embedded):
            return False
        if ip in _NAT64_WKP:
            return embedded is not None and is_public_ip(embedded)
    if not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local:
        return False
    if ip.is_private or ip.is_unspecified:
        return False
    for net in _BLOCKED_NETWORKS:
        if ip.version == net.version and ip in net:
            return False
    for net in _extra_blocked():
        if ip.version == net.version and ip in net:
            return False
    return True


def normalize_hostname(raw: str) -> str:
    """Validate and normalise user input into an ASCII (punycode) public hostname.

    Accepts "Example.az", "https://www.example.az/path" (the hostname is extracted) and IDNs.
    Rejects IP literals, ports, credentials, single-label and internal names, public suffixes.
    """
    if not isinstance(raw, str):
        raise TargetValidationError("Domain must be a string.")
    value = raw.strip().lower()
    if not value or len(value) > 300:
        raise TargetValidationError("Enter a domain name such as example.az.")
    if "://" in value:
        scheme, _, rest = value.partition("://")
        if scheme not in ("http", "https"):
            raise TargetValidationError("Only web domains can be added.")
        value = rest
    value = value.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    if "@" in value:
        raise TargetValidationError("Credentials are not allowed in a domain.")
    if value.startswith("[") or value.count(":") > 1:
        raise TargetValidationError("IP addresses cannot be scanned; enter a domain name.")
    if ":" in value:
        raise TargetValidationError("Enter the domain without a port number.")
    value = value.rstrip(".")
    try:
        ipaddress.ip_address(value)
        raise TargetValidationError("IP addresses cannot be scanned; enter a domain name.")
    except ValueError:
        pass
    if re.fullmatch(r"[0-9.]+", value):
        raise TargetValidationError("IP addresses cannot be scanned; enter a domain name.")
    try:
        ascii_host = idna.encode(value, uts46=True).decode("ascii")
    except idna.IDNAError as exc:
        raise TargetValidationError("The domain contains invalid characters.") from exc
    if len(ascii_host) > 253:
        raise TargetValidationError("The domain name is too long.")
    labels = ascii_host.split(".")
    if len(labels) < 2:
        raise TargetValidationError("Enter a full domain name such as example.az.")
    if any(not _LABEL_RE.match(label) for label in labels):
        raise TargetValidationError("The domain name is not valid.")
    if labels[-1].isdigit():
        raise TargetValidationError("The domain name is not valid.")
    for suffix in _BLOCKED_SUFFIXES:
        if ascii_host == suffix or ascii_host.endswith("." + suffix):
            raise TargetValidationError("Internal or reserved domain names cannot be scanned.")
    public_suffix = _psl.publicsuffix(ascii_host, accept_unknown=False)
    if public_suffix is None:
        raise TargetValidationError("The domain does not use a recognised public top-level domain.")
    if public_suffix == ascii_host:
        raise TargetValidationError("Enter your domain, not a top-level domain.")
    return ascii_host


def registrable_domain(hostname: str) -> str:
    """Organizational domain (e.g. shop.example.com.az -> example.com.az)."""
    return _psl.privatesuffix(hostname) or hostname


@dataclass
class ResolvedHost:
    hostname: str
    ipv4: list[str] = field(default_factory=list)
    ipv6: list[str] = field(default_factory=list)

    @property
    def addresses(self) -> list[str]:
        return [*self.ipv4, *self.ipv6]

    @property
    def preferred(self) -> str:
        return (self.ipv4 or self.ipv6)[0]


def build_resolver() -> dns.resolver.Resolver:
    settings = get_settings()
    resolver = dns.resolver.Resolver(configure=not settings.dns_resolver_list)
    if settings.dns_resolver_list:
        resolver.nameservers = settings.dns_resolver_list
    resolver.timeout = settings.dns_timeout_seconds
    resolver.lifetime = settings.dns_timeout_seconds * 2
    resolver.use_edns(0, 0, 1232)
    return resolver


class PublicResolver:
    """DNS helper that only ever returns public addresses (or raises)."""

    def __init__(self, resolver: dns.resolver.Resolver | None = None):
        self.resolver = resolver or build_resolver()

    def query(self, name: str, rdtype: str) -> list:
        """Return the answer RRs, or [] for NXDOMAIN/NOANSWER. Raises on timeouts."""
        try:
            answer = self.resolver.resolve(name, rdtype, raise_on_no_answer=False)
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
            return []
        except dns.resolver.NoNameservers:
            return []
        if answer.rrset is None:
            return []
        return list(answer.rrset)

    def domain_exists(self, name: str) -> bool | None:
        """False if the name does not exist (NXDOMAIN), True if it does, None if unknown (timeout)."""
        try:
            self.resolver.resolve(name, "SOA", raise_on_no_answer=False)
            return True
        except dns.resolver.NXDOMAIN:
            return False
        except dns.exception.DNSException:
            return None

    def query_txt(self, name: str) -> list[str]:
        records = []
        for rr in self.query(name, "TXT"):
            records.append(b"".join(rr.strings).decode("utf-8", errors="replace"))
        return records

    def resolve_host(self, hostname: str) -> ResolvedHost:
        result = ResolvedHost(hostname=hostname)
        errors = 0
        for rdtype, bucket in (("A", result.ipv4), ("AAAA", result.ipv6)):
            try:
                bucket.extend(rr.to_text() for rr in self.query(hostname, rdtype))
            except dns.exception.DNSException:
                errors += 1
        if errors == 2:
            raise ResolutionError("DNS lookup failed")
        return result

    def resolve_public(self, hostname: str) -> ResolvedHost:
        """Resolve and enforce that every address is public. Raises BlockedTargetError."""
        host = self.resolve_host(hostname)
        if not host.addresses:
            raise ResolutionError("The domain has no A/AAAA records")
        blocked = [ip for ip in host.addresses if not is_public_ip(ip)]
        if blocked:
            raise BlockedTargetError("The domain resolves to non-public addresses", blocked)
        return host
