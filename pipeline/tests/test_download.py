"""Download and checksum behaviour. No network: httpx is given a fake transport."""

import hashlib

import httpx
import pytest

from flora_pipeline.ingest.download import ChecksumError, SourceFile, fetch, load_manifest

GOOD = b"the bytes we reviewed"
FILE = SourceFile("data.zip", "https://example.org/data.zip", hashlib.sha256(GOOD).hexdigest())


def client_returning(body: bytes) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, content=body)))


def client_that_must_not_be_used() -> httpx.Client:
    def fail(request):
        raise AssertionError(f"unexpected download of {request.url}")

    return httpx.Client(transport=httpx.MockTransport(fail))


def test_downloads_and_verifies(tmp_path):
    path = fetch(FILE, tmp_path / "new", client_returning(GOOD))
    assert path.read_bytes() == GOOD


def test_existing_file_is_not_downloaded_again(tmp_path):
    (tmp_path / FILE.name).write_bytes(GOOD)
    fetch(FILE, tmp_path, client_that_must_not_be_used())


def test_tampered_local_file_is_refused(tmp_path):
    (tmp_path / FILE.name).write_bytes(GOOD + b"!")
    with pytest.raises(ChecksumError):
        fetch(FILE, tmp_path, client_that_must_not_be_used())


def test_changed_upstream_file_is_refused_and_not_kept(tmp_path):
    with pytest.raises(ChecksumError):
        fetch(FILE, tmp_path, client_returning(b"a silent new version"))
    assert not (tmp_path / FILE.name).exists()


def test_manifest_is_complete():
    for source in load_manifest().values():
        assert source.license and source.citation and source.version
        assert source.files
        assert all(len(f.sha256) == 64 for f in source.files)
