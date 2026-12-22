"""Bounded authenticated-by-HTTPS (no credentials) public data downloads.

Each redirect target is validated before the next request. In particular,
checking only the final response URL would already have contacted an unsafe
location. Conditional validators belong to one representation, not a data
value; a caller must retain the matching source to accept a 304.
"""

from __future__ import annotations

import asyncio
from collections.abc import Set
from dataclasses import dataclass
from hashlib import sha256
from urllib.parse import urljoin, urlsplit

import httpx

from icerx_renewable import __version__

ALLOWED_HOSTS: dict[str, set[str]] = {
    "us_eia_mer": {"www.eia.gov"},
    "us_eia_v2": {"api.eia.gov"},
    "ember_global": {"storage.googleapis.com", "ember-energy.org", "files.ember-energy.org"},
    "nrel_atb": {"oedi-data-lake.s3.amazonaws.com", "atb.nrel.gov"},
}
_REDIRECTS = frozenset({301, 302, 303, 307, 308})
_RETRYABLE_STATUSES = frozenset({408, 429, 500, 502, 503, 504})


def assert_safe_https_url(url: str, allowed_hosts: Set[str]) -> None:
    """Require an exact allowlisted host and ordinary HTTPS transport."""
    if not url or any(ch.isspace() or ord(ch) < 32 or ch == "\\" for ch in url):
        raise ValueError("Refusing an ambiguous or malformed URL")
    parsed = urlsplit(url)
    if parsed.scheme.lower() != "https":
        raise ValueError("Refusing non-HTTPS URL or protocol downgrade")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Refusing URL with embedded credentials")
    if not parsed.hostname or parsed.hostname.lower() not in {h.lower() for h in allowed_hosts}:
        raise ValueError("Refusing unexpected source or redirect host")
    if parsed.port not in (None, 443):
        raise ValueError("Refusing nonstandard HTTPS port")
    if parsed.fragment:
        raise ValueError("Refusing URL with fragment")


@dataclass(frozen=True)
class FetchResult:
    not_modified: bool
    payload: bytes | None
    final_url: str
    last_modified: str | None
    etag: str | None
    sha256: str | None


def _safe_validator(value: str | None) -> str | None:
    # Do not reflect arbitrary cache metadata into HTTP request headers.
    if value and len(value) <= 2048 and all(32 <= ord(char) <= 126 for char in value):
        return value
    return None


class AsyncHTTPClient:
    """Conditional, bounded reads with a finite redirect and retry budget."""

    def __init__(
        self,
        *,
        allowed_hosts: Set[str],
        max_bytes: int = 16 * 1024 * 1024,
        max_redirects: int = 4,
        attempts: int = 3,
        backoff_seconds: float = 0.25,
        request_timeout: float = 12.0,
        total_timeout: float = 45.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not 1 <= max_bytes <= 64 * 1024 * 1024:
            raise ValueError("max_bytes outside supported bounds")
        if not 0 <= max_redirects <= 10 or not 1 <= attempts <= 5:
            raise ValueError("redirect/retry budget outside supported bounds")
        if not 0 <= backoff_seconds <= 10 or not 0 < request_timeout <= total_timeout <= 120:
            raise ValueError("invalid HTTP time budget")
        self.allowed_hosts = frozenset(allowed_hosts)
        self.max_bytes = max_bytes
        self.max_redirects = max_redirects
        self.attempts = attempts
        self.backoff_seconds = backoff_seconds
        self.request_timeout = request_timeout
        self.total_timeout = total_timeout
        self.transport = transport

    async def fetch(
        self,
        url: str,
        *,
        if_modified_since: str | None = None,
        etag: str | None = None,
    ) -> FetchResult:
        assert_safe_https_url(url, self.allowed_hosts)
        headers: dict[str, str] = {
            "User-Agent": f"icerx-renewables-research/{__version__}",
            "Accept-Encoding": "identity",
        }
        if value := _safe_validator(if_modified_since):
            headers["If-Modified-Since"] = value
        if value := _safe_validator(etag):
            headers["If-None-Match"] = value
        conditional = "If-Modified-Since" in headers or "If-None-Match" in headers
        async with asyncio.timeout(self.total_timeout):
            async with httpx.AsyncClient(
                timeout=self.request_timeout,
                transport=self.transport,
                follow_redirects=False,
            ) as client:
                for attempt in range(self.attempts):
                    try:
                        return await self._fetch_once(client, url, headers, conditional)
                    except httpx.HTTPStatusError as error:
                        if error.response.status_code not in _RETRYABLE_STATUSES:
                            raise
                        if attempt + 1 == self.attempts:
                            raise
                    except httpx.TransportError:
                        if attempt + 1 == self.attempts:
                            raise
                    await asyncio.sleep(self.backoff_seconds * 2**attempt)
        raise RuntimeError("unreachable retry state")

    async def _fetch_once(
        self, client: httpx.AsyncClient, url: str, headers: dict[str, str], conditional: bool
    ) -> FetchResult:
        target = url
        visited: set[str] = set()
        request_headers = headers.copy()
        for _ in range(self.max_redirects + 1):
            assert_safe_https_url(target, self.allowed_hosts)
            if target in visited:
                raise ValueError("Redirect loop")
            visited.add(target)
            # A different redirect URI is a different cache key. Since this
            # client does not persist the validator's final URL, fail closed:
            # fetch the redirected representation rather than assume its 304
            # applies to the prior canonical source.
            if target != url:
                request_headers.pop("If-Modified-Since", None)
                request_headers.pop("If-None-Match", None)
            async with client.stream(
                "GET",
                target,
                headers=request_headers,
                follow_redirects=False,
            ) as response:
                status = response.status_code
                if status in _REDIRECTS:
                    location = response.headers.get("location")
                    if not location:
                        raise ValueError("Redirect without Location")
                    if any(ch.isspace() or ord(ch) < 32 or ch == "\\" for ch in location):
                        raise ValueError("Ambiguous redirect Location")
                    target = urljoin(target, location)
                    # Validate before attempting this destination, even at
                    # the final allowed redirect.
                    assert_safe_https_url(target, self.allowed_hosts)
                    continue
                last_modified = _safe_validator(response.headers.get("last-modified"))
                etag = _safe_validator(response.headers.get("etag"))
                if status == 304:
                    if not conditional or not {"If-Modified-Since", "If-None-Match"}.intersection(
                        request_headers
                    ):
                        raise ValueError("Unsolicited 304 without matching conditional request")
                    return FetchResult(True, None, target, last_modified, etag, None)
                response.raise_for_status()
                if status != 200:
                    raise ValueError("Expected complete 200 representation")
                if response.headers.get("content-encoding", "identity").lower() != "identity":
                    raise ValueError("Unexpected compressed source representation")
                content_length = response.headers.get("content-length")
                if content_length is not None:
                    try:
                        declared = int(content_length)
                    except ValueError as error:
                        raise ValueError("Invalid Content-Length") from error
                    if not 0 <= declared <= self.max_bytes:
                        raise ValueError("Response exceeds input size limit")
                payload = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=65536):
                    if len(payload) + len(chunk) > self.max_bytes:
                        raise ValueError("Response exceeds input size limit")
                    payload.extend(chunk)
                if not payload:
                    raise ValueError("Empty source response")
                data = bytes(payload)
                return FetchResult(False, data, target, last_modified, etag, sha256(data).hexdigest())
        raise ValueError("Too many redirects")
