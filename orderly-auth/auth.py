import hashlib
import hmac
import os
import secrets
import time
from functools import lru_cache
from typing import Annotated, Literal
from uuid import uuid4

import httpx
import jwt
from common import db
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

router = APIRouter(prefix="/api/auth")
columns = "uid, name, role, branch_id, created"


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(pattern=r"^[a-zA-Z0-9_.-]{3,32}$")
    password: str = Field(min_length=8, max_length=128)


class Access(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["customer", "staff", "admin"]
    branch_id: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def branch_required(self):
        if (self.role == "staff") != (self.branch_id is not None):
            raise ValueError("Chỉ nhân viên cần gán đúng một chi nhánh")
        return self


class Account(Login, Access):
    pass


class Branch(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=2, max_length=64)
    address: str = Field(min_length=5, max_length=180)


def init():
    with db() as c:
        first_run = c.execute("SELECT to_regclass('branches') IS NULL AS new").fetchone()["new"]
        c.execute("""CREATE TABLE IF NOT EXISTS branches (
          id serial PRIMARY KEY, name text NOT NULL, address text NOT NULL)""")
        c.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS branch_name ON branches(lower(name))"
        )
        if first_run:
            c.execute("""INSERT INTO branches(name,address) VALUES
            ('Cầu Giấy','12 Phố Mẫu, Cầu Giấy, Hà Nội'),
            ('Hoàn Kiếm','28 Phố Mẫu, Hoàn Kiếm, Hà Nội') ON CONFLICT DO NOTHING""")
        c.execute("""CREATE TABLE IF NOT EXISTS accounts (
          uid text PRIMARY KEY, name text UNIQUE NOT NULL, salt bytea NOT NULL, digest bytea NOT NULL,
          role text NOT NULL CHECK(role IN ('customer','admin','staff')),
          branch_id int REFERENCES branches(id), created timestamptz NOT NULL DEFAULT now(),
          CHECK ((role='staff')=(branch_id IS NOT NULL)))""")
        c.execute(
            "CREATE TABLE IF NOT EXISTS signing (id int PRIMARY KEY, secret text NOT NULL)"
        )
        c.execute(
            "INSERT INTO signing VALUES (1,%s) ON CONFLICT DO NOTHING",
            (secrets.token_hex(48),),
        )
        c.execute("""CREATE TABLE IF NOT EXISTS account_events (
          actor text, target text, action text, created timestamptz DEFAULT now())""")

        bootstrap(c)


def bootstrap(c):
    """Create a first administrator only. Never update or promote an existing account."""
    password = os.getenv("ADMIN_PASSWORD", "")
    if not password:
        return
    c.execute("SELECT pg_advisory_xact_lock(87981)")
    if c.execute("SELECT 1 FROM accounts WHERE role='admin' LIMIT 1").fetchone():
        return
    name = os.getenv("ADMIN_USERNAME", "admin").strip().lower()
    try:
        data = Login(name=name, password=password)
    except ValidationError:
        raise RuntimeError(
            "Invalid ADMIN_USERNAME (3-32 letters, numbers, ._-), or ADMIN_PASSWORD (8-128 characters)"
        ) from None
    if c.execute("SELECT 1 FROM accounts WHERE name=%s", (name,)).fetchone():
        raise RuntimeError(
            "ADMIN_USERNAME already belongs to an existing user. Choose another name."
        )
    create(c, data, role="admin")


@lru_cache
def key():
    with db() as c:
        return c.execute("SELECT secret FROM signing WHERE id=1").fetchone()["secret"]


def issue(uid):
    return {
        "token": jwt.encode(
            {"sub": uid, "exp": int(time.time()) + 86400}, key(), algorithm="HS256"
        )
    }


def me(authorization: str = Header("")):
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Vui lòng đăng nhập")
    try:
        uid = jwt.decode(
            authorization[7:],
            key(),
            algorithms=["HS256"],
            options={"require": ["sub", "exp"]},
        )["sub"]
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Phiên không hợp lệ hoặc đã hết hạn")
    if uid.startswith("g-"):
        return {"uid": uid, "name": "Khách", "role": "guest", "branch_id": None}
    with db() as c:
        row = c.execute(
            f"SELECT {columns} FROM accounts WHERE uid=%s", (uid,)
        ).fetchone()
    if not row:
        raise HTTPException(401, "Tài khoản không còn hoạt động")
    return row


router.get("/me")(me)


def administrator(actor: Annotated[dict, Depends(me)]):
    if actor["role"] != "admin":
        raise HTTPException(403, "Chỉ quản trị viên được thực hiện thao tác này")
    return actor["uid"]


Admin = Annotated[str, Depends(administrator)]


def password_hash(password, salt):
    return hashlib.scrypt(
        password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=67108864
    )


def create(c, data, role="customer", branch_id=None):
    name = data.name.lower()
    if name == "admin" and role != "admin":
        raise HTTPException(409, "Tên này dành cho quản trị viên")
    if (
        branch_id
        and not c.execute("SELECT 1 FROM branches WHERE id=%s", (branch_id,)).fetchone()
    ):
        raise HTTPException(422, "Chi nhánh không tồn tại")
    salt = secrets.token_bytes(16)
    row = c.execute(
        f"""INSERT INTO accounts (uid,name,salt,digest,role,branch_id)
          VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING {columns}""",
        (uuid4().hex, name, salt, password_hash(data.password, salt), role, branch_id),
    ).fetchone()
    if not row:
        raise HTTPException(409, "Tên tài khoản đã tồn tại")
    return row


