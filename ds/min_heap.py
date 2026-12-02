class MinHeap:
    def __init__(self):
        self.items = []

    def push(self, priority, value):
        self.items.append([priority, value])
        self._sift_up(len(self.items) - 1)

    def pop(self):
        if not self.items:
            raise IndexError("pop from empty heap")
        self._swap(0, len(self.items) - 1)
        priority, value = self.items.pop()
        if self.items:
            self._sift_down(0)
        return priority, value

    def peek(self):
        if not self.items:
            raise IndexError("peek from empty heap")
        return self.items[0][0], self.items[0][1]

    def is_empty(self):
        return len(self.items) == 0

    def __len__(self):
        return len(self.items)

    def _sift_up(self, i):
        while i > 0:
            parent = (i - 1) // 2
            if self.items[i][0] < self.items[parent][0]:
                self._swap(i, parent)
                i = parent
            else:
                break

    def _sift_down(self, i):
        n = len(self.items)
        while True:
            left = 2 * i + 1
            right = 2 * i + 2
            smallest = i
            if left < n and self.items[left][0] < self.items[smallest][0]:
                smallest = left
            if right < n and self.items[right][0] < self.items[smallest][0]:
                smallest = right
            if smallest == i:
                break
            self._swap(i, smallest)
            i = smallest

    def _swap(self, i, j):
        self.items[i], self.items[j] = self.items[j], self.items[i]