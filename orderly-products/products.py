import base64
import binascii
import logging
import os
from typing import Literal
from uuid import UUID, uuid4

import httpx
import media
import redis
from botocore.exceptions import ClientError
from common import db
from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from redis.backoff import NoBackoff
from redis.retry import Retry

router = APIRouter(prefix="/api/products")
events = redis.Redis(
    password=os.getenv("REDIS_PASSWORD"),
    host=os.getenv("REDIS_HOST", "redis"),
    socket_connect_timeout=0.5,
    socket_timeout=0.5,
    retry=Retry(NoBackoff(), 0),
)


def publish_catalog():
    # The transaction is already committed. Clients can reconcile a missed signal.
    try:
        events.publish("menu:catalog", "changed")
    except redis.RedisError:
        logging.getLogger(__name__).warning("Redis catalog signal failed", exc_info=True)


catalog = [
    ("Burger gà giòn", "Món chính", 59000, "Gà chiên, phô mai, dưa chuột muối"),
    ("Cơm sườn trứng", "Món chính", 65000, "Sườn nướng, trứng ốp la, đồ chua"),
    ("Matcha latte", "Đồ uống", 45000, "Trà xanh, sữa tươi, đá viên"),
    ("Pasta cà chua", "Món chính", 72000, "Sốt cà chua, húng quế, parmesan"),
    ("Croissant bơ", "Bánh ngọt", 32000, "Bánh sừng bò ngàn lớp"),
    ("Poke cá hồi", "Món chính", 99000, "Cá hồi, bơ, đậu nành Nhật"),
    ("Cà phê sữa đá", "Đồ uống", 29000, "Cà phê phin và sữa đặc"),
    ("Trà đào", "Đồ uống", 39000, "Trà đen, đào vàng, bạc hà"),
    ("Cheesecake Basque", "Bánh ngọt", 49000, "Phô mai nướng, mâm xôi"),
]


class Product(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=2, max_length=80)
    category: Literal["Món chính", "Đồ uống", "Bánh ngọt"]
    price: int = Field(strict=True, gt=0, le=999999999)
    description: str = Field(default="", max_length=240)
    available: bool = True
    image: str | None = Field(default=None, max_length=900000)


class Edit(Product):
    revision: int = Field(gt=0)


class Availability(BaseModel):
    model_config = ConfigDict(extra="forbid")
    available: bool
    revision: int = Field(gt=0)


def admin(authorization: str = Header("")):
    url = os.getenv("AUTH_URL", "http://auth:8000") + "/api/auth/me"
    result = httpx.get(url, headers={"Authorization": authorization}, trust_env=False)
    if result.status_code == 401:
        raise HTTPException(401, "Phiên đăng nhập không còn hợp lệ")
    result.raise_for_status()
    if result.json()["role"] != "admin":
        raise HTTPException(403, "Chỉ quản trị viên được sửa thực đơn")


def init():
    with db() as c:
        first_run = c.execute("SELECT to_regclass('products') IS NULL AS new").fetchone()["new"]
        c.execute(
            "CREATE TABLE IF NOT EXISTS products (id int PRIMARY KEY, name text, category text, price int, description text)"
        )
        c.execute("""ALTER TABLE products
            ADD COLUMN IF NOT EXISTS available boolean NOT NULL DEFAULT true,
            ADD COLUMN IF NOT EXISTS revision int NOT NULL DEFAULT 1,
            ADD COLUMN IF NOT EXISTS photo_id text""")
        c.execute("CREATE TABLE IF NOT EXISTS photos (id uuid PRIMARY KEY, content bytea NOT NULL)")
        c.execute("CREATE SEQUENCE IF NOT EXISTS product_ids START WITH 10")
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS product_name ON products(lower(name))")
        if first_run:
            for i, p in enumerate(catalog, 1):
                c.execute(
                    """INSERT INTO products(id,name,category,price,description)
                       VALUES (%s,%s,%s,%s,%s)""",
                    (i, *p),
                )
    media.put_catalog()


@router.get("")
def listing():
    with db() as c:
        return c.execute("SELECT * FROM products ORDER BY id").fetchall()


