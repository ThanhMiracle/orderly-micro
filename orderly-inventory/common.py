import os
from functools import lru_cache

import httpx
import psycopg
from fastapi import Header, HTTPException
from psycopg.rows import dict_row

SERVICE = "inventory"
OWNER = "inventory"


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


def identity(authorization: str = Header("")):
    url = os.getenv("AUTH_URL", "http://auth:8000") + "/api/auth/me"
    response = client().get(url, headers={"Authorization": authorization})
    if response.status_code == 401:
        raise HTTPException(401, "Phiên đăng nhập không còn hợp lệ")
    response.raise_for_status()
    return response.json()


def call(service, path, body=None):
    base = os.getenv(service.upper() + "_URL", f"http://{service}:8000")
    r = (
        client().get(base + path)
        if body is None
        else client().post(base + path, json=body)
    )
    r.raise_for_status()
    return r.json()
