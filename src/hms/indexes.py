"""In-memory indexes built from PostgreSQL when the app starts.

PostgreSQL stays the source of truth. These structures are a fast read
layer: every write goes to the database first and then updates the
matching index, so both always agree.
"""
from hms.db import query
from hms.ds.hash_table import HashTable
from hms.ds.trie import Trie

users = HashTable()           # email -> user, used by login, O(1)
patients = HashTable()        # patient_id -> patient row, O(1)
medicines = HashTable()       # medicine_id -> medicine row, O(1)
patient_names = Trie()        # word of a name -> patient rows, prefix search O(L)
medicine_names = Trie()       # medicine name -> medicine row, prefix search O(L)


def build():
    # inactive staff stay in the table, so their email still counts as taken;
    # login refuses them.
    for row in query("select staff_id as id, full_name, email, password_hash, role, is_active "
                     "from staff"):
        add_user(row)

    for row in query("select doctor_id as id, full_name, email, password_hash, "
                     "'doctor' as role from doctor"):
        add_user(row)

    for row in query("select patient_id, full_name, birth_date, gender, phone, email, "
                     "password_hash from patient"):
        add_patient(row)

    for row in query("select medicine_id, name, form, stock_qty, unit_price from medicine"):
        add_medicine(row)


def add_user(row):
    users.put(row["email"].lower(), row)


def add_patient(row):
    patients.put(row["patient_id"], row)
    for word in row["full_name"].split():
        patient_names.insert(word, row)
    if row["email"]:
        add_user({
            "id": row["patient_id"],
            "full_name": row["full_name"],
            "email": row["email"],
            "password_hash": row["password_hash"],
            "role": "patient",
        })


def update_patient(old_row, new_row):
    # a renamed patient must disappear from the old words of the trie,
    # and a changed email must leave the login table.
    patients.remove(old_row["patient_id"])
    for word in old_row["full_name"].split():
        patient_names.remove(word, old_row)
    if old_row["email"] and old_row["email"] != new_row["email"]:
        users.remove(old_row["email"].lower())
    add_patient(new_row)


def add_medicine(row):
    medicines.put(row["medicine_id"], row)
    medicine_names.insert(row["name"], row)


def search_patients(text, limit=10):
    words = text.lower().split()
    if not words:
        return []
    candidates = patient_names.starts_with(words[0], limit=500)
    seen = HashTable()
    result = []
    for row in candidates:
        if seen.contains(row["patient_id"]):
            continue
        seen.put(row["patient_id"], True)
        name_words = row["full_name"].lower().split()
        if all(any(n.startswith(w) for n in name_words) for w in words[1:]):
            result.append(row)
    result.sort(key=lambda r: r["full_name"])
    return result[:limit]


def search_medicines(text, limit=8):
    text = text.strip()
    if not text:
        return []
    result = medicine_names.starts_with(text, limit=limit)
    result.sort(key=lambda r: r["name"])
    return result
