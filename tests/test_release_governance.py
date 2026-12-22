"""Version and artifact safety tests, without contacting GitHub."""

import importlib.util
import tomllib
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "renewable_release_checks", Path(__file__).resolve().parents[1] / "scripts" / "release_checks.py"
)
assert SPEC and SPEC.loader
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)


@pytest.mark.parametrize("tag", ["3.0.0", "v3.0", "v03.0.0", "v3.0.0-rc1", "refs/tags/v3.0.0"])
def test_rejects_nonstable_tags(tag):
    with pytest.raises(ValueError):
        release.version(tag)


def test_exact_release_version_has_notes():
    project = tomllib.loads((Path(__file__).resolve().parents[1] / "pyproject.toml").read_text("utf-8"))[
        "project"
    ]
    current = project["version"]
    notes = release.validate("v" + current)
    assert notes.strip()
    major, minor, patch = current.split(".")
    with pytest.raises(ValueError, match="mismatch"):
        release.validate(f"v{major}.{minor}.{int(patch) + 1}")


@pytest.mark.parametrize(
    "name", ["../secret", "a/../../b", "/absolute", "a/.env", "a/key.pem", "a/node_modules/b"]
)
def test_archive_member_path_rules(name):
    with pytest.raises(ValueError):
        release.safe_names([name])


def test_archive_duplicate_and_valid_data_names():
    with pytest.raises(ValueError, match="Duplicate"):
        release.safe_names(["data.json", "data.json"])
    release.safe_names(["pkg/README.md", "pkg/data/reference.json"])
