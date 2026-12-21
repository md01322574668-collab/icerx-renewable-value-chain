"""Regenerate the bundled reference from an explicitly dated EIA CSV pair."""
from argparse import ArgumentParser
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from renewable_domain import analyze
from renewable_eia import CAP_URL, GEN_URL, LIMIT
from renewable_reference import Reference


def read_source(path):
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if not 0 < len(raw) <= LIMIT:
        raise ValueError("Expected a non-empty source CSV at most 8 MiB")
    return raw


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--generation", type=Path, required=True)
    parser.add_argument("--capacity", type=Path, required=True)
    parser.add_argument("--acquired-utc", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        acquired = datetime.fromisoformat(args.acquired_utc)
        if acquired.tzinfo is None or acquired.utcoffset() != timezone.utc.utcoffset(acquired):
            raise ValueError("Acquisition time must explicitly use UTC")
        acquired = acquired.isoformat().replace("+00:00", "Z")
        rows = [read_source(args.generation), read_source(args.capacity)]
        def info(url, raw):
            return {"url":url, "sha256":sha256(raw).hexdigest(), "bytes":len(raw)}
        def source(url):
            return {"mode":"live download", "source_url":url, "downloaded_utc":acquired}
        payload = {
            "acquired_utc":acquired,
            "generation_input":info(GEN_URL, rows[0]),
            "capacity_input":info(CAP_URL, rows[1]),
            "dataset":{
                "sources":{"generation":source(GEN_URL),"capacity":source(CAP_URL)},
                "observations":analyze(*rows, years=20),
            },
        }
        Reference.model_validate(payload)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, allow_nan=False)
            stream.write("\n")
    except (OSError, ValueError, ArithmeticError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
