from __future__ import annotations

import hashlib
import json
from pathlib import Path

import httpx
import pytest

from mtl_parking.loader.download import download_all, read_manifest
from mtl_parking.loader.sources import SOURCES_BY_KEY

RPA = SOURCES_BY_KEY["rpa_code"]
FILE_URL = "https://storage.example/rpa.csv"
BODY = b"PANNEAU_ID_RPA,DESCRIPTION_RPA,CODE_RPA\n1,x,A-B\n"


def _portal(calls: list[str], fail_first: int = 0) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if request.url.path.endswith("/package_show"):
            resources = [
                {"id": RPA.resource_id, "url": FILE_URL, "last_modified": "2020-07-27T19:36:12"}
            ]
            return httpx.Response(200, json={"success": True, "result": {"resources": resources}})
        if str(request.url) == FILE_URL:
            if len([c for c in calls if c == FILE_URL]) <= fail_first:
                return httpx.Response(403)
            return httpx.Response(200, content=BODY)
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def test_downloads_resolve_through_ckan_and_write_a_manifest(tmp_path: Path) -> None:
    calls: list[str] = []
    with httpx.Client(transport=_portal(calls)) as client:
        done = download_all(tmp_path, (RPA,), client=client, pause_s=0)
    assert (tmp_path / RPA.path).read_bytes() == BODY
    assert not list(tmp_path.glob("*.part"))
    assert done[0].sha256 == hashlib.sha256(BODY).hexdigest()
    manifest = read_manifest(tmp_path)
    assert manifest["rpa_code"].portal_last_modified == "2020-07-27T19:36:12"
    assert json.loads((tmp_path / "manifest.json").read_text())["files"][0]["bytes"] == len(BODY)


def _no_sleep(_seconds: float) -> None:
    return None


def test_a_403_is_retried(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("mtl_parking.loader.download.time.sleep", _no_sleep)
    calls: list[str] = []
    with httpx.Client(transport=_portal(calls, fail_first=1)) as client:
        download_all(tmp_path, (RPA,), client=client, pause_s=0)
    assert calls.count(FILE_URL) == 2
    assert (tmp_path / RPA.path).read_bytes() == BODY
