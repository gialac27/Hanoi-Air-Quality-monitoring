"""
searching.py - Algorithms layer: searching, written from scratch.

binary_search : O(log N + k), the list must be sorted by the key.
                lower_bound finds the first match, upper_bound the position
                just after the last; everything in between is the answer.
"""
from models import get_key


def lower_bound(sorted_data, key, target):
    """First position whose value is >= target."""
    lo, hi = 0, len(sorted_data)
    while lo < hi:
        mid = (lo + hi) // 2
        if get_key(sorted_data[mid], key) < target:
            lo = mid + 1
        else:
            hi = mid
    return lo


def upper_bound(sorted_data, key, target):
    """First position whose value is > target."""
    lo, hi = 0, len(sorted_data)
    while lo < hi:
        mid = (lo + hi) // 2
        if get_key(sorted_data[mid], key) <= target:
            lo = mid + 1
        else:
            hi = mid
    return lo


def binary_search(sorted_data, key, target):
    return sorted_data[lower_bound(sorted_data, key, target):upper_bound(sorted_data, key, target)]


def range_search(sorted_data, key, low, high):
    """Everything between two values, e.g. a whole month of dates."""
    if low > high:
        return []
    return sorted_data[lower_bound(sorted_data, key, low):upper_bound(sorted_data, key, high)]
