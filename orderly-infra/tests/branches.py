"""Branch editing and deletion through Nginx. Run on an isolated lab."""

import os
from getpass import getpass

import roles
import smoke as s


def main():
    admin = roles.login(
        os.getenv("TEST_ADMIN_USERNAME", "admin"),
        os.getenv("TEST_ADMIN_PASSWORD") or getpass("Mật khẩu admin cho lab: "),
    )
    s.token = admin
    base = "/api/auth/branches"
    original = {"name": "Test " + roles.suffix, "address": "Địa chỉ ban đầu"}
    edited = {"name": "New " + roles.suffix, "address": "Địa chỉ mới"}
    branch = s.api(base, original, expected=201)["id"]
    path = f"{base}/{branch}"
    employee = "staff" + roles.suffix
    account = s.api(
        "/api/auth/users",
        dict(name=employee, password=roles.pw, role="staff", branch_id=branch),
        expected=201,
    )
    s.api(path, method="DELETE", expected=409)
    s.token = roles.login(employee, roles.pw)
    s.api(path, edited, "PATCH", expected=403)
    s.api(path, method="DELETE", expected=403)
    s.token = admin
    s.api("/api/auth/users/" + account["uid"], method="DELETE")
    s.api(path, dict(edited, name=s.api(base)[0]["name"].upper()), "PATCH", expected=409)
    s.api(path, dict(edited, address="  "), "PATCH", expected=422)
    print("PASS admin permissions, assigned staff, duplicate names and validation")

    guest = s.api("/api/auth/guest", {})["token"]
    s.token = guest
    oid = roles.create_order("pickup", branch)
    s.poll("/api/orders", lambda rows: rows[0]["status"] == "confirmed")
    inventory = f"/api/inventory?branch_id={branch}"
    before = s.api(inventory)
    s.token = admin
    s.api(path, method="DELETE", expected=409)
    assert s.api(path, edited, "PATCH") == dict(edited, id=branch)
    assert s.api(inventory) == before
    for status in ("preparing", "ready", "completed"):
        roles.progress(oid, status)
    assert s.api(path, method="DELETE")["deleted"]
    assert all(row["id"] != branch for row in s.api(base))
    s.api(path, edited, "PATCH", expected=404)
    s.api(path, method="DELETE", expected=404)
    s.api(inventory, expected=404)
    s.token = guest
    order = s.api("/api/orders")[0]
    assert order["branch"] == original["name"] and order["branch_address"] == original["address"]
    assert order["status"] == "completed"
    print("PASS open-order protection, stock, deletion and historical snapshots")


if __name__ == "__main__":
    main()
