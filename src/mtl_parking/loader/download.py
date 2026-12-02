"""Download step: resolve each resource on the CKAN portal, fetch it, record a manifest.

Files are written to ``<name>.part`` and renamed only once complete, so an interrupted download
never leaves a half file where a good one was. Requests are sequential with a short pause: the
portal answered 403 to four parallel downloads during exploration (2026-12-02).
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import httpx

from mtl_parking import __version__
from mtl_parking.loader.sources import CKAN_API, SOURCES, Source

log = logging.getLogger(__name__)

USER_AGENT = f"mtl-parking-loader/{__version__} (+https://github.com/Mathuverse/mtl-parking)"
MANIFEST = "manifest.json"
RETRY_STATUSES = frozenset({403, 429, 500, 502, 503, 504})


@dataclass(frozen=True, slots=True)
class Downloaded:
    key: str
    path: str
    url: str
    portal_last_modified: str | None  # the portal's own timestamp for the resource
    downloaded_at: str
    bytes: int
    sha256: str


def _get_with_retry(client: httpx.Client, url: str, attempts: int = 4) -> httpx.Response:
    delay = 2.0
    for attempt in range(1, attempts + 1):
        response = client.get(url)
        if response.status_code not in RETRY_STATUSES or attempt == attempts:
            response.raise_for_status()
            return response
        log.warning("GET %s -> %s, retry %d in %.0fs", url, response.status_code, attempt, delay)
        time.sleep(delay)
        delay *= 2
    raise AssertionError("unreachable")


def resolve(client: httpx.Client, package: str) -> dict[str, dict[str, Any]]:
    """Return the package's resources by id, from the CKAN API."""
    response = _get_with_retry(client, f"{CKAN_API}/package_show?id={package}")
    body = cast("dict[str, Any]", response.json())
    if not body.get("success"):
        raise RuntimeError(f"CKAN package_show failed for {package}")
    resources = cast("list[dict[str, Any]]", body["result"]["resources"])
    return {r["id"]: r for r in resources}


def _fetch(client: httpx.Client, url: str, dest: Path, attempts: int = 4) -> tuple[int, str]:
    part = dest.with_name(dest.name + ".part")
    delay = 2.0
    for attempt in range(1, attempts + 1):
        digest = hashlib.sha256()
        size = 0
        with client.stream("GET", url) as response:
            if response.status_code in RETRY_STATUSES and attempt < attempts:
                log.warning("GET %s -> %s, retry %d", url, response.status_code, attempt)
                time.sleep(delay)
                delay *= 2
                continue
            response.raise_for_status()
            with part.open("wb") as out:
                for chunk in response.iter_bytes(1 << 16):
                    out.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
        part.replace(dest)
        return size, digest.hexdigest()
    raise RuntimeError(f"giving up on {url}")


def download_all(
    raw_dir: Path,
    sources: tuple[Source, ...] = SOURCES,
    client: httpx.Client | None = None,
    pause_s: float = 1.0,
) -> list[Downloaded]:
    """Download every source into ``raw_dir`` and write ``raw_dir/manifest.json``."""
    own_client = client is None
    http = client or httpx.Client(
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
        timeout=httpx.Timeout(30.0, read=120.0),
    )
    results: list[Downloaded] = []
    try:
        packages: dict[str, dict[str, dict[str, Any]]] = {}
        for source in sources:
            if source.package not in packages:
                packages[source.package] = resolve(http, source.package)
            resource = packages[source.package].get(source.resource_id)
            if resource is None:
                raise RuntimeError(
                    f"{source.key}: resource {source.resource_id} is gone from {source.package}; "
                    "check the portal and update loader/sources.py"
                )
            url = cast("str", resource["url"])
            dest = raw_dir / source.path
            dest.parent.mkdir(parents=True, exist_ok=True)
            log.info("downloading %s <- %s", source.path, url)
            size, sha = _fetch(http, url, dest)
            results.append(
                Downloaded(
                    key=source.key,
                    path=source.path,
                    url=url,
                    portal_last_modified=resource.get("last_modified") or resource.get("created"),
                    downloaded_at=datetime.now(UTC).isoformat(timespec="seconds"),
                    bytes=size,
                    sha256=sha,
                )
            )
            time.sleep(pause_s)
    finally:
        if own_client:
            http.close()
    write_manifest(raw_dir, results)
    return results


def write_manifest(raw_dir: Path, files: list[Downloaded]) -> None:
    payload = {"files": [asdict(f) for f in files]}
    (raw_dir / MANIFEST).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def read_manifest(raw_dir: Path) -> dict[str, Downloaded]:
    path = raw_dir / MANIFEST
    if not path.exists():
        return {}
    payload = cast("dict[str, list[dict[str, Any]]]", json.loads(path.read_text()))
    return {f["key"]: Downloaded(**f) for f in payload["files"]}
