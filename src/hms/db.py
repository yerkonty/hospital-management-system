import os
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

load_dotenv()
database_url = os.getenv("DATABASE_URL")


def get_conn():
    return psycopg.connect(database_url, row_factory=dict_row)


def query(sql, params=None):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            if cur.description:
                return cur.fetchall()
            return []


@contextmanager
def transaction():
    # several statements on one connection: if any of them fails, the
    # "with get_conn()" block rolls everything back, otherwise it commits.
    with get_conn() as conn:
        with conn.cursor() as cur:
            yield cur
