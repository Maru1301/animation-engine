"""Neighborhood operations from the credited @dwcminh.ascii artworks."""

import numpy as np


def part_depth_neighbor(padded_part, padded_depth, rows, cols, dy, dx):
    """Return the authored shifted views of one-cell-padded part and depth grids."""
    return (padded_part[1 + dy:rows + 1 + dy, 1 + dx:cols + 1 + dx],
            padded_depth[1 + dy:rows + 1 + dy, 1 + dx:cols + 1 + dx])


def occupied_other_part(neighbor_part, part):
    """Identify occupied neighbors with a different authored part index."""
    return (neighbor_part >= 0) & (neighbor_part != part)


def beyond_depth_gap(neighbor_depth, depth, gap):
    """Apply the original strict additive depth comparison."""
    return neighbor_depth > depth + gap


def outline_letter(gx, gy):
    """Select the original printable-ASCII stroke index from contour sums."""
    ax, ay = np.abs(gx), np.abs(gy)
    c = np.where(ax > 2 * ay, ord("|") - 32, np.where(ay > 2 * ax, np.where(gy > 0, ord("_") - 32, ord("-") - 32),
                 np.where(gx * gy > 0, ord("/") - 32, ord("\\") - 32)))
    return np.where(ax + ay == 0, ord("+") - 32, c)
