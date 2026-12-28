from typing import Annotated

from common import call, db, identity
from fastapi import APIRouter, Depends, Header, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, PositiveInt
from realtime import menu_stream, publish_stock

router = APIRouter()


class Reservation(BaseModel):
    branch_id: PositiveInt
    items: dict[int, PositiveInt]


class StockEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    qty: int = Field(ge=0, le=1000000, strict=True)
    available: bool
    expected_qty: int = Field(ge=0)
    expected_available: bool


Actor = Annotated[dict, Depends(identity)]


def managed_branch(branch_id: int, actor: Actor):
    if actor["role"] != "admin" and not (
        actor["role"] == "staff" and actor["branch_id"] == branch_id
    ):
        raise HTTPException(403, "Bạn không có quyền quản lý kho tại chi nhánh này")
    return active_branch(branch_id)


Branch = Annotated[int, Depends(managed_branch)]


def init():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS stock(
            branch_id int,id int,qty int CHECK(qty>=0),PRIMARY KEY(branch_id,id))""")
        c.execute("ALTER TABLE stock ADD COLUMN IF NOT EXISTS available boolean NOT NULL DEFAULT true")
        c.execute("""CREATE TABLE IF NOT EXISTS holds(
            oid text PRIMARY KEY, branch_id int,items jsonb,state text)""")


def active_branch(branch_id):
    branches = call("auth", "/api/auth/branches")
    for branch in branches:
        if branch_id is None or branch["id"] == branch_id:
            return branch["id"]
    raise HTTPException(404, "Không tìm thấy chi nhánh")


def seed(c, branch, products):
    # New items must also appear in branches that have already sold other items.
    c.execute(
        """INSERT INTO stock(branch_id,id,qty)
           SELECT %s,pid,12 FROM unnest(%s::int[]) AS pid
           WHERE NOT EXISTS (SELECT 1 FROM stock WHERE branch_id=%s AND id=pid)
           ON CONFLICT DO NOTHING""",
        (branch, list(products), branch),
    )


def catalog():
    return {p["id"]: p["available"] for p in call("products", "/api/products")}


def inventory(branch, management=False):
    products = catalog()
    with db() as c:
        seed(c, branch, products)
        rows = c.execute("SELECT * FROM stock WHERE branch_id=%s", (branch,))
        return {
            str(r["id"]): (
                {"qty": r["qty"], "available": r["available"]}
                if management else
                r["qty"] if r["available"] and products[r["id"]] else 0
            )
            for r in rows if r["id"] in products
        }


@router.get("/api/inventory")
def stock(branch_id: int | None = None):
    return inventory(active_branch(branch_id))


@router.get("/api/inventory/manage")
def manage(branch: Branch):
    return inventory(branch, management=True)


def require_admin(actor):
    if actor["role"] != "admin":
        raise HTTPException(403, "Chỉ quản trị viên được xem tổng hợp các chi nhánh")


@router.get("/api/inventory/summary")
def summary(actor: Actor):
    require_admin(actor)
    branches = [b["id"] for b in call("auth", "/api/auth/branches")]
    products = catalog()
    # Missing rows are lazily initialized with 12 portions and enabled for sale.
    # Global menu availability is applied by the UI, as for /manage.
    with db() as c:
        unavailable = c.execute(
            """SELECT id,count(*) AS stores FROM stock WHERE branch_id=ANY(%s::int[])
               AND id=ANY(%s::int[]) AND (NOT available OR qty=0) GROUP BY id""",
            (branches, list(products)),
        ).fetchall()
    return {"total": len(branches), "unavailable": {r["id"]: r["stores"] for r in unavailable}}


@router.get("/api/inventory/events")
def events(actor: Actor, branch_id: int | None = None, authorization: str = Header("")):
    if branch_id is None:
        require_admin(actor)
    else:
        # Branch availability is also visible to guests on the storefront.
        active_branch(branch_id)
    return menu_stream(branch_id, actor, authorization)


@router.patch("/api/inventory/{pid}")
def edit(pid: int, data: StockEdit, branch: Branch):
    with db() as c:
        c.execute("SELECT pg_advisory_xact_lock_shared(87983)")
        products = catalog()
        if pid not in products:
            raise HTTPException(404, "Không tìm thấy món")
        c.execute("SELECT pg_advisory_xact_lock(87984, %s)", (branch,))
        seed(c, branch, products)
        row = c.execute(
            """UPDATE stock SET qty=%s,available=%s WHERE branch_id=%s AND id=%s
               AND qty=%s AND available=%s RETURNING qty,available""",
            (data.qty, data.available, branch, pid, data.expected_qty, data.expected_available),
        ).fetchone()
        if not row:
            raise HTTPException(409, "Tồn kho vừa thay đổi. Hãy kiểm tra lại số lượng.")
    if data.qty != data.expected_qty or data.available != data.expected_available:
        publish_stock(branch)
    return row


@router.post("/internal/reserve/{oid}")
def reserve(oid: str, data: Reservation):
    b = active_branch(data.branch_id)
    products = catalog()
    with db() as c:
        seed(c, b, products)
        created = c.execute(
            "INSERT INTO holds VALUES (%s,%s,%s,'held') ON CONFLICT DO NOTHING",
            (oid, b, Jsonb(data.items)),
        ).rowcount
        if not created:
            state = c.execute(
                "SELECT state FROM holds WHERE oid=%s", (oid,)
            ).fetchone()["state"]
            return {"ok": state in ("held", "sold")}
        rows = c.execute(
            "SELECT * FROM stock WHERE branch_id=%s AND id=ANY(%s) ORDER BY id FOR UPDATE",
            (b, list(data.items)),
        ).fetchall()
        if len(rows) != len(data.items) or any(
            not products.get(r["id"]) or not r["available"] or r["qty"] < data.items[r["id"]]
            for r in rows
        ):
            c.execute("UPDATE holds SET state='rejected' WHERE oid=%s", (oid,))
            return {"ok": False}
        for i, qty in data.items.items():
            c.execute(
                "UPDATE stock SET qty=qty-%s WHERE branch_id=%s AND id=%s", (qty, b, i)
            )
    publish_stock(b)
    return {"ok": True}


@router.post("/internal/finish/{oid}")
def finish(oid: str, result: dict[str, bool]):
    with db() as c:
        row = c.execute(
            """UPDATE holds SET state=%s WHERE oid=%s AND state='held' RETURNING items,branch_id""",
            ("sold" if result["paid"] else "released", oid),
        ).fetchone()
        if row and not result["paid"]:
            for i, qty in sorted(row["items"].items(), key=lambda pair: int(pair[0])):
                c.execute(
                    "UPDATE stock SET qty=qty+%s WHERE branch_id=%s AND id=%s",
                    (qty, row["branch_id"], int(i)),
                )
    if row and not result["paid"]:
        publish_stock(row["branch_id"])
    return {"ok": True}
