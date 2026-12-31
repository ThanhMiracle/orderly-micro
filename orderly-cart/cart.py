import json
import os
from typing import Annotated
from uuid import uuid4

import redis
from common import call, user
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

router = APIRouter()
cache = redis.Redis(
    password=os.getenv("REDIS_PASSWORD"),
    host=os.getenv("REDIS_HOST", "redis"),
    decode_responses=True,
    socket_timeout=4,
    socket_connect_timeout=3,
)


def init():
    cache.ping()


class Change(BaseModel):
    qty: int = Field(ge=0, le=20)
    branch_id: int | None = Field(default=None, gt=0)


def snapshot(uid):
    key = "cart:" + uid
    empty = {"items": {}, "version": ""}
    for _ in range(5):
        raw = cache.get(key)
        if not raw:
            return empty
        cart = json.loads(raw)
        if not cart["items"]:
            return cart
        # Prune deleted items on access, including carts that were offline during
        # deletion. Temporarily sold-out items are still present in the catalog.
        active = {str(p["id"]) for p in call("products", "/api/products")}
        items = {pid: qty for pid, qty in cart["items"].items() if pid in active}
        if items == cart["items"]:
            return cart
        with cache.pipeline() as p:
            try:
                p.watch(key)
                if p.get(key) != raw:
                    continue
                updated = {"items": items, "version": uuid4().hex} if items else empty
                p.multi()
                if items:
                    p.set(key, json.dumps(updated))
                else:
                    p.delete(key)
                p.execute()
                return updated
            except redis.WatchError:
                continue
    raise HTTPException(409, "Giỏ hàng vừa thay đổi. Vui lòng thử lại.")


@router.get("/api/cart")
def view(uid: Annotated[str, Depends(user)]):
    return snapshot(uid)


@router.get("/internal/cart/{uid}")
def internal_view(uid: str):
    return snapshot(uid)


@router.put("/api/cart/{pid}")
def edit(pid: int, data: Change, uid: Annotated[str, Depends(user)]):
    if data.qty:
        path = "/api/inventory"
        if data.branch_id is not None:
            path += f"?branch_id={data.branch_id}"
        stock = call("inventory", path)
        if str(pid) not in stock:
            raise HTTPException(404, "Không tìm thấy sản phẩm")
        available = stock[str(pid)]
    key = "cart:" + uid
    with cache.pipeline() as p:
        for _ in range(5):
            try:
                p.watch(key)
                items = json.loads(p.get(key) or '{"items":{}}')["items"]
                if data.qty:
                    if data.qty > items.get(str(pid), 0) and not available:
                        raise HTTPException(409, "Món này đã hết hàng")
                    items[str(pid)] = data.qty
                else:
                    items.pop(str(pid), None)
                updated = {"items": items, "version": uuid4().hex}
                p.multi()
                p.set(key, json.dumps(updated))
                p.execute()
                return updated
            except redis.WatchError:
                continue
    raise HTTPException(409, "Giỏ hàng đã thay đổi, vui lòng thử lại")


@router.post("/internal/clear/{uid}/{version}")
def clear(uid: str, version: str):
    # Never erase changes made after checkout.
    return cache.eval(
        """
    local v = redis.call('get', KEYS[1])
    if v and cjson.decode(v).version == ARGV[1] then
        return redis.call('del', KEYS[1])
    end
    return 0
    """,
        1,
        "cart:" + uid,
        version,
    )
