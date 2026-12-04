"""Ambient, directional, and local point lighting for diffuse and metallic surfaces."""

from dataclasses import dataclass

from ..colors import RGB
from .frame import rgb
from .math3d import Vec3


@dataclass(frozen=True, slots=True)
class Material:
    color: RGB
    metal: float = 0.0


_KEY = Vec3(-0.66, 0.77, 0.58).unit()
_RIM = Vec3(0.73, 0.32, -0.65).unit()
_FILL_POSITION = Vec3(-2.7, 1.8, 3.2)


class LightingSystem:
    def __init__(self, eye: Vec3) -> None:
        self.eye = eye

    def shade(self, normal: Vec3, point: Vec3, material: Material, exposure: float = 1) -> int:
        key = max(0.0, normal.dot(_KEY))
        rim = max(0.0, normal.dot(_RIM))
        local = _FILL_POSITION - point
        falloff = (0.40 * max(0.0, normal.dot(local.unit()))) / (1 + local.dot(local) * 0.18)
        metal = material.metal
        r, g, b = material.color
        ambient = 0.21 + max(0.0, normal.y) * 0.13
        diffuse = exposure * (ambient + key * 0.67 + rim * 0.17)

        highlight = 0.0
        if metal > 0:
            view = (self.eye - point).unit()
            half_vector = (_KEY + view).unit()
            specular = max(0.0, normal.dot(half_vector)) ** 15
            reflection = normal * (2 * max(0.0, normal.dot(view))) - view
            studio_strip = max(0.0, 1 - abs(reflection.y - 0.37) * 3.1) ** 5
            highlight = metal * (0.48 * specular + 0.33 * studio_strip)
            diffuse += 0.12 * metal

        return rgb(r * (diffuse + falloff) + highlight * 255,
                   g * (diffuse + falloff * 0.67) + highlight * 209,
                   b * (diffuse + falloff * 0.38 + rim * 0.20) + highlight * 116)
