from hms.db import query

SUPPLY_COLUMNS = "supply_id, name, unit, stock_qty, reorder_level, stock_qty <= reorder_level as is_low"


def all_supplies():
    return query(f"select {SUPPLY_COLUMNS} from supply order by stock_qty - reorder_level, name")


def supply_row(supply_id):
    rows = query(f"select {SUPPLY_COLUMNS} from supply where supply_id = %s", (supply_id,))
    return rows[0] if rows else None


def add_supply(name, unit, stock_qty, reorder_level):
    return query(f"""
        insert into supply (name, unit, stock_qty, reorder_level)
        values (%s, %s, %s, %s)
        returning {SUPPLY_COLUMNS}
    """, (name, unit, stock_qty, reorder_level))[0]


def adjust_supply(supply_id, delta):
    # the check (stock_qty >= 0) rejects a use larger than the stock, and the
    # trigger trg_low_supply (R19) sends the low-stock notifications.
    rows = query(f"""
        update supply set stock_qty = stock_qty + %s
        where supply_id = %s
        returning {SUPPLY_COLUMNS}
    """, (delta, supply_id))
    return rows[0] if rows else None


def set_reorder_level(supply_id, level):
    rows = query(f"""
        update supply set reorder_level = %s
        where supply_id = %s
        returning {SUPPLY_COLUMNS}
    """, (level, supply_id))
    return rows[0] if rows else None


def low_supply_count():
    return query("select count(*) as n from supply where stock_qty <= reorder_level")[0]["n"]
