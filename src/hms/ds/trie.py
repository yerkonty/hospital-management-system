from hms.ds.hash_table import HashTable


class TrieNode:
    def __init__(self):
        self.children = HashTable(capacity=4)
        self.values = []


class Trie:
    def __init__(self):
        self.root = TrieNode()
        self.size = 0

    def insert(self, word, value):
        node = self.root
        for ch in word.lower():
            child = node.children.get(ch)
            if child is None:
                child = TrieNode()
                node.children.put(ch, child)
            node = child
        node.values.append(value)
        self.size += 1

    def _find_node(self, prefix):
        node = self.root
        for ch in prefix.lower():
            node = node.children.get(ch)
            if node is None:
                return None
        return node

    def remove(self, word, value):
        node = self._find_node(word)
        if node is None:
            return False
        for i, stored in enumerate(node.values):
            if stored is value:
                del node.values[i]
                self.size -= 1
                return True
        return False

    def contains(self, word):
        node = self._find_node(word)
        return node is not None and len(node.values) > 0

    def starts_with(self, prefix, limit=10):
        node = self._find_node(prefix)
        if node is None:
            return []
        result = []
        self._collect(node, result, limit)
        return result

    def _collect(self, node, result, limit):
        for value in node.values:
            if len(result) >= limit:
                return
            result.append(value)
        for ch, child in node.children.items():
            if len(result) >= limit:
                return
            self._collect(child, result, limit)

    def __len__(self):
        return self.size