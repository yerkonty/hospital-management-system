from hms.ds.hash_table import HashTable
from hms.ds.min_heap import MinHeap
from hms.ds.trie import Trie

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

def test_min_heap():
        heap = MinHeap()
        assert heap.is_empty()

        for number in [5, 3, 9, 1, 7, 2, 8]:
            heap.push(number, f"item {number}")
        assert len(heap) == 7
        assert heap.peek() == (1, "item 1")

        result = []
        while not heap.is_empty():
            priority, value = heap.pop()
            result.append(priority)
        assert result == [1, 2, 3, 5, 7, 8, 9]

        try:
            heap.pop()
            assert False, "pop from empty heap must raise IndexError"
        except IndexError:
            pass

        medicines = MinHeap()
        medicines.push(120, {"name": "Paracetamol"})
        medicines.push(2, {"name": "Amlodipine"})
        medicines.push(10, {"name": "Tramadol"})
        stock, medicine = medicines.pop()
        assert stock == 2 and medicine["name"] == "Amlodipine"

        print("MinHeap: all tests passed")    

def test_trie():
    trie = Trie()
    trie.insert("Paracetamol", "Paracetamol")
    trie.insert("Pantoprazole", "Pantoprazole")
    trie.insert("Amlodipine", "Amlodipine")
    trie.insert("Para", "Para")

    assert sorted(trie.starts_with("pa")) == ["Pantoprazole", "Para", "Paracetamol"]
    assert sorted(trie.starts_with("PARA")) == ["Para", "Paracetamol"]
    assert trie.starts_with("xyz") == []

    assert trie.contains("para") is True
    assert trie.contains("parac") is False
    assert len(trie) == 4

    trie.insert("Aliev Bobur", {"id": 1})
    trie.insert("Aliev Bobur", {"id": 2})
    ids = sorted(v["id"] for v in trie.starts_with("aliev"))
    assert ids == [1, 2]

    for i in range(20):
        trie.insert(f"test{i}", i)
    assert len(trie.starts_with("test", limit=5)) == 5

    first, second = {"id": 1}, {"id": 2}
    trie2 = Trie()
    trie2.insert("aliev", first)
    trie2.insert("aliev", second)
    assert trie2.remove("aliev", {"id": 1}) is False, "remove matches by identity, not equality"
    assert trie2.remove("aliev", second) is True
    assert trie2.starts_with("ali") == [first], "other values under the same word stay"
    assert second not in trie2.starts_with("aliev")
    assert len(trie2) == 1
    assert trie2.remove("aliev", second) is False
    assert trie2.remove("zzz", first) is False

    print("Trie: all tests passed")  

if __name__ == "__main__":
    test_hash_table()
    test_min_heap() 
    test_trie()     