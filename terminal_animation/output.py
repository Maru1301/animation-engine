"""Contract for presenting the live character framebuffer."""

from contextlib import AbstractContextManager
from typing import Protocol

from .framebuffer import Framebuffer


class LiveOutput(Protocol):
    """A presentation session whose size is in cells. None requests shutdown."""

    def session(self) -> AbstractContextManager[None]: ...
    def size(self) -> tuple[int, int] | None: ...
    def render(self, frame: Framebuffer) -> None: ...
