class HashTable:
    def __init__(self, capacity=8):
        self.capacity=capacity
        self.size=0
        self.buckets =[[] for _ in range (capacity)]

    def _hash(self,key):
        h=0
        for ch in str(key):
            h=h*31+ord(ch)
        return h%self.capacity

    def put(self,key,value):
        bucket=self.buckets[self._hash(key)]
        for pair in bucket:
            if pair[0] == key:
                pair[1] = value
                return

        bucket.append([key, value])
        self.size += 1
        if self.size / self.capacity > 0.75:
            self._resize()

    def get(self, key, default=None):
        bucket = self.buckets[self._hash(key)]
        for pair in bucket:
            if pair[0] == key:
                return pair[1]
        return default

    def remove(self, key):
        bucket = self.buckets[self._hash(key)]
        for i, pair in enumerate(bucket):
            if pair[0] == key:
                bucket.pop(i)
                self.size -= 1
                return True
        return False

    def contains(self, key):
        bucket = self.buckets[self._hash(key)]
        for pair in bucket:
            if pair[0] == key:
                return True
        return False

    def _resize(self):
        old_buckets = self.buckets
        self.capacity*=2
        self.buckets=[[] for _ in range(self.capacity)]
        self.size=0
        for bucket in old_buckets:
            for key, value in bucket:
                self.put(key, value)

    def items(self):
        result=[]
        for bucket in self.buckets:
            for key, value in bucket:
                result.append((key, value))
        return result

    def __len__(self):
        return self.size
