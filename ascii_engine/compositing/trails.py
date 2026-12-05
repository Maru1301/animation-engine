"""In-place history operations derived from the @dwcminh.ascii reference artwork."""

import pygame


def attenuate_history(history: pygame.Surface, retention: float) -> None:
    """Multiply caller-owned history by the original quantized RGB retention."""
    history.fill((int(retention * 255),) * 3, special_flags=pygame.BLEND_MULT)


def merge_history(history: pygame.Surface, moving: pygame.Surface) -> None:
    """Merge moving marks at the origin using Pygame's RGB channel maximum."""
    history.blit(moving, (0, 0), special_flags=pygame.BLEND_MAX)
