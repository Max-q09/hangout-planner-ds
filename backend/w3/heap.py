"""Array-backed min-heap for routing and top-k scoring."""
class MinHeap:
    def __init__(self):
        self.a = []

    def __len__(self):
        return len(self.a)

    def push(self, item):
        i = len(self.a)
        self.a.append(item)
        while i:
            parent = (i - 1) // 2
            if self.a[parent] <= item:
                break
            self.a[i] = self.a[parent]
            i = parent
        self.a[i] = item

    def peek(self):
        if not self.a:
            raise IndexError("empty heap")
        return self.a[0]

    def pop(self):
        result = self.peek()
        last = self.a.pop()
        n = len(self.a)
        if n:
            i = 0
            while 2*i + 1 < n:
                j = 2*i + 1
                if j+1 < n and self.a[j+1] < self.a[j]:
                    j += 1
                if last <= self.a[j]:
                    break
                self.a[i] = self.a[j]
                i = j
            self.a[i] = last
        return result


