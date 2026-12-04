"""Read-only NumPy geometry for the optional procedural point renderer."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

import numpy as np
from numpy.typing import ArrayLike, NDArray


def _floats(value: ArrayLike, shape: tuple[int, ...], label: str) -> NDArray[np.float32]:
    result = np.array(value, dtype=np.float32, order="C", copy=True)
    if result.shape != shape or not np.isfinite(result).all():
        raise ValueError(f"{label} must have shape {shape} and contain finite values")
    result.setflags(write=False)
    return result


@dataclass(frozen=True, slots=True, init=False, eq=False)
class PointCloud:
    """World-space positions and normals, with linear RGB colors in [0, 1].

    Source arrays are copied once. The optional tangent attribute is a
    world-space direction, with one vector per point.
    """

    positions: NDArray[np.float32]
    normals: NDArray[np.float32]
    colors: NDArray[np.float32]
    material_ids: NDArray[np.int32]
    reveal_times: NDArray[np.float32]
    attributes: Mapping[str, NDArray] = field(repr=False)

    def __init__(self, positions: ArrayLike, normals: ArrayLike, colors: ArrayLike,
                 material_ids: ArrayLike, *, reveal_times: ArrayLike | None = None,
                 attributes: Mapping[str, ArrayLike] | None = None) -> None:
        positions = np.asarray(positions)
        if positions.ndim != 2 or positions.shape[1] != 3:
            raise ValueError("positions must have shape (N, 3)")
        count = len(positions)
        shape = count, 3
        p = _floats(positions, shape, "positions")
        n = _floats(normals, shape, "normals")
        lengths = np.linalg.norm(n.astype(np.float64), axis=1)
        if np.any(lengths == 0):
            raise ValueError("Normals must be nonzero")
        n = np.ascontiguousarray(n / lengths[:, None], dtype=np.float32)
        n.setflags(write=False)

        c = _floats(colors, shape, "colors")
        if np.any((c < 0) | (c > 1)):
            raise ValueError("Linear RGB colors must be in [0, 1]")

        ids = np.asarray(material_ids)
        if (ids.shape != (count,) or (ids.size and ids.dtype.kind not in "iu")
                or np.any(ids < 0) or np.any(ids > np.iinfo(np.int32).max)):
            raise ValueError("material_ids must be nonnegative int32 indices")
        ids = np.array(ids, dtype=np.int32, order="C", copy=True)
        ids.setflags(write=False)
        reveal = _floats(np.zeros(count) if reveal_times is None else reveal_times,
                         (count,), "reveal_times")
        if np.any(reveal < 0):
            raise ValueError("Reveal times must be nonnegative")

        extras = {}
        for key, values in (attributes or {}).items():
            data = np.array(values, order="C", copy=True)
            if (data.ndim < 1 or len(data) != count or data.dtype.kind not in "biuf"
                    or not np.isfinite(data).all()):
                raise ValueError(f"Attribute {key!r} must contain finite numeric data for each point")
            if key == "tangent":
                data = _floats(data, shape, "tangent")
            data.setflags(write=False)
            extras[key] = data

        for key, val in (("positions", p), ("normals", n), ("colors", c), ("material_ids", ids),
                         ("reveal_times", reveal), ("attributes", MappingProxyType(extras))):
            object.__setattr__(self, key, val)
