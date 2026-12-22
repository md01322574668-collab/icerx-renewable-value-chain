"""Explicit BYOK EIA API v2 adapter for annual, nationwide generation only.

The API requires a secret in the HTTPS query and may echo it in the response.
Never log the URL, raw response or exception chain. This adapter deliberately
does not enable redirects, persist response files, or use a shared API key.
"""

from __future__ import annotations

import asyncio
import json
import os
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from urllib.parse import urlencode

from icerx_renewable.domain.models import Observation, SourceArtifact, Technology

from .ember import decimal_or_none
from .http_client import ALLOWED_HOSTS, AsyncHTTPClient

SOURCE_URL = "https://api.eia.gov/v2/electricity/electric-power-operational-data/data/"
MAX_BYTES = 8 * 1024 * 1024
FUELS = {"ALL": "total", "WND": "wind", "SUN": "solar"}
SCOPE = "eia-923-all-sectors"


def parse_response(raw: bytes, *, start: int, end: int) -> tuple[tuple[Observation, ...], bytes]:
    """Fingerprint only canonical data rows, not a credential-bearing echo."""
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("Invalid EIA API v2 response size")
    try:
        doc = json.loads(raw, parse_float=Decimal)
        response = doc["response"]
        data = response["data"]
        if (
            response.get("frequency") != "annual"
            or not isinstance(data, list)
            or int(response["total"]) != len(data)
        ):
            raise ValueError()
    except (ValueError, TypeError, KeyError, UnicodeError, AttributeError):
        raise ValueError("Invalid or paginated EIA API v2 annual response") from None
    rows: dict[int, dict[str, Decimal | None]] = defaultdict(dict)
    for row in data:
        if not isinstance(row, dict):
            raise ValueError("Invalid EIA generation row")
        if (
            row.get("location") != "US"
            or str(row.get("sectorid")) != "99"
            or row.get("fueltypeid") not in FUELS
        ):
            raise ValueError("EIA API v2 returned unexpected dimensions")
        if row.get("generation-units") != "thousand megawatthours":
            raise ValueError("Unexpected EIA API v2 generation units")
        period = row.get("period")
        if not isinstance(period, str) or len(period) != 4 or not period.isascii() or not period.isdigit():
            raise ValueError("Expected annual EIA API v2 period")
        year = int(period)
        if not start <= year <= end:
            raise ValueError("EIA API v2 returned an out-of-range year")
        key = FUELS[row["fueltypeid"]]
        if key in rows[year]:
            raise ValueError("Duplicate EIA API v2 annual series")
        value = row.get("generation")
        if value is not None:
            try:
                parsed = decimal_or_none(str(value))
            except ValueError:
                raise ValueError("Invalid EIA generation value") from None
            rows[year][key] = None if parsed is None else parsed / Decimal(1000)
        else:
            rows[year][key] = None
    result: list[Observation] = []
    for year, metrics in sorted(rows.items()):
        total = metrics.get("total")

        def share(value: Decimal | None) -> Decimal | None:
            return value / total * 100 if value is not None and total is not None and total > 0 else None

        def tech(key: str) -> Technology:
            val = metrics.get(key)
            prev = rows.get(year - 1, {}).get(key)
            return Technology(
                generation_twh=val,
                generation_share_pct=share(val),
                generation_yoy_change_pct=(val / prev - 1) * 100
                if val is not None and prev is not None and prev > 0
                else None,
                generation_change_twh=val - prev if val is not None and prev is not None else None,
            )

        a, b = metrics.get("solar"), metrics.get("wind")
        result.append(
            Observation(
                year=year,
                total_generation_twh=total,
                wind_and_solar_generation_share_pct=share(a + b) if a is not None and b is not None else None,
                solar=tech("solar"),
                wind=tech("wind"),
            )
        )
    if not result or not any(r.total_generation_twh is not None for r in result):
        raise ValueError("No usable EIA API v2 annual data")
    # Canonical parsed records: exclude raw response/request/unknown fields,
    # so the fingerprint cannot expose the user's API key.
    canonical = json.dumps(
        [r.model_dump(mode="json") for r in result], sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()
    return tuple(result), canonical


class EIAV2Provider:
    provider_id = "us_eia_v2"

    async def async_load(
        self, *, start: int = 2001, end: int = 2025, api_key: str | None = None
    ) -> tuple[tuple[Observation, ...], SourceArtifact]:
        if not 2001 <= start <= end <= 2100 or end - start > 99:
            raise ValueError("EIA API v2 annual bounds must be ordered within 2001–2100")
        key = api_key or os.environ.get("ICERX_EIA_API_KEY") or os.environ.get("EIA_API_KEY")
        if not key:
            raise ValueError("Explicit EIA API v2 source requires ICERX_EIA_API_KEY")
        if not isinstance(key, str) or not key.isascii() or not key.isalnum() or len(key) > 128:
            raise ValueError("Invalid EIA API key format")
        params = [
            ("api_key", key),
            ("frequency", "annual"),
            ("data[0]", "generation"),
            ("facets[location][]", "US"),
            ("facets[sectorid][]", "99"),
            *(("facets[fueltypeid][]", fuel) for fuel in FUELS),
            ("start", str(start)),
            ("end", str(end)),
            ("length", "5000"),
        ]
        try:
            result = await AsyncHTTPClient(
                allowed_hosts=ALLOWED_HOSTS["us_eia_v2"],
                max_bytes=MAX_BYTES,
                max_redirects=0,
                attempts=1,
                request_timeout=20,
            ).fetch(SOURCE_URL + "?" + urlencode(params))
            if result.payload is None:
                raise ValueError("Missing representation")
            raw = result.payload
        except Exception:
            raise RuntimeError("EIA API v2 unavailable; verify configured key and service status") from None
        try:
            observations, canonical = parse_response(raw, start=start, end=end)
        except ValueError:
            raise RuntimeError("EIA API v2 response failed annual scope/schema checks") from None
        source = SourceArtifact(
            provider=self.provider_id,
            dataset_id="EIA-923-electric-power-operational-data",
            mode="live",
            source_url=SOURCE_URL,
            sha256=sha256(canonical).hexdigest(),
            bytes=len(canonical),
            retrieved_utc=datetime.now(UTC),
            attribution="U.S. Energy Information Administration, EIA API v2, Form EIA-923",
            note="SHA-256 of canonical normalized observations, not raw API response; EIA may echo user API keys in raw response, which is discarded. Scope is national all sectors in Form EIA-923, with generation only; annual records may be revised.",
        )
        return observations, source

    def load(
        self, *, start: int = 2001, end: int = 2025, api_key: str | None = None
    ) -> tuple[tuple[Observation, ...], SourceArtifact]:
        return asyncio.run(self.async_load(start=start, end=end, api_key=api_key))