@router.post("/guest")
def guest():
    return issue("g-" + uuid4().hex)


@router.post("/register", status_code=201)
def register(data: Login):
    with db() as c:
        u = create(c, data)
    return issue(u["uid"])


@router.post("/login")
def login(data: Login):
    with db() as c:
        u = c.execute(
            "SELECT * FROM accounts WHERE name=%s", (data.name.lower(),)
        ).fetchone()
    if not u or not hmac.compare_digest(
        u["digest"], password_hash(data.password, u["salt"])
    ):
        raise HTTPException(401, "Sai tên đăng nhập hoặc mật khẩu")
    return issue(u["uid"])


@router.get("/branches")
def branches():
    with db() as c:
        return c.execute("SELECT * FROM branches ORDER BY id").fetchall()


@router.post("/branches", status_code=201)
def add_branch(data: Branch, actor: Admin):
    with db() as c:
        authorize_change(c, actor)
        row = c.execute(
            "INSERT INTO branches(name,address) VALUES (%s,%s) ON CONFLICT DO NOTHING RETURNING *",
            (data.name, data.address),
        ).fetchone()
        if not row:
            raise HTTPException(409, "Tên chi nhánh đã có")
        return row


@router.patch("/branches/{branch_id}")
def edit_branch(branch_id: int, data: Branch, actor: Admin):
    with db() as c:
        authorize_change(c, actor)
        if c.execute(
            "SELECT 1 FROM branches WHERE lower(name)=lower(%s) AND id<>%s",
            (data.name, branch_id),
        ).fetchone():
            raise HTTPException(409, "Tên chi nhánh đã có")
        row = c.execute(
            "UPDATE branches SET name=%s,address=%s WHERE id=%s RETURNING *",
            (data.name, data.address, branch_id),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Chi nhánh không tồn tại")
        return row


@router.delete("/branches/{branch_id}")
def delete_branch(branch_id: int, actor: Admin):
    with db() as c:
        authorize_change(c, actor)
        if not c.execute("SELECT 1 FROM branches WHERE id=%s", (branch_id,)).fetchone():
            raise HTTPException(404, "Chi nhánh không tồn tại")
        if c.execute(
            "SELECT 1 FROM accounts WHERE branch_id=%s LIMIT 1", (branch_id,)
        ).fetchone():
            raise HTTPException(409, "Hãy chuyển nhân viên sang chi nhánh khác trong mục Tài khoản trước khi xóa.")

        # Checkout takes the shared side of this lock before reading the branch.
        c.execute("SELECT pg_advisory_xact_lock(87982, %s)", (branch_id,))
        base = os.getenv("ORDERS_URL", "http://orders:8000")
        response = httpx.get(
            f"{base}/internal/branches/{branch_id}/active-orders", timeout=5, trust_env=False
        )
        response.raise_for_status()
        if response.json()["active"]:
            raise HTTPException(409, "Chi nhánh còn đơn đang xử lý. Hãy hoàn tất các đơn trước khi xóa.")
        c.execute("DELETE FROM branches WHERE id=%s", (branch_id,))
    return {"deleted": True}


@router.get("/users")
def accounts(actor: Admin):
    with db() as c:
        return c.execute(
            f"SELECT {columns} FROM accounts ORDER BY created DESC"
        ).fetchall()


def authorize_change(c, actor):
    # Serialize mutations and recheck privileges after acquiring the lock.
    c.execute("SELECT pg_advisory_xact_lock(87981)")
    if not c.execute(
        "SELECT 1 FROM accounts WHERE uid=%s AND role='admin'", (actor,)
    ).fetchone():
        raise HTTPException(403, "Quyền quản trị đã thay đổi")


@router.post("/users", status_code=201)
def add_account(data: Account, actor: Admin):
    with db() as c:
        authorize_change(c, actor)
        u = create(c, data, data.role, data.branch_id)
        c.execute(
            "INSERT INTO account_events(actor,target,action) VALUES (%s,%s,%s)",
            (actor, u["uid"], "create:" + data.role),
        )
        return u


def check_target(c, actor, uid):
    authorize_change(c, actor)
    if actor == uid:
        raise HTTPException(409, "Không thể tự xóa hoặc đổi quyền của chính mình")
    if not c.execute("SELECT 1 FROM accounts WHERE uid=%s", (uid,)).fetchone():
        raise HTTPException(404, "Tài khoản không tồn tại")


@router.patch("/users/{uid}")
def update_access(uid: str, data: Access, actor: Admin):
    with db() as c:
        check_target(c, actor, uid)
        if (
            data.branch_id
            and not c.execute(
                "SELECT 1 FROM branches WHERE id=%s", (data.branch_id,)
            ).fetchone()
        ):
            raise HTTPException(422, "Chi nhánh không tồn tại")
        row = c.execute(
            f"UPDATE accounts SET role=%s,branch_id=%s WHERE uid=%s RETURNING {columns}",
            (data.role, data.branch_id, uid),
        ).fetchone()
        c.execute(
            "INSERT INTO account_events(actor,target,action) VALUES (%s,%s,%s)",
            (actor, uid, f"role:{data.role}:{data.branch_id}"),
        )
        return row


@router.delete("/users/{uid}")
def remove(uid: str, actor: Admin):
    with db() as c:
        check_target(c, actor, uid)
        c.execute("DELETE FROM accounts WHERE uid=%s", (uid,))
        c.execute(
            "INSERT INTO account_events(actor,target,action) VALUES (%s,%s,'delete')",
            (actor, uid),
        )
    return {"deleted": True}
