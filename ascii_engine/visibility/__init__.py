"""Exact depth ordering and indexed stamps from the credited @dwcminh.ascii artworks."""

import numpy as np


def far_to_near(depth: np.ndarray) -> np.ndarray:
    """Return the authored default argsort of negated positive-forward depth."""
    return np.argsort(-depth)


def stamp_ordered(destination: np.ndarray, cells, values: np.ndarray) -> None:
    """Stamp an already-ordered batch into a caller-owned array using NumPy indexing.

    Cells may be flat indices into a flat buffer or a tuple of row and column
    arrays. Duplicate indices follow the original advanced assignment semantics.
    """
    destination[cells] = values
