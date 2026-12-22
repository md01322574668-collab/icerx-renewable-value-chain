"""Fail-closed version and artifact checks. Release preparation only."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tarfile
import tomllib
from email.parser import BytesParser
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
REPO = "md01322574668-collab/icerx-renewable-value-chain"
PACKAGE = "renewable-value-chain"


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def version(tag: str) -> str:
    require(
        re.fullmatch(r"v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)", tag) is not None,
        "Require stable vMAJOR.MINOR.PATCH tag",
    )
    return tag[1:]


def validate(tag: str) -> str:
    v = version(tag)
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    require(project["name"] == PACKAGE and project["version"] == v, "Tag/package mismatch")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    segments = re.split(r"(?m)^## ", changelog)
    selected = [x for x in segments[1:] if x.partition("\n")[0].strip() == v]
    require(len(selected) == 1 and bool(selected[0].partition("\n")[2].strip()), "Missing version notes")
    return selected[0].partition("\n")[2].strip() + "\n"


def assets(tag: str) -> tuple[str, str]:
    v = version(tag)
    return f"renewable_value_chain-{v}-py3-none-any.whl", f"renewable_value_chain-{v}.tar.gz"


def sha(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def safe_names(names: list[str]) -> None:
    require(len(names) == len(set(names)), "Duplicate archive entry")
    for name in names:
        path = PurePosixPath(name)
        require(
            bool(path.parts)
            and not path.is_absolute()
            and ".." not in path.parts
            and "\\" not in name
            and "\0" not in name
            and ":" not in path.parts[0],
            "Unsafe archive member",
        )
        require(
            not any(
                p in {".git", ".aws", ".codex", ".venv", "node_modules"}
                or p == ".env"
                or (p.startswith(".env.") and p != ".env.example")
                for p in path.parts
            )
            and path.suffix.lower() not in {".sqlite", ".sqlite3", ".db", ".pem", ".key", ".pfx", ".p12"},
            "Potential private state/credential in distribution",
        )


def metadata(data: bytes, tag: str) -> None:
    parsed = BytesParser().parsebytes(data)
    require(parsed["Name"] == PACKAGE and parsed["Version"] == version(tag), "Invalid artifact metadata")


def verify_archive(tag: str, directory: Path) -> None:
    wheel, source = assets(tag)
    with ZipFile(directory / wheel) as archive:
        names = archive.namelist()
        safe_names(names)
        require(archive.testzip() is None, "Wheel integrity failure")
        meta = [name for name in names if name.endswith(".dist-info/METADATA")]
        require(len(meta) == 1, "Wheel metadata missing")
        metadata(archive.read(meta[0]), tag)
        for required in (
            "icerx_renewable/__init__.py",
            "icerx_renewable/assets/web_dist/index.html",
            "icerx_renewable/assets/ember-reference.json",
            "icerx_renewable/assets/atb-reference.json",
            "icerx_renewable/assets/pipeline-reference.json",
            "renewable_assets/eia-reference.json",
        ):
            require(required in names, f"Wheel missing {required}")
    with tarfile.open(directory / source, "r:gz") as archive:
        names = archive.getnames()
        safe_names(names)
        require(all(m.isfile() or m.isdir() for m in archive.getmembers()), "Unsafe source member")
        meta = [name for name in names if len(PurePosixPath(name).parts) == 2 and name.endswith("/PKG-INFO")]
        require(len(meta) == 1, "Source distribution metadata missing")
        handle = archive.extractfile(meta[0])
        require(handle is not None, "Source metadata not readable")
        assert handle is not None
        with handle:
            metadata(handle.read(), tag)


def checksum(tag: str, directory: Path) -> str:
    return "".join(f"{sha(directory / name)}  {name}\n" for name in sorted(assets(tag)))


def seal(tag: str, directory: Path) -> None:
    notes = validate(tag)
    require({p.name for p in directory.iterdir()} == set(assets(tag)), "Unexpected release outputs")
    verify_archive(tag, directory)
    (directory / "SHA256SUMS").write_text(checksum(tag, directory), encoding="utf-8", newline="\n")
    (directory / "RELEASE_NOTES.md").write_text(notes, encoding="utf-8", newline="\n")


def verify(tag: str, directory: Path) -> None:
    notes = validate(tag)
    require(
        {p.name for p in directory.iterdir()} == {*assets(tag), "SHA256SUMS", "RELEASE_NOTES.md"},
        "Unexpected transferred files",
    )
    require((directory / "SHA256SUMS").read_bytes() == checksum(tag, directory).encode(), "Checksum mismatch")
    require((directory / "RELEASE_NOTES.md").read_bytes() == notes.encode(), "Notes mismatch")
    verify_archive(tag, directory)


def github(path: str, token: str) -> dict[str, Any]:
    request = Request(
        f"https://api.github.com/repos/{REPO}/{path}",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urlopen(request, timeout=30) as response:
        value = json.load(response)
    if not isinstance(value, dict):
        raise ValueError("GitHub response must be an object")
    return value


def remote(tag: str, commit: str, expect_release: bool = False) -> None:
    version(tag)
    require(re.fullmatch("[0-9a-f]{40}", commit) is not None, "Expected complete Git commit")
    require(os.environ.get("GITHUB_REPOSITORY") == REPO, "Unexpected repository")
    token = os.environ.get("GH_TOKEN", "")
    require(bool(token), "GitHub token required for tag validation")
    target = github(f"git/ref/tags/{tag}", token)["object"]
    for _ in range(5):
        if target["type"] == "commit":
            break
        require(
            target["type"] == "tag" and re.fullmatch("[0-9a-f]{40}", target["sha"]) is not None,
            "Unexpected tag target",
        )
        target = github(f"git/tags/{target['sha']}", token)["object"]
    require(target["type"] == "commit" and target["sha"] == commit, "Tag differs from verified commit")
    try:
        publication = github(f"releases/tags/{tag}", token)
    except HTTPError as exc:
        if exc.code == 404 and not expect_release:
            return
        raise
    require(expect_release, "Release exists; do not overwrite")
    require(
        publication["tag_name"] == tag and not publication["draft"] and not publication["prerelease"],
        "Expected a stable release",
    )
    require(
        {a["name"] for a in publication["assets"]} == {*assets(tag), "SHA256SUMS"},
        "Published asset set differs",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("validate", "seal", "verify", "remote"):
        cmd = sub.add_parser(command)
        cmd.add_argument("--tag", required=True)
        if command in ("seal", "verify"):
            cmd.add_argument("--directory", type=Path, required=True)
        if command == "remote":
            cmd.add_argument("--commit", required=True)
            cmd.add_argument("--expect-release", action="store_true")
    args = parser.parse_args()
    if args.command == "validate":
        validate(args.tag)
    elif args.command == "seal":
        seal(args.tag, args.directory)
    elif args.command == "verify":
        verify(args.tag, args.directory)
    else:
        remote(args.tag, args.commit, args.expect_release)
    print(f"{args.command}: {args.tag} passed")


if __name__ == "__main__":
    main()
