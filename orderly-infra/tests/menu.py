"""Run on an isolated stack with the two example branches."""

import os
from getpass import getpass
from uuid import uuid4

import roles
import smoke as s


def main():
    admin = roles.login(
        os.getenv("TEST_ADMIN_USERNAME", "admin"),
        os.getenv("TEST_ADMIN_PASSWORD") or getpass("Mật khẩu admin cho lab: "),
    )
    products = "/api/products"
    item = dict(name="Bún " + roles.suffix, category="Món chính", price=49000, description="Bún bò")
    s.api(products, item, expected=401)
    s.token = admin
    name = "stock" + roles.suffix
    s.api("/api/auth/users", dict(name=name, password=roles.pw, role="staff", branch_id=1), expected=201)
    staff = roles.login(name, roles.pw)
    guest = s.api("/api/auth/guest", {})["token"]
    customer = roles.signup("menu" + roles.suffix)
    store = "/api/inventory?branch_id="
    for b in ("1", "2"):
        s.api(store + b)
    product = s.api(products, item, expected=201)
    pid = str(product["id"])
    path = products + "/" + pid
    inventory = "/api/inventory/" + pid + "?branch_id="
    cart = "/api/cart/" + pid
    edit = dict(item, price=59000, revision=1)
    pause = dict(qty=12, available=False, expected_qty=12, expected_available=True)
    s.api(products, item, expected=409)
    s.api(path, dict(edit, price=-1), "PATCH", expected=422)
    for actor in [guest, customer, staff]:
        s.token = actor
        s.api(products, item, expected=403)
        s.api(path, edit, "PATCH", expected=403)
        s.api(path, dict(available=False, revision=1), "PATCH", expected=403)
        if actor != staff:
            s.api(inventory + "1", pause, "PATCH", expected=403)
        s.api(inventory + "2", pause, "PATCH", expected=403)
        s.api("/api/inventory/manage?branch_id=2", expected=403)
    print("PASS admin-only menu, customer restrictions and staff branch isolation")

    s.token = customer
    version = s.api(cart, dict(qty=1, branch_id=1), "PUT")["version"]
    checkout = dict(branch_id=1, recipient="An", phone="0900000000", method="pickup",
                    version=version, menu_versions={pid: 1})
    s.token = staff
    s.api(inventory + "1", pause, "PATCH")
    assert s.api(store + "1")[pid] == 0 and s.api(store + "2")[pid] == 12
    s.api(inventory + "1", pause, "PATCH", expected=409)
    s.token = customer
    s.api(cart, dict(qty=2, branch_id=1), "PUT", expected=409)
    s.api("/api/orders", checkout, key=uuid4().hex, expected=409)
    s.token = staff
    s.api(inventory + "1", dict(pause, expected_available=False, available=True, qty=1), "PATCH")
    s.token = admin
    result = s.api(path, edit, "PATCH")
    assert result["price"] == 59000 and result["revision"] == 2
    s.api(path, edit, "PATCH", expected=409)
    s.token = customer
    s.api("/api/orders", checkout, key=uuid4().hex, expected=409)
    checkout["menu_versions"] = {pid: 2}
    order = s.api("/api/orders", checkout, key=uuid4().hex, expected=202)
    assert order["total"] == 59000
    s.poll("/api/orders", lambda rows: rows[0]["status"] == "confirmed")
    assert s.api(store + "1")[pid] == 0
    s.token = staff
    s.api(inventory + "1", dict(pause, expected_qty=0, qty=8, available=True), "PATCH")
    assert s.api(store + "1")[pid] == 8
    s.token = admin
    s.api(path, dict(edit, name="Món mới " + roles.suffix, revision=2, price=39000, available=False), "PATCH")
    assert s.api(store + "1")[pid] == s.api(store + "2")[pid] == 0
    s.api(path, dict(available=True, revision=3), "PATCH")
    assert s.api(store + "1")[pid] == 8 and s.api(store + "2")[pid] == 12
    s.token = customer
    line = s.api("/api/orders")[0]["lines"][0]
    assert line["name"] == item["name"] and line["price"] == 59000
    print("PASS dynamic inventory, availability, price changes, checkout and historical orders")


if __name__ == "__main__":
    main()
