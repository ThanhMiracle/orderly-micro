import os

import psycopg
from psycopg.rows import dict_row

SERVICE = "products"
OWNER = "products"


def db():
    return psycopg.connect(
        host=os.getenv("PGHOST", "postgres"),
        dbname=os.getenv("PGDATABASE", "orderly"),
        user=OWNER,
        password=os.getenv("PGPASSWORD", "local_" + OWNER),
        connect_timeout=4,
        row_factory=dict_row,
    )
