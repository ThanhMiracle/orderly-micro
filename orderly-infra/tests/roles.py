"""Integration scenario for a disposable development database."""

import os
from datetime import datetime, timedelta, timezone
from getpass import getpass
from uuid import uuid4

import smoke as s

suffix = uuid4().hex[:8]
pw = uuid4().hex
api = s.api


def login(name, pw):
    return api("/api/auth/login", {"name": name, "password": pw})["token"]


def signup(name):
    return api("/api/auth/register", {"name": name, "password": pw}, expected=201)[
        "token"
    ]


def create_order(method, b):
    cart = api("/api/cart/3", {"qty": 2}, "PUT")
    return api(
        "/api/orders",
        {
            "recipient": "An",
            "phone": "0900000000",
            "branch_id": b,
            "address": "Hà Nội",
            "method": method,
            "version": cart["version"],
        },
        key=uuid4().hex,
        expected=202,
    )["id"]


def progress(oid, status, code=200):
    return api("/api/orders/manage/" + oid, {"status": status}, "PATCH", expected=code)


def main():
    admin = login(
        os.getenv("TEST_ADMIN_USERNAME", "admin"),
        os.getenv("TEST_ADMIN_PASSWORD") or getpass("Mật khẩu admin cho lab: "),
    )
    s.token = admin
    me = api("/api/auth/me")
    api("/api/auth/users/" + me["uid"], method="DELETE", expected=409)
    api("/api/auth/users/" + me["uid"], {"role": "customer"}, "PATCH", expected=409)
    b = api(
        "/api/auth/branches",
        {"name": "Test " + suffix, "address": "Địa chỉ mẫu"},
        expected=201,
    )["id"]
    employee = api(
        "/api/auth/users",
        {"name": "nv" + suffix, "password": pw, "branch_id": b, "role": "staff"},
        expected=201,
    )
    path = "/api/auth/users/" + employee["uid"]
    staff = login("nv" + suffix, pw)
    customer = signup("kh" + suffix)
    s.token = customer
    cust = api("/api/auth/me")
    api("/api/auth/users", expected=403)
    api(
        "/api/auth/register",
        {"role": "admin", "name": "test" + suffix, "password": pw},
        expected=422,
    )
    api("/api/orders/manage", expected=403)
    delivery = create_order("standard", b)
    s.poll("/api/orders", lambda rows: rows[0]["status"] == "confirmed")
    pickup = create_order("pickup", b)
    s.poll("/api/orders", lambda rows: rows[0]["status"] == "confirmed")
    other = create_order("pickup", 2)
    s.poll("/api/orders", lambda rows: rows[0]["status"] == "confirmed")
    progress(delivery, "preparing", 403)
    day = datetime.now(timezone(timedelta(hours=7))).date()
    report = f"/api/orders/revenue?start={day}&end={day}&branch_id={b}"
    s.token = admin
    assert api(report)["totals"]["orders"] == 0
    s.token = staff
    api(report, expected=403)
    api("/api/auth/users", expected=403)
    api("/api/auth/branches", {"name": "Fake", "address": "Hà Nội"}, expected=403)
    api("/api/orders/manage?branch_id=2", expected=403)
    assert {r["id"] for r in api("/api/orders/manage")} == {delivery, pickup}
    progress(other, "preparing", 404)
    progress(delivery, "completed", 409)
    print("PASS permissions and branch isolation")
    for oid in [delivery, pickup]:
        progress(oid, "preparing")
        progress(oid, "preparing", 409)
        progress(oid, "ready")
        if oid == delivery:
            progress(oid, "delivering")
        else:
            progress(oid, "delivering", 409)
        progress(oid, "completed")
        progress(oid, "completed", 409)
    s.token = customer
    assert (
        len(next(r for r in api("/api/orders") if r["id"] == delivery)["timeline"]) == 5
    )
    s.poll(
        "/api/notifications",
        lambda rows: len([r for r in rows if r["oid"] == delivery]) == 5,
    )
    print("PASS delivery and pickup, timeline, notifications")
    s.token = admin
    assert api(report)["totals"] == {
        "orders": 2,
        "food": 180000,
        "delivery": 15000,
        "collected": 195000,
    }
    assert (
        api(report.replace(str(day), str(day - timedelta(days=1))))["totals"]["food"]
        == 0
    )
    api(path, {"role": "staff", "branch_id": 2}, "PATCH")
    s.token = staff
    assert other in {r["id"] for r in api("/api/orders/manage")}
    s.token = admin
    api(path, {"role": "customer"}, "PATCH")
    s.token = staff
    api("/api/orders/manage", expected=403)
    s.token = admin
    api(path, method="DELETE")
    api("/api/auth/users/" + cust["uid"], method="DELETE")
    assert api(report)["totals"]["food"] == 180000
    s.token = staff
    api("/api/auth/me", expected=401)
    s.token = customer
    for p in ["orders", "cart", "notifications"]:
        api("/api/" + p, expected=401)
    print("PASS revenue, role change, deletion and session revocation")


if __name__ == "__main__":
    main()
