"""The animation contract."""

from abc import ABC, abstractmethod

from .framebuffer import Framebuffer


class Animation(ABC):
    @abstractmethod
    def draw(self, frame: Framebuffer, elapsed: float) -> None:
        """Advance by elapsed seconds and draw into the cleared framebuffer."""