def photo(c, image):
    # None keeps the current image. An empty string selects the category icon.
    if not image:
        return image
    try:
        raw = base64.b64decode(image, validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(422, "Ảnh món không hợp lệ")
    if not raw.startswith(b"\xff\xd8\xff") or not raw.endswith(b"\xff\xd9"):
        raise HTTPException(422, "Ảnh món không hợp lệ")
    # Never overwrite an image referenced by an earlier order.
    key = uuid4()
    c.execute("INSERT INTO photos VALUES (%s,%s)", (key, raw))
    return str(key)


@router.get("/photos/{key}")
def product_photo(key: UUID):
    with db() as c:
        row = c.execute("SELECT content FROM photos WHERE id=%s", (key,)).fetchone()
    if not row:
        raise HTTPException(404, "Không tìm thấy ảnh")
    return Response(row["content"], media_type="image/jpeg", headers={
        "Cache-Control": "public, max-age=31536000, immutable",
        "X-Content-Type-Options": "nosniff",
    })


@router.post("", status_code=201, dependencies=[Depends(admin)])
def add(data: Product):
    with db() as c:
        row = c.execute(
            """INSERT INTO products(id,name,category,price,description,available,photo_id)
               VALUES (nextval('product_ids'),%s,%s,%s,%s,%s,%s)
               ON CONFLICT DO NOTHING RETURNING *""",
            (data.name, data.category, data.price, data.description,
             data.available, photo(c, data.image)),
        ).fetchone()
        if not row:
            raise HTTPException(409, "Tên món đã có trong thực đơn")
    publish_catalog()
    return row


@router.patch("/{pid}", dependencies=[Depends(admin)])
def update(pid: int, data: Edit | Availability):
    with db() as c:
        # Shared with checkout so an order uses one committed version of the menu.
        c.execute("SELECT pg_advisory_xact_lock(87983)")
        row = c.execute("SELECT * FROM products WHERE id=%s", (pid,)).fetchone()
        if not row:
            raise HTTPException(404, "Không tìm thấy món")
        if data.revision != row["revision"]:
            raise HTTPException(409, "Món vừa thay đổi. Hãy đóng và mở lại để sửa.")
        if isinstance(data, Edit):
            if c.execute(
                "SELECT 1 FROM products WHERE lower(name)=lower(%s) AND id<>%s",
                (data.name, pid),
            ).fetchone():
                raise HTTPException(409, "Tên món đã có trong thực đơn")
            row.update(data.model_dump(exclude={"image"}))
            if data.image is not None:
                row["photo_id"] = photo(c, data.image)
        row["available"] = data.available
        updated = c.execute(
            """UPDATE products SET name=%(name)s,category=%(category)s,price=%(price)s,
               description=%(description)s,available=%(available)s,photo_id=%(photo_id)s,
               revision=revision+1 WHERE id=%(id)s RETURNING *""",
            row,
        ).fetchone()
    publish_catalog()
    return updated


@router.delete("/{pid}", dependencies=[Depends(admin)])
def delete_product(pid: int, revision: int | None = None):
    with db() as c:
        # Checkout holds the shared lock until its pending order is committed.
        c.execute("SELECT pg_advisory_xact_lock(87983)")
        row = c.execute("SELECT revision FROM products WHERE id=%s", (pid,)).fetchone()
        if not row:
            raise HTTPException(404, "Món không còn trong thực đơn")
        if revision is not None and revision != row["revision"]:
            raise HTTPException(409, "Thông tin món vừa thay đổi. Hãy kiểm tra lại trước khi xóa.")
        base = os.getenv("ORDERS_URL", "http://orders:8000")
        response = httpx.get(f"{base}/internal/products/{pid}/pending", timeout=5, trust_env=False)
        response.raise_for_status()
        if response.json()["pending"]:
            raise HTTPException(409, "Có đơn đang thanh toán món này. Hãy thử lại sau khi thanh toán kết thúc.")
        # Historical lines reference immutable photos and retain their names and prices.
        c.execute("DELETE FROM products WHERE id=%s", (pid,))
    publish_catalog()
    return {"deleted": True}


@router.get("/catalog.png")
def image():
    try:
        data = media.get("products/catalog.png")
    except ClientError:
        media.put_catalog()
        data = media.get("products/catalog.png")
    return Response(
        data, media_type="image/png", headers={"Cache-Control": "public, max-age=3600"}
    )
