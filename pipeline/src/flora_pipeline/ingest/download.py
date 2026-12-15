"""Download datasets listed in sources.yaml, accepting only the exact bytes we pinned."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx
import yaml

from flora_pipeline.db import REPO_ROOT

MANIFEST = REPO_ROOT / "pipeline" / "sources.yaml"
RAW_DIR = REPO_ROOT / "data" / "raw"


class ChecksumError(RuntimeError):
    """The file's bytes are not the ones we reviewed."""


@dataclass(frozen=True)
class SourceFile:
    name: str
    url: str
    sha256: str


@dataclass(frozen=True)
class Source:
    key: str
    title: str
    publisher: str
    url: str
    version: str
    license: str
    license_url: str | None
    citation: str
    notes: str | None
    files: tuple[SourceFile, ...]


def load_manifest(path: Path = MANIFEST) -> dict[str, Source]:
    entries = yaml.safe_load(path.read_text())
    return {
        e["key"]: Source(**{**e, "files": tuple(SourceFile(**f) for f in e["files"])})
        for e in entries
    }


def sha256_of(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verify(path: Path, file: SourceFile) -> None:
    actual = sha256_of(path)
    if actual != file.sha256:
        raise ChecksumError(
            f"{path} does not match sources.yaml.\n  expected {file.sha256}\n  actual   {actual}\n"
            "If the publisher released a new version, review it before updating the manifest. "
            "Otherwise delete the file and download it again."
        )


def fetch(file: SourceFile, directory: Path, client: httpx.Client) -> Path:
    """Return a verified local copy, downloading it only if it isn't there yet."""
    target = directory / file.name
    if target.exists():
        verify(target, file)
        return target
    directory.mkdir(parents=True, exist_ok=True)
    # Download under a temporary name, so an interrupted or altered download never
    # looks like a good file.
    partial = target.with_name(target.name + ".part")
    with client.stream("GET", file.url) as response:
        response.raise_for_status()
        with partial.open("wb") as out:
            for chunk in response.iter_bytes():
                out.write(chunk)
    verify(partial, file)
    partial.rename(target)
    return target


def fetch_source(source: Source, raw_dir: Path = RAW_DIR) -> tuple[list[Path], datetime]:
    """Fetch all files of a source. Also returns when the newest one was retrieved."""
    with httpx.Client(follow_redirects=True, timeout=60) as client:
        paths = [fetch(f, raw_dir / source.key, client) for f in source.files]
    retrieved_at = datetime.fromtimestamp(max(p.stat().st_mtime for p in paths), UTC)
    return paths, retrieved_at
