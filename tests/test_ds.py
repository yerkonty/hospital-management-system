import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ds.hash_table import HashTable

def test_hash_table():
    table = HashTable()

    table.put("aliev@hospital.uz", {"role": "doctor", "id": 1})
    table.put("patient5@mail.uz", {"role": "patient", "id": 5})
    assert table.get("aliev@hospital.uz")["id"] == 1
    assert table.get("patient5@mail.uz")["role"] == "patient"

    assert table.get("nobody@mail.uz") is None

    table.put("aliev@hospital.uz", {"role": "doctor", "id": 99})
    assert table.get("aliev@hospital.uz")["id"] == 99
    assert len(table) == 2

    assert table.remove("patient5@mail.uz") is True
    assert table.contains("patient5@mail.uz") is False
    assert table.remove("patient5@mail.uz") is False
    assert len(table) == 1

    for i in range(100):
        table.put(i, f"patient {i}")
    assert table.capacity > 8
    for i in range(100):
        assert table.get(i) == f"patient {i}"

    print("HashTable: all tests passed")


if __name__ == "__main__":
    test_hash_table()