"""Glow operations derived from the credited @dwcminh.ascii reference artwork."""

import pygame


def downsample_blur(source: pygame.Surface, size: tuple[int, int], radius: int) -> pygame.Surface:
    """Make a smoothscaled surface and optionally Gaussian-blur it using Pygame."""
    small = pygame.transform.smoothscale(source, size)
    if hasattr(pygame.transform, "gaussian_blur"):
        small = pygame.transform.gaussian_blur(small, max(1, radius))
    return small


def add_weighted_glow(destination: pygame.Surface, layer: pygame.Surface, gain: float) -> None:
    """Upscale and multiply a temporary layer, then add it into the destination."""
    scaled = pygame.transform.smoothscale(layer, destination.get_size())
    scaled.fill((int(255 * gain),) * 3, special_flags=pygame.BLEND_MULT)
    destination.blit(scaled, (0, 0), special_flags=pygame.BLEND_ADD)
