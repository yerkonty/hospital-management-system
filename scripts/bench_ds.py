import sys, time, random, string
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "src"))
from hms.ds.hash_table import HashTable
from hms.ds.min_heap import MinHeap
from hms.ds.trie import Trie

random.seed(1)

def rt(f, n=1):
    t = time.perf_counter()
    for _ in range(n):
        f()
    return (time.perf_counter() - t) / n * 1e6  # microseconds per call

def word():
    return "".join(random.choices(string.ascii_lowercase, k=random.randint(5, 9)))

print("== lookup by key: HashTable vs list scan vs dict (microseconds per lookup)")
for n in (200, 5000, 50000):
    keys = [f"user{i}@mail.uz" for i in range(n)]
    ht = HashTable()
    for k in keys:
        ht.put(k, k)
    lst = [(k, k) for k in keys]
    d = {k: k for k in keys}
    target = keys[-1]
    def scan():
        for k, v in lst:
            if k == target:
                return v
    reps = 2000 if n <= 5000 else 200
    print(n, "HashTable %.2f" % rt(lambda: ht.get(target), reps),
          "list-scan %.2f" % rt(scan, reps), "dict %.2f" % rt(lambda: d[target], reps),
          "| capacity", ht.capacity, "load %.2f" % (ht.size / ht.capacity),
          "max chain", max(len(b) for b in ht.buckets))

print("== prefix search: Trie vs list filter (microseconds per search, limit=10)")
for n in (200, 5000, 50000):
    words = [word() for _ in range(n)]
    tr = Trie()
    for w in words:
        tr.insert(w, w)
    prefix = words[n // 2][:3]
    reps = 500 if n <= 5000 else 50
    def flt():
        out = []
        for w in words:
            if w.startswith(prefix):
                out.append(w)
                if len(out) >= 10:
                    break
        return out
    def flt_all():
        return [w for w in words if w.startswith(prefix)][:10]
    print(n, "Trie %.2f" % rt(lambda: tr.starts_with(prefix, limit=10), reps),
          "list-filter(all) %.2f" % rt(flt_all, reps))

print("== top-5 smallest: MinHeap vs sorted()[:5] (microseconds)")
for n in (200, 5000, 50000):
    data = [random.randint(0, 1000) for _ in range(n)]
    def heap5():
        h = MinHeap()
        for x in data:
            h.push(x, x)
        return [h.pop()[1] for _ in range(5)]
    def srt5():
        return sorted(data)[:5]
    reps = 200 if n <= 5000 else 10
    print(n, "MinHeap(push all, pop 5) %.1f" % rt(heap5, reps), "sorted()[:5] %.1f" % rt(srt5, reps))

print("== queue: pop all from heap vs sort (n=2000 emergency queue)")
data = [(random.randint(1, 5), i) for i in range(2000)]
def heap_all():
    h = MinHeap()
    for x in data:
        h.push(x, x)
    return [h.pop() for _ in range(len(data))]
print("heap push+pop all %.0f us" % rt(heap_all, 20), "sorted %.0f us" % rt(lambda: sorted(data), 20))
