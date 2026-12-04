"""Resizable graphical presentation of the shared ASCII framebuffer."""

import os
from contextlib import contextmanager

from .framebuffer import Framebuffer
from .glyph_image import GlyphImage


class WindowOutput:
    def __init__(self, size: tuple[int, int], painter: GlyphImage) -> None:
        self._initial_size = size
        self._painter = painter

    @contextmanager
    def session(self):
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        try:
            import pygame
        except ImportError as error:
            raise OSError("Window output requires pygame-ce. Install it with python -m pip install pygame-ce.") from error
        self._pygame = pygame
        try:
            pygame.display.init()
            pygame.display.set_caption("Procedural ASCII")
            pygame.display.set_mode(self._initial_size, pygame.RESIZABLE)
            yield
        except pygame.error as error:
            raise OSError(str(error)) from error
        finally:
            pygame.display.quit()

    def size(self) -> tuple[int, int] | None:
        pygame = self._pygame
        for event in pygame.event.get():
            if event.type == pygame.QUIT or (
                event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
            ):
                return None
        return self._painter.grid_size(*pygame.display.get_surface().get_size())

    def render(self, frame: Framebuffer) -> None:
        pygame = self._pygame
        surface = pygame.display.get_surface()
        size = surface.get_size()
        columns, rows = self._painter.grid_size(*size)
        # A resize can land while the scene is still drawing the previous grid.
        if frame.width > columns or frame.height > rows:
            return
        image = self._painter.render(frame, size)
        surface.blit(pygame.image.frombytes(image.tobytes(), image.size, "RGB"), (0, 0))
        pygame.display.flip()
