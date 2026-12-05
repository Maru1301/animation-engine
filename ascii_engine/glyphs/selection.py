"""Brightness-pool operations derived from the credited @dwcminh.ascii artwork."""

import numpy as np


def build_pool_table(pools) -> np.ndarray:
    """Repeat each nonempty printable ASCII pool in its authored order."""
    return np.array([[ord(pool[k % len(pool)]) - 32 for k in range(12)] for pool in pools])


def quantize_pool(scaled: np.ndarray) -> np.ndarray:
    """Truncate already-scaled brightness to native signed integers and clip to 0 through 3."""
    return np.clip(scaled.astype(int), 0, 3)


def coordinate_hash(rows: int, cols: int) -> np.ndarray:
    """Return the reference spatial grid of signed row/column hashes."""
    row, column = np.mgrid[0:rows, 0:cols]
    return (row * 7919 + column * 104729) % 9973


def phased_variants(hash_grid: np.ndarray, time: float, rate: float) -> np.ndarray:
    """Return a 12-variant index grid using each cell's authored phase."""
    return (hash_grid + (time * rate + hash_grid % 11).astype(int)) % 12
