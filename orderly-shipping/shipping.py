from common import db
from fastapi import APIRouter

router = APIRouter()


def init():
    with db() as c:
        c.execute(
            "CREATE TABLE IF NOT EXISTS parcels (oid text PRIMARY KEY, tracking text UNIQUE, destination text)"
        )


@router.get("/api/shipping/rates")
def rates():
    return {"standard": 15000, "express": 25000, "pickup": 0}


@router.post("/internal/ship/{oid}")
def ship(oid: str, data: dict[str, str]):
    with db() as c:
        c.execute(
            "INSERT INTO parcels VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
            (oid, "VN-" + oid[:12].upper(), data["address"]),
        )
        return c.execute("SELECT tracking FROM parcels WHERE oid=%s", (oid,)).fetchone()
