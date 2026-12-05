"""Validate the packed RGB24 input contract for both writers."""


def frame_size(width, height):
    if type(width) is not int or type(height) is not int or min(width, height) < 1:
        raise ValueError("Frame width and height must be positive integers")
    return width * height * 3


def check_rgb(frame, expected):
    if not isinstance(frame, bytes):
        raise TypeError("An RGB24 frame must be bytes")
    if len(frame) != expected:
        raise ValueError(f"Expected {expected} RGB24 bytes per frame, received {len(frame)}")
