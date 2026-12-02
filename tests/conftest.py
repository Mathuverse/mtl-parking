from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from testcontainers.community.postgres import PostgresContainer
from testcontainers.core.image import DockerImage

FIXTURES = Path(__file__).parent / "fixtures" / "raw"
ROOT = Path(__file__).parent.parent


@pytest.fixture
def raw_dir() -> Path:
    return FIXTURES


@pytest.fixture(scope="session")
def postgis_url() -> Iterator[str]:
    """A throwaway Postgres 17 + PostGIS, built from the same Dockerfile as local dev."""
    with (
        DockerImage(path=str(ROOT / "docker" / "postgis"), tag="mtl-parking/postgis:test") as image,
        PostgresContainer(str(image), driver=None) as pg,
    ):
        yield pg.get_connection_url()


@pytest.fixture
def db(postgis_url: str) -> Iterator[psycopg.Connection]:
    """Autocommit connection to a database that starts empty for every test."""
    with psycopg.connect(postgis_url, autocommit=True) as admin:
        admin.execute("DROP DATABASE IF EXISTS t WITH (FORCE)")
        admin.execute("CREATE DATABASE t")
    with psycopg.connect(postgis_url, dbname="t", autocommit=True) as conn:
        conn.execute("CREATE EXTENSION postgis")
        yield conn
