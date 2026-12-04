"""Timestamp-driven keyframes and lightweight timeline composition."""

from bisect import bisect_right
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from math import fsum, isfinite
from types import MappingProxyType
from typing import TypeAlias

Value: TypeAlias = float | tuple[float, ...]
Ease: TypeAlias = Callable[[float], float]
Channels: TypeAlias = dict[str, Value]


def linear(t: float) -> float:
    return t


def smoothstep(t: float) -> float:
    return t * t * (3 - 2 * t)


def ease_in(t: float) -> float:
    return t ** 3


def ease_out(t: float) -> float:
    return 1 - (1 - t) ** 3


def ease_in_out(t: float) -> float:
    return 4 * t ** 3 if t < 0.5 else 1 - 4 * (1 - t) ** 3


def _seconds(value: float) -> float:
    if not isfinite(value) or value < 0:
        raise ValueError("Time must be finite and nonnegative")
    return float(value)


@dataclass(frozen=True, slots=True)
class Keyframe:
    """A keyed value and the easing used on the interval starting here."""

    time: float
    value: Value
    easing: Ease = linear


class Track:
    def __init__(self, keyframes: Sequence[Keyframe]) -> None:
        self._keys = tuple(keyframes)
        if not self._keys:
            raise ValueError("A track requires at least one keyframe")
        self._times = tuple(_seconds(key.time) for key in self._keys)
        if any(b <= a for a, b in zip(self._times, self._times[1:])):
            raise ValueError("Keyframe times must strictly increase")

        first = self._keys[0].value
        self._is_vector = isinstance(first, tuple)
        count = len(first) if self._is_vector else 1
        if count == 0:
            raise ValueError("A vector keyframe cannot be empty")
        values = []
        for key in self._keys:
            value = key.value
            if isinstance(value, tuple) != self._is_vector:
                raise ValueError("Keyframes in a track must share a value shape")
            vector = tuple(float(x) for x in value) if isinstance(value, tuple) else (float(value),)
            if len(vector) != count or not all(map(isfinite, vector)):
                raise ValueError("Keyframes must have matching shapes and finite values")
            if not callable(key.easing):
                raise ValueError("Keyframe easing must be callable")
            values.append(vector)
        self._values = tuple(values)

    @property
    def end(self) -> float:
        return self._times[-1]

    def sample(self, seconds: float) -> Value:
        time = _seconds(seconds)
        index = bisect_right(self._times, time) - 1
        if index < 0 or index == len(self._keys) - 1 or time == self._times[index]:
            value = self._values[max(0, index)]
        else:
            start, end = self._times[index:index + 2]
            blend = self._keys[index].easing((time - start) / (end - start))
            if not isfinite(blend):
                raise ValueError("Easing must return a finite value")
            value = tuple(a * (1 - blend) + b * blend
                          for a, b in zip(self._values[index], self._values[index + 1]))
        return value if self._is_vector else value[0]


@dataclass(frozen=True, slots=True)
class TimelineBlock:
    duration: float
    channels: frozenset[str]
    _sample: Callable[[float], Channels] = field(repr=False)

    def sample(self, seconds: float) -> Channels:
        return self._sample(min(_seconds(seconds), self.duration))


def clip(duration: float, **tracks: Track) -> TimelineBlock:
    """Play named tracks together. A track holds its last value until the clip ends."""
    end = _seconds(duration)
    if any(track.end > end for track in tracks.values()):
        raise ValueError("A track cannot extend past its clip")
    return TimelineBlock(end, frozenset(tracks), lambda t: {name: track.sample(t)
                                                            for name, track in tracks.items()})


def sequence(*blocks: TimelineBlock) -> TimelineBlock:
    """Play blocks in order, retaining completed channels until overwritten."""
    offsets = [0.0]
    for block in blocks:
        offsets.append(fsum((offsets[-1], block.duration)))
    duration = _seconds(offsets[-1])
    states = [{}]
    for block in blocks:
        states.append({**states[-1], **block.sample(block.duration)})

    def evaluate(t):
        active = bisect_right(offsets, t) - 1
        result = states[active].copy()
        if active < len(blocks):
            result.update(blocks[active].sample(t - offsets[active]))
        return result

    return TimelineBlock(duration, frozenset().union(*(b.channels for b in blocks)), evaluate)


def parallel(*blocks: TimelineBlock) -> TimelineBlock:
    """Play independent channels on the same clock. Short blocks hold their result."""
    channels = frozenset().union(*(b.channels for b in blocks))
    if len(channels) != sum(len(block.channels) for block in blocks):
        raise ValueError("Parallel blocks cannot write the same channel")

    def evaluate(t):
        return {key: value for block in blocks for key, value in block.sample(t).items()}

    return TimelineBlock(max((b.duration for b in blocks), default=0), channels, evaluate)


class Timeline:
    def __init__(self, body: TimelineBlock, *, loop: bool = False,
                 markers: Mapping[str, float] | None = None) -> None:
        self._body = body
        self.duration = body.duration
        if loop and self.duration == 0:
            raise ValueError("A looping timeline must have positive duration")
        values = {name: _seconds(time) for name, time in (markers or {}).items()}
        if any(time > self.duration or (loop and time == self.duration) for time in values.values()):
            raise ValueError("Timeline marker lies outside its playable interval")
        self.loop = loop
        self.markers = MappingProxyType(values)

    def local_time(self, seconds: float) -> float:
        time = _seconds(seconds)
        return time % self.duration if self.loop else min(time, self.duration)

    def sample(self, seconds: float) -> Channels:
        return self._body.sample(self.local_time(seconds))

    def reached(self, name: str, seconds: float) -> bool:
        """Query a marker in the current cycle without dispatching side effects."""
        return self.local_time(seconds) >= self.markers[name]


class TimelinePlayer:
    """Optional elapsed-time driver for live animation loops."""

    def __init__(self, timeline: Timeline) -> None:
        self.timeline = timeline
        self.seconds = 0.0

    def seek(self, seconds: float) -> Channels:
        result = self.timeline.sample(seconds)
        self.seconds = float(seconds)
        return result

    def advance(self, elapsed: float) -> Channels:
        return self.seek(self.seconds + _seconds(elapsed))
