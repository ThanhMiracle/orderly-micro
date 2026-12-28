import os
from functools import lru_cache

import httpx
import psycopg
from psycopg.rows import dict_row

SERVICE = "worker"
OWNER = "orders"


def db():
    return psycopg.connect(
        host=os.getenv("PGHOST", "postgres"),
        dbname=os.getenv("PGDATABASE", "orderly"),
        user=OWNER,
        password=os.getenv("PGPASSWORD", "local_" + OWNER),
        connect_timeout=4,
        row_factory=dict_row,
    )


@lru_cache
def client():
    return httpx.Client(timeout=6, trust_env=False)


def call(service, path, body=None):
    base = os.getenv(service.upper() + "_URL", f"http://{service}:8000")
    r = (
        client().get(base + path)
        if body is None
        else client().post(base + path, json=body)
    )
    r.raise_for_status()
    return r.json()
