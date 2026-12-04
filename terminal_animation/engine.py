"""Coordinate animation, frame pacing, and terminal resizing."""

from .animation import Animation
from .framebuffer import Framebuffer
from .output import LiveOutput
from .timing import FrameTimer


class AnimationEngine:
    def __init__(self, renderer: LiveOutput, fps: int) -> None:
        self.renderer = renderer
        self.fps = fps

    def run(self, animation: Animation) -> None:
        timer = FrameTimer(self.fps)
        with self.renderer.session():
            frame = Framebuffer(1, 1)
            while True:
                elapsed = timer.tick()
                size = self.renderer.size()
                if size is None:
                    break
                width, height = size
                if width <= 0 or height <= 0:
                    continue
                if (width, height) != (frame.width, frame.height):
                    frame.resize(width, height)
                else:
                    frame.clear()
                animation.draw(frame, elapsed)
                self.renderer.render(frame)
