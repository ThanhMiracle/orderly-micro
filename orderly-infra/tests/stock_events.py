"""Exercise menu and stock events on an isolated stack with both sample branches."""

import os
from contextlib import ExitStack
from getpass import getpass
from uuid import uuid4

import roles
import smoke as s
from realtime import expect, subscribe

EVENTS = "/api/inventory/events"
SUMMARY = "/api/inventory/summary"


def main():
    admin = roles.login(
        os.getenv("TEST_ADMIN_USERNAME", "admin"),
        os.getenv("TEST_ADMIN_PASSWORD") or getpass("Mật khẩu admin cho lab: "),
    )
    s.api(EVENTS + "?branch_id=1", expected=401)
    s.token = admin
    name = "live" + roles.suffix
    s.api(
        "/api/auth/users",
        dict(name=name, password=roles.pw, branch_id=1, role="staff"),
        expected=201,
    )
    staff = roles.login(name, roles.pw)
    guest = s.api("/api/auth/guest", {})["token"]
    for token in (guest, staff):
        s.token = token
        s.api(SUMMARY, expected=403)
        s.api(EVENTS, expected=403)

    with ExitStack() as stack:
        customer = subscribe(stack, guest, EVENTS + "?branch_id=1")
        employee = subscribe(stack, staff, EVENTS + "?branch_id=1")
        other = subscribe(stack, guest, EVENTS + "?branch_id=2")
        overview = subscribe(stack, admin, EVENTS)

        def expect_stock():
            for stream in (customer, employee, overview):
                expect(stream, b"stock")

        def expect_catalog():
            for stream in (customer, employee, overview, other):
                expect(stream, b"changed")

        s.token = admin
        item = s.api(
            "/api/products",
            dict(name="Live " + roles.suffix, category="Đồ uống", price=26000),
            expected=201,
        )
        pid = str(item["id"])
        expect_catalog()
        patch = "/api/inventory/" + pid + "?branch_id=1"
        store = "/api/inventory?branch_id=1"
        s.token = staff
        pause = dict(qty=12, available=False, expected_qty=12, expected_available=True)
        s.api(patch, pause, "PATCH")
        expect_stock()
        assert s.api(store)[pid] == 0
        s.token = admin
        assert s.api(SUMMARY)["unavailable"][pid] == 1
        s.token = staff
        s.api(patch, pause, "PATCH", expected=409)
        s.api(patch, dict(pause, expected_available=False, qty=1, available=True), "PATCH")
        expect_stock()
        assert s.api(store)[pid] == 1
        print("PASS staff pause, reopen, summary and public stock")

        s.token = guest
        cart = s.api("/api/cart/" + pid, dict(qty=1, branch_id=1), "PUT")
        data = dict(branch_id=1, recipient="An", phone="0900000000",
                    method="pickup", version=cart["version"])
        s.api("/api/orders", dict(data, decline=True), key=uuid4().hex, expected=202)
        expect_stock()  # Reservation.
        expect_stock()  # Release after failed payment.
        assert s.api(store)[pid] == 1
        s.poll("/api/orders", lambda rows: rows[0]["status"] == "cancelled")
        s.api("/api/orders", data, key=uuid4().hex, expected=202)
        expect_stock()
        assert s.api(store)[pid] == 0
        s.poll("/api/orders", lambda rows: rows[0]["status"] == "confirmed")
        print("PASS declined payment rollback and sale of last portion")

        s.token = admin
        for revision, available in [(1, False), (2, True)]:
            s.api("/api/products/" + pid, dict(revision=revision, available=available), "PATCH")
            # Any leaked stock event or duplicate signal would be read here first.
            expect_catalog()
            assert s.api("/api/inventory?branch_id=2")[pid] == (12 if available else 0)
            assert s.api(store)[pid] == 0
        print("PASS branch isolation and global menu changes")


if __name__ == "__main__":
    main()
