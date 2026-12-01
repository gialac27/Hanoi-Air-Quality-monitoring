"""
sorting.py - Algorithms layer: sorting, written from scratch.

quick_sort : O(N log N) on average, in place, not stable. Pivot = median of
             three RANDOM items, so no input order can make it slow every time.
             Chosen because it was fastest in the benchmark.

Missing values (None) always sort LAST, in both directions.
"""
import random

from models import get_key


def compare(a, b, key, descending=False):
    """Negative: a goes first. Zero: equal. Positive: b goes first."""
    va, vb = get_key(a, key), get_key(b, key)
    if va is None and vb is None:
        return 0
    if va is None:
        return 1
    if vb is None:
        return -1
    if va == vb:
        return 0
    if descending:
        return -1 if va > vb else 1
    return -1 if va < vb else 1


def is_sorted(arr, key, descending=False):
    return all(compare(arr[i], arr[i + 1], key, descending) <= 0 for i in range(len(arr) - 1))


# ---------------- Quick sort ----------------
pivot_rng = random.Random(42)           # fixed seed: the same choices every run


def quick_sort(data, key, descending=False):
    arr = list(data)
    _quick_sort(arr, 0, len(arr) - 1, key, descending)
    return arr


def _quick_sort(arr, lo, hi, key, descending):
    while lo < hi:
        if hi - lo < 16:
            _insertion_sort(arr, lo, hi, key, descending)
            return
        p = _partition(arr, lo, hi, key, descending)
        if p - lo < hi - p:                         # recurse on the smaller side
            _quick_sort(arr, lo, p - 1, key, descending); lo = p + 1
        else:
            _quick_sort(arr, p + 1, hi, key, descending); hi = p - 1


def _partition(arr, lo, hi, key, descending):
    # Median of three random items becomes the pivot (moved to position lo).
    a, b, c = (pivot_rng.randint(lo, hi) for _ in range(3))
    if compare(arr[a], arr[b], key, descending) > 0: a, b = b, a
    if compare(arr[b], arr[c], key, descending) > 0: b, c = c, b
    if compare(arr[a], arr[b], key, descending) > 0: a, b = b, a     # b is now the median
    arr[lo], arr[b] = arr[b], arr[lo]
    pivot = arr[lo]
    i, j = lo, hi + 1
    while True:                                     # two pointers move towards each other
        i += 1
        while i < hi and compare(arr[i], pivot, key, descending) < 0:
            i += 1
        j -= 1
        while compare(pivot, arr[j], key, descending) < 0:
            j -= 1
        if i >= j:
            break
        arr[i], arr[j] = arr[j], arr[i]
    arr[lo], arr[j] = arr[j], arr[lo]
    return j


def _insertion_sort(arr, lo, hi, key, descending):
    """Part of quick sort: finishes pieces smaller than 16 items, where it is faster."""
    for i in range(lo + 1, hi + 1):
        x, j = arr[i], i - 1
        while j >= lo and compare(arr[j], x, key, descending) > 0:
            arr[j + 1] = arr[j]; j -= 1
        arr[j + 1] = x
