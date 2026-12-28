import json
from datetime import date
from typing import Annotated, Literal
from uuid import uuid4

import media
from botocore.exceptions import ClientError
from common import call, db, identity, user
from fastapi import APIRouter, Depends, Header, HTTPException, Response
from flow import next_step, publish_change, record
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, model_validator
from realtime import stream

router = APIRouter(prefix="/api/orders")
internal = APIRouter(prefix="/internal")


class Checkout(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    branch_id: int = Field(gt=0, le=2147483647)
    recipient: str = Field(min_length=2, max_length=72)
    phone: str = Field(pattern=r"^0[0-9]{9}$")
    address: str = Field(default="", max_length=180)
    note: str = Field(default="", max_length=200)
    method: Literal["standard", "express", "pickup"] = "standard"
    decline: bool = False
    version: str = Field(pattern="^[a-f0-9]{32}$")
    menu_versions: dict[str, int] | None = None

    @model_validator(mode="after")
    def destination(self):
        if self.method != "pickup" and len(self.address) < 5:
            raise ValueError("Thiếu địa chỉ giao hàng")
        if self.method == "pickup":
            self.address = ""
        return self


class Advance(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["preparing", "ready", "delivering", "completed"]


def init():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS orders (
          id text PRIMARY KEY, uid text, request_key text, version text, address text,
          branch_id int NOT NULL,branch text NOT NULL, branch_address text NOT NULL,
          recipient text,phone text,note text,method text,decline boolean,lines jsonb,fee int,total bigint,
          status text DEFAULT 'pending',tracking text,reason text,
          created timestamptz DEFAULT now(),retry_at timestamptz DEFAULT now(),
          completed_at timestamptz,timeline jsonb NOT NULL DEFAULT '[]',
          UNIQUE(uid,request_key))""")
        c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS checkout_once ON orders(uid,version)
                     WHERE status!='cancelled'""")
        c.execute(
            "CREATE INDEX IF NOT EXISTS by_store ON orders (branch_id,created DESC)"
        )
        c.execute("CREATE INDEX IF NOT EXISTS by_completion ON orders (completed_at)")
        c.execute(
            "CREATE TABLE IF NOT EXISTS outbox (oid text PRIMARY KEY,payload jsonb,sent boolean DEFAULT false)"
        )


def public(row, internal=False):
    result = {
        k: v
        for k, v in row.items()
        if k not in ("uid", "request_key", "retry_at", "version", "decline")
    }
    if internal:
        result["next_status"] = next_step(row)
    else:
        result["timeline"] = [
            {"status": e["status"], "at": e["at"]} for e in row["timeline"]
        ]
    return result


@internal.get("/branches/{branch_id}/active-orders")
def active_orders(branch_id: int):
    with db() as c:
        return c.execute(
            """SELECT EXISTS(SELECT 1 FROM orders WHERE branch_id=%s
                AND status NOT IN ('completed','cancelled')) AS active""",
            (branch_id,),
        ).fetchone()


@internal.get("/products/{pid}/pending")
def pending_product(pid: int):
    with db() as c:
        return c.execute(
            """SELECT EXISTS(SELECT 1 FROM orders
               WHERE status='pending' AND lines @> %s) AS pending""",
            (Jsonb([{"id": pid}]),),
        ).fetchone()


@router.get("")
def history(uid: Annotated[str, Depends(user)]):
    with db() as c:
        return [
            public(r)
            for r in c.execute(
                "SELECT * FROM orders WHERE uid=%s ORDER BY created DESC", (uid,)
            )
        ]


@router.get("/events")
async def history_events(actor: Annotated[dict, Depends(identity)], authorization: str = Header("")):
    return stream("user:" + actor["uid"], actor, authorization)


@router.post("", status_code=202)
def checkout(
    data: Checkout,
    uid: Annotated[str, Depends(user)],
    idempotency_key: str = Header(
        min_length=8, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$"
    ),
):
    with db() as c:
        c.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (uid,))
        existing = c.execute(
            "SELECT * FROM orders WHERE uid=%s AND request_key=%s",
            (uid, idempotency_key),
        ).fetchone()
        fields = data.model_dump(exclude={"menu_versions"})
        if existing:
            if any(existing[k] != v for k, v in fields.items()):
                raise HTTPException(409, "Mã yêu cầu đã dùng cho đơn khác")
            return public(existing)
        # Serialize branch deletion in auth with in-flight checkouts in the same DB.
        c.execute("SELECT pg_advisory_xact_lock_shared(87982, %s)", (data.branch_id,))
        branch = next(
            (
                b
                for b in call("auth", "/api/auth/branches")
                if b["id"] == data.branch_id
            ),
            None,
        )
        if not branch:
            raise HTTPException(422, "Chi nhánh không tồn tại")
        cart = call("cart", "/internal/cart/" + uid)
        if cart["version"] != data.version or not cart["items"]:
            raise HTTPException(409, "Giỏ hàng đã thay đổi. Hãy tải lại trang.")
        # Prevent menu and availability edits between validation and commit.
        c.execute("SELECT pg_advisory_xact_lock_shared(87983)")
        c.execute("SELECT pg_advisory_xact_lock_shared(87984, %s)", (data.branch_id,))
        lines = [
            dict(p, qty=cart["items"][str(p["id"])])
            for p in call("products", "/api/products")
            if str(p["id"]) in cart["items"]
        ]
        if len(lines) != len(cart["items"]):
            raise HTTPException(409, "Món đã ngừng bán")
        stock = call("inventory", f"/api/inventory?branch_id={data.branch_id}")
        for line in lines:
            pid = str(line["id"])
            if not line["available"] or not stock.get(pid):
                raise HTTPException(409, f"{line['name']} đã hết hàng. Hãy kiểm tra lại giỏ món.")
            if data.menu_versions is not None and data.menu_versions.get(pid) != line["revision"]:
                raise HTTPException(409, "Thực đơn vừa thay đổi. Hãy kiểm tra lại món và giá.")
        fee = call("shipping", "/api/shipping/rates")[data.method]
        total = sum(x["qty"] * x["price"] for x in lines) + fee
        args = dict(
            fields,
            id=uuid4().hex,
            uid=uid,
            request_key=idempotency_key,
            branch=branch["name"],
            branch_address=branch["address"],
            lines=Jsonb(lines),
            fee=fee,
            total=total,
        )
        row = c.execute(
            """INSERT INTO orders
            (id,uid,request_key,version,address,method,decline,lines,fee,total,
             branch_id,branch,branch_address,recipient,phone,note)
            VALUES (%(id)s,%(uid)s,%(request_key)s,%(version)s,%(address)s,%(method)s,
            %(decline)s,%(lines)s,%(fee)s,%(total)s,%(branch_id)s,%(branch)s,%(branch_address)s,
            %(recipient)s,%(phone)s,%(note)s) ON CONFLICT DO NOTHING RETURNING *""",
            args,
        ).fetchone()
        if not row:
            raise HTTPException(409, "Giỏ hàng này đã được đặt")
    publish_change(row)
    return public(row)


