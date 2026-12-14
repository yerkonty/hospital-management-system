from pathlib import Path

from psycopg import sql

from hms.db import get_conn

import seed

SCHEMA = Path(__file__).resolve().parent.parent / "sql" / "schema.sql"


def main():
    with get_conn() as conn:
        conn.execute(SCHEMA.read_text(encoding="utf-8"))
        # the seed mixes Python's date.today() with SQL current_date, so both must agree on the day
        name = conn.execute("select current_database()").fetchone()["current_database"]
        conn.execute(sql.SQL("alter database {} set timezone to 'Asia/Tashkent'").format(sql.Identifier(name)))
    print("Schema created from", SCHEMA.name)
    seed.main()


if __name__ == "__main__":
    main()
