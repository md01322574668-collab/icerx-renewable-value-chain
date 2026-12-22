import csv
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from renewable_value_chain import analyze

ROOT = Path(__file__).resolve().parent
HEADER = b"MSN,YYYYMM,Value,Unit\n"


def synthetic(unit, vals):
    return HEADER + "".join(f"{code},{stamp},{amount},{unit}\n" for code, stamp, amount in vals).encode()


GEN = synthetic(
    "Million Kilowatthours",
    [
        ("WYETPUS", "202413", 100000),
        ("SOETPUS", "202413", 120000),
        ("ELETPUS", "202413", 700000),
        ("WYETPUS", "202513", 125000),
        ("SOETPUS", "202513", 180000),
        ("ELETPUS", "202513", 1000000),
        ("WYETPUS", "202601", 10000),
    ],
)
CAP = synthetic(
    "Million Kilowatts",
    [
        ("WYGBPUS", "202413", 40),
        ("SOGBPUS", "202413", 35),
        ("WYGBPUS", "202513", 50),
        ("SOGBPUS", "202513", 55),
        ("SOGBPUS", "202601", 56),
    ],
)


class RenewableTest(unittest.TestCase):
    def test_units_change_share(self):
        r = analyze(GEN, CAP, selected=2025)[0]
        self.assertEqual(r["wind"]["net_summer_capacity_gw"], 50)
        self.assertEqual(r["wind"]["generation_twh"], 125)
        self.assertEqual(r["solar"]["net_summer_capacity_change_gw"], 20)
        self.assertEqual(r["solar"]["generation_yoy_change_pct"], 50)
        self.assertEqual(r["wind_and_solar_generation_share_pct"], 30.5)

    def test_excludes_monthly_records(self):
        self.assertEqual([r["year"] for r in analyze(GEN, CAP)], [2024, 2025])
        with self.assertRaisesRegex(ValueError, "latest available: 2025"):
            analyze(GEN, CAP, selected=2026)

    def test_rejects_bad_schema(self):
        with self.assertRaisesRegex(ValueError, "CSV missing"):
            analyze(b"<html>", CAP)

    def test_rejects_mismatched_units(self):
        with self.assertRaisesRegex(ValueError, "Unexpected EIA unit"):
            analyze(GEN, CAP.replace(b"Million Kilowatts", b"Megawatts"))

    def test_rejects_double_counting(self):
        with self.assertRaisesRegex(ValueError, "Duplicate annual record"):
            analyze(GEN + GEN.split(b"\n")[1] + b"\n", CAP)

    def test_command_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            g, c = (Path(directory) / n for n in ("generation.csv", "capacity.csv"))
            g.write_bytes(GEN)
            c.write_bytes(CAP)
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "renewable_value_chain",
                    "--year",
                    "2025",
                    "--generation-snapshot",
                    str(g),
                    "--capacity-snapshot",
                    str(c),
                    "--json",
                ],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            )
        data = json.loads(proc.stdout)
        self.assertEqual(data["observations"][0]["year"], 2025)
        self.assertEqual(data["sources"]["capacity"]["mode"], "local snapshot")

    def test_command_comparison_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            g, c = (Path(directory) / n for n in ("generation.csv", "capacity.csv"))
            g.write_bytes(GEN.replace(b"202413,120000", b"202413,0"))
            c.write_bytes(CAP)
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "renewable_value_chain",
                    "--compare",
                    "2024",
                    "2025",
                    "--generation-snapshot",
                    str(g),
                    "--capacity-snapshot",
                    str(c),
                    "--csv",
                ],
                cwd=ROOT,
                check=True,
                capture_output=True,
                text=True,
            )
        [row] = csv.DictReader(io.StringIO(proc.stdout))
        self.assertEqual((row["from_year"], row["to_year"]), ("2024", "2025"))
        self.assertEqual(float(row["solar_generation_change_twh"]), 180)
        self.assertEqual(row["solar_generation_change_pct"], "")
        self.assertEqual(float(row["wind_net_summer_capacity_change_gw"]), 10)
        self.assertEqual(row["data_status"], "snapshot")
        self.assertIn("T07.02A", row["eia_generation_source"])
        self.assertIn("T07.07A", row["eia_capacity_source"])
        self.assertNotIn(directory, proc.stdout)
