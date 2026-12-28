"""Delete only a newly created test dish on an isolated development stack."""

import os
from contextlib import ExitStack
from getpass import getpass
from uuid import uuid4

import roles
import smoke as s
from realtime import expect, subscribe


def main():
    admin = roles.login(
        os.getenv("TEST_ADMIN_USERNAME", "admin"),
        os.getenv("TEST_ADMIN_PASSWORD") or getpass("Mật khẩu admin cho lab: "),
    )
    s.token = admin
    name = "del" + roles.suffix
    s.api("/api/auth/users", dict(name=name, password=roles.pw, role="staff", branch_id=1), expected=201)
    staff = roles.login(name, roles.pw)
    guest = s.api("/api/auth/guest", {})["token"]
    buyer = roles.signup("customer" + roles.suffix)
    dish = dict(name="Bánh " + roles.suffix, price=25000, category="Bánh ngọt")
    item = s.api("/api/products", dish, expected=201)
    pid = str(item["id"])
    path = "/api/products/" + pid
    cart = "/api/cart/" + pid
    for token, status in [("", 401), (guest, 403), (buyer, 403), (staff, 403)]:
        s.token = token
        s.api(path, method="DELETE", expected=status)
    s.token = admin
    s.api(path + "?revision=2", method="DELETE", expected=409)
    print("PASS only admin may delete and stale confirmation is rejected")

    s.token = buyer
    version = s.api(cart, {"qty": 1}, "PUT")["version"]
    body = dict(branch_id=1, recipient="An", phone="0900000000", method="pickup", version=version)
    order = s.api("/api/orders", body, key=uuid4().hex, expected=202)
    s.poll("/api/orders", lambda rows: rows[0]["status"] == "confirmed")
    s.token = guest
    s.api("/api/cart/2", {"qty": 1}, "PUT")
    old = s.api(cart, {"qty": 2}, "PUT")
    with ExitStack() as stack:
        streams = [
            subscribe(stack, guest, "/api/inventory/events?branch_id=2"),
            subscribe(stack, staff, "/api/inventory/events?branch_id=1"),
            subscribe(stack, admin, "/api/inventory/events"),
        ]
        s.token = admin
        assert s.api(path + "?revision=1", method="DELETE")["deleted"]
        for stream in streams:
            expect(stream, b"changed")
    s.api(path, method="DELETE", expected=404)
    s.api(path, dict(dish, revision=1), "PATCH", expected=404)
    assert not any(str(p["id"]) == pid for p in s.api("/api/products"))
    assert pid not in s.api("/api/inventory/manage?branch_id=1")
    assert pid not in s.api("/api/inventory?branch_id=2")
    s.token = guest
    updated = s.api("/api/cart")
    assert updated["items"] == {"2": 1} and updated["version"] != old["version"]
    s.api("/api/orders", dict(body, version=old["version"]), key=uuid4().hex, expected=409)
    s.api(cart, {"qty": 1}, "PUT", expected=404)
    print("PASS live notifications, cart pruning and stale checkout protection")

    s.token = staff
    for status in ("preparing", "ready", "completed"):
        roles.progress(order["id"], status)
    s.token = buyer
    receipt = s.api("/api/orders/" + order["id"] + "/receipt")
    assert receipt["lines"][0]["name"] == dish["name"] and receipt["total"] == dish["price"]
    s.token = admin
    replacement = s.api("/api/products", dish, expected=201)
    assert replacement["id"] != item["id"]
    assert s.api("/api/inventory?branch_id=1")[str(replacement["id"])] == 12
    print("PASS existing order completion, receipt and independent replacement dish")


if __name__ == "__main__":
    main()
