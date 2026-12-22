"""Read-only weekly check: download official sources, validate, report changes.

The published reference is never rewritten. Candidate data require a separate
review of scope, license, normalized values and regenerated browser assets.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from icerx_renewable.adapters.ember import (
    LICENSE,
    SOURCE_URL,
    make_reference,
)
from icerx_renewable.adapters.ember import reference as ember_reference
from icerx_renewable.adapters.http_client import ALLOWED_HOSTS, AsyncHTTPClient
from renewable_domain import analyze
from renewable_eia import CAP_URL, GEN_URL
from renewable_reference import Reference
from renewable_reference import reference as eia_reference


async def download(url: str, hosts: set[str], limit: int) -> bytes:
    client = AsyncHTTPClient(allowed_hosts=hosts, max_bytes=limit, total_timeout=90)
    result = await client.fetch(url)
    if result.not_modified or result.payload is None:
        raise ValueError("Expected complete bounded source bytes")
    return result.payload


async def eia(acquired: datetime, candidate_dir: Path | None = None) -> dict[str, Any]:
    generation, capacity = await asyncio.gather(
        download(GEN_URL, ALLOWED_HOSTS["us_eia_mer"], 8 * 1024 * 1024),
        download(CAP_URL, ALLOWED_HOSTS["us_eia_mer"], 8 * 1024 * 1024),
    )

    def meta(url: str, payload: bytes) -> dict[str, Any]:
        return {"url": url, "sha256": sha256(payload).hexdigest(), "bytes": len(payload)}

    def source(url: str) -> dict[str, Any]:
        return {"mode": "live download", "source_url": url, "downloaded_utc": acquired}

    candidate = Reference.model_validate(
        {
            "acquired_utc": acquired,
            "generation_input": meta(GEN_URL, generation),
            "capacity_input": meta(CAP_URL, capacity),
            "dataset": {
                "sources": {"generation": source(GEN_URL), "capacity": source(CAP_URL)},
                "observations": analyze(generation, capacity, years=20),
            },
        }
    )
    old = eia_reference()
    before = [row.model_dump(mode="json") for row in old.dataset.observations]
    after = [row.model_dump(mode="json") for row in candidate.dataset.observations]
    if after[-1]["year"] < before[-1]["year"] or len(after) < len(before):
        raise ValueError("EIA observation coverage regressed")
    if candidate_dir is not None and before != after:
        (candidate_dir / "eia-reference.json").write_text(
            candidate.model_dump_json(indent=2) + "\n", encoding="utf-8"
        )
    return {
        "status": "validated-change" if before != after else "unchanged-observations",
        "scope": "U.S. utility-scale EIA MER",
        "old_years": [before[0]["year"], before[-1]["year"]],
        "candidate_years": [after[0]["year"], after[-1]["year"]],
        "old_sha256": [old.generation_input.sha256, old.capacity_input.sha256],
        "candidate_sources": [
            candidate.generation_input.model_dump(mode="json"),
            candidate.capacity_input.model_dump(mode="json"),
        ],
    }


async def ember(acquired: datetime, candidate_dir: Path | None = None) -> dict[str, Any]:
    raw = await download(SOURCE_URL, ALLOWED_HOSTS["ember_global"], 32 * 1024 * 1024)
    candidate = make_reference(raw, acquired=acquired, bundled=True)
    old = ember_reference()
    if candidate.source.license_url != LICENSE or old.source.license_url != LICENSE:
        raise ValueError("Unreviewed source license")
    if set(candidate.regions) != set(old.regions):
        raise ValueError("Ember region coverage changed")
    before = {
        code: [row.model_dump(mode="json") for row in region.observations]
        for code, region in old.regions.items()
    }
    after = {
        code: [row.model_dump(mode="json") for row in region.observations]
        for code, region in candidate.regions.items()
    }
    if any(
        after[code][-1]["year"] < rows[-1]["year"] or len(after[code]) < len(rows)
        for code, rows in before.items()
    ):
        raise ValueError("Ember observation coverage regressed")
    if candidate_dir is not None and before != after:
        (candidate_dir / "ember-reference.json").write_text(
            candidate.model_dump_json(indent=2) + "\n", encoding="utf-8"
        )
    return {
        "status": "validated-change" if before != after else "unchanged-observations",
        "scope": "Ember selected area-wide aggregates; source license CC BY 4.0",
        "regions": len(after),
        "old_sha256": old.source.sha256,
        "candidate_source": candidate.source.model_dump(mode="json"),
    }


async def run(output: Path, candidate_dir: Path | None = None) -> bool:
    time = datetime.now(UTC)
    if candidate_dir is not None:
        candidate_dir.mkdir(parents=True, exist_ok=False)
    results = await asyncio.gather(
        eia(time, candidate_dir), ember(time, candidate_dir), return_exceptions=True
    )
    report: dict[str, Any] = {
        "checked_utc": time.isoformat(),
        "sources": {},
        "publication": "No data published; candidate metadata and optional normalized review artifacts only.",
    }
    okay = True
    for name, result in zip(("eia_mer", "ember"), results, strict=True):
        if isinstance(result, BaseException):
            okay = False
            report["sources"][name] = {
                "status": "unavailable-or-invalid",
                "error_type": type(result).__name__,
            }
        else:
            report["sources"][name] = result
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    return okay


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--candidate-dir", type=Path, help="new directory for validated normalized changes; no Git writes"
    )
    args = parser.parse_args()
    if not asyncio.run(run(args.output, args.candidate_dir)):
        raise SystemExit("One or more sources could not be validated. No publication.")


if __name__ == "__main__":
    main()
