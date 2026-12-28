from common import db
from fastapi import APIRouter
from pydantic import BaseModel, PositiveInt

router = APIRouter()


class Payment(BaseModel):
    amount: PositiveInt
    decline: bool


def init():
    with db() as c:
        c.execute(
            "CREATE TABLE IF NOT EXISTS charges (oid text PRIMARY KEY, amount bigint, paid boolean)"
        )


@router.post("/internal/charge/{oid}")
def charge(oid: str, data: Payment):
    with db() as c:
        c.execute(
            "INSERT INTO charges VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
            (oid, data.amount, not data.decline),
        )
        return c.execute("SELECT paid FROM charges WHERE oid=%s", (oid,)).fetchone()
