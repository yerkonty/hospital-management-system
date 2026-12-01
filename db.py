import os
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
