"""End-to-end test using Python stdlib. Run against an isolated local lab."""

import json
import os
import time
import uuid
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = os.getenv("BASE_URL", "http://127.0.0.1:8080").rstrip("/")
token = ""


def api(path, data=None, method=None, key=None, expected=200):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if key:
        headers["Idempotency-Key"] = key
    body = None if data is None else json.dumps(data).encode()
    req = Request(BASE + path, body, headers, method=method)
    try:
        result = urlopen(req, timeout=15)
    except HTTPError as e:
        result = e
    with result:
        payload = result.read()
        assert result.status == expected, (path, result.status, payload[:300])
        if result.headers.get_content_type() == "application/json":
            return json.loads(payload)
        return payload


def poll(path, predicate):
    for _ in range(80):
        rows = api(path)
        if predicate(rows):
            return rows
        time.sleep(0.5)
    raise AssertionError(f"Timeout {path}: {rows}")


def checkout(version, decline):
    body = {
        "address": "Orderly Lab, Hà Nội",
        "version": version,
        "decline": decline,
        "recipient": "Khách mẫu",
        "phone": "0900000000",
        "branch_id": 1,
    }
    key = uuid.uuid4().hex
    order = api("/api/orders", body, key=key, expected=202)
    replay = api("/api/orders", body, key=key, expected=202)
    assert order["id"] == replay["id"]
    api("/api/orders", dict(body, method="express"), key=key, expected=409)
    oid = order["id"]
    rows = poll("/api/orders", lambda rows: rows[0]["status"] != "pending")
    assert rows[0]["id"] == oid
    notes = poll("/api/notifications", lambda rows: any(r["oid"] == oid for r in rows))
    assert sum(r["oid"] == oid for r in notes) == 1
    return rows[0]


if __name__ == "__main__":
    for name in [
        "auth",
        "products",
        "cart",
        "inventory",
        "orders",
        "shipping",
        "payments",
        "notifications",
    ]:
        assert api(f"/api/{name}/health")["ok"]
    api("/internal/cart/test", expected=404)
    api("/api/orders", expected=401)
    assert api("/api/products/catalog.png").startswith(b"\x89PNG")
    print("PASS 8 APIs, gateway, S3 image")
    login = {"name": "test_" + uuid.uuid4().hex[:10], "password": uuid.uuid4().hex}
    api("/api/auth/register", login, expected=201)
    token = api("/api/auth/login", login)["token"]
    stock = api("/api/inventory")
    pid = next(k for k, v in stock.items() if v >= 1)
    product = next(p for p in api("/api/products") if str(p["id"]) == pid)
    cart = api("/api/cart/" + pid, {"qty": 20}, "PUT")
    rejected = checkout(cart["version"], False)
    assert rejected["status"] == "cancelled" and "kho" in rejected["reason"]
    assert api("/api/inventory") == stock
    print("PASS insufficient stock")
    cart = api("/api/cart/" + pid, {"qty": 1}, "PUT")
    cancelled = checkout(cart["version"], True)
    assert cancelled["status"] == "cancelled" and "từ chối" in cancelled["reason"]
    assert api("/api/inventory") == stock and api("/api/cart") == cart
    print("PASS declined payment, stock restored, cart retained")
    order = checkout(cart["version"], False)
    assert order["status"] == "confirmed" and order["tracking"]
    assert order["total"] == product["price"] + api("/api/shipping/rates")["standard"]
    assert api("/api/inventory")[pid] == stock[pid] - 1
    assert api("/api/cart")["items"] == {}
    path = "/api/orders/" + order["id"] + "/receipt"
    assert api(path)["id"] == order["id"] and api(path)["total"] == order["total"]
    assert len(api("/api/orders")) == 3
    print("PASS checkout, idempotency, shipping, RabbitMQ inbox, S3 receipt")
    token = api("/api/auth/guest", {})["token"]
    api(path, expected=404)
    assert not api("/api/orders") and not api("/api/notifications")
    print("PASS user isolation")
