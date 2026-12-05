"""Opt-in routing of metadata-provider calls through the meta-tronome proxy.

meta-tronome is a caching, per-service rate-limiting reverse proxy. When
``META_TRONOME_URL`` is set, direct calls to the metadata services it
supports are redirected to ``<META_TRONOME_URL>/proxy/<service>/<path>``.
When it is unset (the default) every function here returns its input
unchanged, so the pipeline behaves exactly as before -- fully opt-in.

The proxy is also the rate limiter for the services it fronts, so callers
should stop applying their own limiter while the proxy is active. Wrap a
local limiter in :class:`NoOpWhenProxied`, or bypass it in a shared HTTP
helper with :func:`is_proxy_request`.

Service base URLs must match meta-tronome's configured base_urls; the proxy
path is the direct URL with its service base stripped, e.g.
``https://musicbrainz.org/ws/2/release/<mbid>`` ->
``<proxy>/proxy/musicbrainz/release/<mbid>``.

Routing is deliberately scoped to the rate-limited providers the pipeline
actually uses: the call sites route musicbrainz, itunes and lrclib. Other
providers are not sent through the proxy and stay on their direct path, so
the proxy only fronts the rate-limited services it is meant to protect.
"""

from __future__ import annotations

import os
from urllib.parse import urlsplit

# service -> direct base URL (must match meta-tronome's configured base_urls)
_SERVICES = {
    "musicbrainz": "https://musicbrainz.org/ws/2",
    "discogs": "https://api.discogs.com",
    "acoustid": "https://api.acoustid.org",
    "itunes": "https://itunes.apple.com",
    "lrclib": "https://lrclib.net",
    "shazam": "https://api.shazam.com",
}


def _proxy_url() -> str:
    return (os.environ.get("META_TRONOME_URL") or "").rstrip("/")


def enabled() -> bool:
    """True when the meta-tronome proxy is configured (opt-in)."""
    return bool(_proxy_url())


def proxy_url(url: str) -> str:
    """Rewrite a direct metadata URL through the proxy, or return it unchanged.

    Handles service base URLs and full URLs (query strings preserved).
    """
    base = _proxy_url()
    if not base:
        return url
    parts = urlsplit(url)
    for service, svc_base in _SERVICES.items():
        b = urlsplit(svc_base)
        if parts.netloc != b.netloc:
            continue
        base_path = b.path.rstrip("/")
        path = parts.path
        if path == base_path:
            rest = ""
        elif path.startswith(base_path + "/"):
            rest = path[len(base_path):].lstrip("/")
        else:
            continue
        query = f"?{parts.query}" if parts.query else ""
        return f"{base}/proxy/{service}/{rest}{query}"
    return url


def is_proxy_request(url: str) -> bool:
    """True if ``url`` is routed through the configured meta-tronome proxy."""
    base = _proxy_url()
    if not base:
        return False
    try:
        return urlsplit(url).netloc == urlsplit(base).netloc
    except ValueError:
        return False


class NoOpWhenProxied:
    """Wrap a limiter so it no-ops while the meta-tronome proxy owns rate limiting.

    The proxy rate-limits each service it fronts, so a caller routing through
    it should not also apply a local limiter. When the proxy is not
    configured this delegates to the wrapped limiter unchanged (full
    behaviour preserved).
    """

    def __init__(self, inner):
        self._inner = inner

    def acquire(self, host):
        if not enabled():
            self._inner.acquire(host)

    def record_request(self, host):
        if not enabled():
            self._inner.record_request(host)

    def record_backoff(self, host, seconds):
        if not enabled():
            self._inner.record_backoff(host, seconds)