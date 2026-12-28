import os
from functools import lru_cache

import httpx
import psycopg
from fastapi import Header, HTTPException
from psycopg.rows import dict_row

SERVICE = "orders"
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


def identity(authorization: str = Header("")):
    url = os.getenv("AUTH_URL", "http://auth:8000") + "/api/auth/me"
    result = client().get(url, headers={"Authorization": authorization})
    if result.status_code == 401:
        raise HTTPException(401, "Phiên đăng nhập không còn hợp lệ")
    result.raise_for_status()
    return result.json()


def user(authorization: str = Header("")):
    return identity(authorization)["uid"]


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
