from pathlib import Path

from hms.db import get_conn

import seed

SCHEMA = Path(__file__).resolve().parent.parent / "sql" / "schema.sql"


def main():
    with get_conn() as conn:
        conn.execute(SCHEMA.read_text(encoding="utf-8"))
    print("Schema created from", SCHEMA.name)
    seed.main()


if __name__ == "__main__":
    main()
