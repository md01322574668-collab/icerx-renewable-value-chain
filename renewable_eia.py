from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from renewable_domain import Dataset, analyze

GEN_URL = "https://www.eia.gov/totalenergy/data/browser/csv.php?tbl=T07.02A"
CAP_URL = "https://www.eia.gov/totalenergy/data/browser/csv.php?tbl=T07.07A"
LIMIT = 8 * 1024 * 1024


def fetch(url, path=None):
    if path:
        with Path(path).open("rb") as stream:
            data = stream.read(LIMIT + 1)
        meta = {"mode":"local snapshot", "expected_source_url":url}
    else:
        request = Request(url, headers={"User-Agent":"icerx-renewables-research/1.0"})
        with urlopen(request, timeout=25) as stream:
            data = stream.read(LIMIT + 1)
            if stream.url.split("/")[2] != "www.eia.gov":
                raise ValueError("Unexpected EIA redirect host")
            meta = {"mode":"live download", "source_url":stream.url,
                    "last_modified":stream.headers.get("Last-Modified"),
                    "downloaded_utc":datetime.now(timezone.utc).isoformat()}
    if not data or len(data)>LIMIT:
        raise ValueError("EIA response is empty or exceeds the 8 MiB input limit")
    return data,meta




class EIAProvider:
    """Fetch both public aggregate tables, validate as a pair, archive no upstream CSV."""

    def load(self, generation_path=None, capacity_path=None):
        if bool(generation_path) != bool(capacity_path):
            raise ValueError("Provide both snapshots to avoid mixing archived and live data")
        with ThreadPoolExecutor(max_workers=2) as pool:
            generation=pool.submit(fetch,GEN_URL,generation_path)
            capacity=pool.submit(fetch,CAP_URL,capacity_path)
            gb,gm=generation.result()
            cb,cm=capacity.result()
        return Dataset.model_validate({"sources":{"generation":gm,"capacity":cm},
                                       "observations":analyze(gb,cb,years=80)})