def operator(actor: Annotated[dict, Depends(identity)]):
    if actor["role"] not in ("admin", "staff"):
        raise HTTPException(403, "Bạn không có quyền xử lý đơn")
    return actor


Operator = Annotated[dict, Depends(operator)]


def scope(actor, branch):
    if actor["role"] == "staff":
        if branch is not None and branch != actor["branch_id"]:
            raise HTTPException(403, "Ngoài phạm vi chi nhánh")
        return actor["branch_id"]
    return branch


@router.get("/manage")
def manage(actor: Operator, branch_id: int | None = None):
    branch = scope(actor, branch_id)
    with db() as c:
        rows = c.execute(
            """SELECT * FROM orders WHERE (%s::int IS NULL OR branch_id=%s)
                          ORDER BY created DESC""",
            (branch, branch),
        )
        return [public(r, True) for r in rows]


@router.get("/manage/events")
async def manage_events(
    actor: Operator, branch_id: int | None = None, authorization: str = Header("")
):
    branch = scope(actor, branch_id)
    audience = "all" if branch is None else f"branch:{branch}"
    return stream(audience, actor, authorization)


@router.patch("/manage/{oid}")
def progress(oid: str, data: Advance, actor: Operator):
    branch = scope(actor, None)
    with db() as c:
        row = c.execute(
            "SELECT * FROM orders WHERE id=%s AND (%s::int IS NULL OR branch_id=%s) FOR UPDATE",
            (oid, branch, branch),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Không tìm thấy đơn tại chi nhánh")
        if next_step(row) != data.status:
            raise HTTPException(
                409, "Trạng thái đã thay đổi hoặc bước xử lý không hợp lệ. Hãy làm mới."
            )
        label = {
            "preparing": "Bếp đang chuẩn bị món",
            "ready": "Món đã sẵn sàng",
            "delivering": "Đơn đang được giao",
            "completed": "Đơn đã hoàn tất",
        }[data.status]
        updated = record(c, row, data.status, actor["name"], label)
    publish_change(updated)
    return public(updated, True)


@router.get("/revenue")
def report(actor: Operator, start: date, end: date, branch_id: int | None = None):
    if actor["role"] != "admin":
        raise HTTPException(403, "Chỉ quản trị viên được xem doanh thu")
    if start > end:
        raise HTTPException(422, "Ngày kết thúc phải từ ngày bắt đầu trở đi")
    with db() as c:
        rows = c.execute(
            """SELECT (completed_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS day,
              branch_id,branch,count(*) AS orders,sum(total-fee) AS food,sum(fee) AS delivery,
              sum(total) AS collected FROM orders WHERE status='completed'
              AND (completed_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date BETWEEN %s AND %s
              AND (%s::int IS NULL OR branch_id=%s) GROUP BY 1,2,3 ORDER BY 1 DESC,3""",
            (start, end, branch_id, branch_id),
        ).fetchall()
    totals = {
        k: sum(int(r[k]) for r in rows)
        for k in ("orders", "food", "delivery", "collected")
    }
    return {"totals": totals, "rows": rows}


@router.get("/{oid}/receipt")
def receipt(oid: str, uid: Annotated[str, Depends(user)]):
    with db() as c:
        row = c.execute(
            "SELECT * FROM orders WHERE id=%s AND uid=%s AND status NOT IN ('pending','cancelled')",
            (oid, uid),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Chưa có biên nhận")
    key = f"receipts/{oid}.json"
    try:
        content = media.get(key)
    except ClientError as e:
        if e.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
            raise
        # A payment receipt is a fixed snapshot, independent of later kitchen changes.
        receipt_data = {
            k: row[k]
            for k in ("id", "created", "branch", "method", "lines", "fee", "total")
        }
        media.put(
            key,
            json.dumps(
                receipt_data, default=str, ensure_ascii=False, indent=2
            ).encode(),
            "application/json",
        )
        content = media.get(key)
    return Response(
        content,
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="orderly-{oid[:8]}.json"'
        },
    )
