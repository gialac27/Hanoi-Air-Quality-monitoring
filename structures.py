"""
structures.py - Data structures layer: hand-built abstract data types.

Queue        : FIFO on a circular buffer. New readings wait here in arrival order.
Stack        : LIFO on a bounded circular buffer. Alert history, newest on top;
               when full, the OLDEST alert is overwritten.
StationIndex : hash table (Python dict), station ID -> that station's readings.
"""


class Queue:
    """First in, first out. enqueue and dequeue are O(1)."""

    def __init__(self, capacity=1024):
        self.buffer = [None] * capacity
        self.head = 0        # position of the next item to remove
        self.tail = 0        # position where the next item is added
        self.count = 0

    def enqueue(self, item):
        if self.count == len(self.buffer):
            self._grow()
        self.buffer[self.tail] = item
        self.tail = (self.tail + 1) % len(self.buffer)    # wrap around
        self.count += 1

    def dequeue(self):
        if self.count == 0:
            return None
        item = self.buffer[self.head]
        self.buffer[self.head] = None
        self.head = (self.head + 1) % len(self.buffer)
        self.count -= 1
        return item

    def _grow(self):
        """Double the array, copying items in queue order (rare, so O(1) on average)."""
        old = self.buffer
        self.buffer = [old[(self.head + i) % len(old)] for i in range(self.count)] + [None] * len(old)
        self.head, self.tail = 0, self.count

    def is_empty(self):
        return self.count == 0


class Stack:
    """Last in, first out. When full, push() overwrites the oldest item. All O(1)."""

    def __init__(self, capacity=5000):
        self.buffer = [None] * capacity
        self.top = 0         # position where the next push goes
        self.count = 0

    def push(self, item):
        self.buffer[self.top] = item
        self.top = (self.top + 1) % len(self.buffer)
        if self.count < len(self.buffer):
            self.count += 1
            return True
        return False         # stack was full: the oldest item was overwritten

    def pop(self):
        if self.count == 0:
            return None
        self.top = (self.top - 1) % len(self.buffer)
        item = self.buffer[self.top]
        self.buffer[self.top] = None
        self.count -= 1
        return item

    def peek(self):
        return None if self.count == 0 else self.buffer[(self.top - 1) % len(self.buffer)]

    def iterate_top_down(self, limit=None):
        """Newest first, without removing anything."""
        n = self.count if limit is None else min(limit, self.count)
        return [self.buffer[(self.top - 1 - i) % len(self.buffer)] for i in range(n)]

    def size(self):
        return self.count

    def clear(self):
        self.__init__(len(self.buffer))


class StationIndex:
    """Hash table: station ID -> list of that station's readings."""

    def __init__(self):
        self.table = {}

    def add(self, reading):                  # O(1) average
        self.table.setdefault(reading.location_id, []).append(reading)

    def get(self, location_id):              # O(1) average
        return self.table.get(location_id, [])

    def station_ids(self):
        return list(self.table.keys())
