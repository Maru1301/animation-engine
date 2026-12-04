"""Buffered ANSI rendering and console setup and restoration."""

import os
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from typing import TextIO

from .colors import Color, ColorMode, background, foreground
from .framebuffer import Cell, Framebuffer

_ENTER = "\x1b[?1049h\x1b[?25l\x1b[0m"
_LEAVE = "\x1b[0m\x1b[?1049l\x1b[?25h"
_CLEAR = "\x1b[2J"
_ENABLE_PROCESSED_OUTPUT = 0x0001
_ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
_DISABLE_NEWLINE_AUTO_RETURN = 0x0008


@contextmanager
def _windows_console_mode(stream: TextIO) -> Iterator[None]:
    if os.name != "nt":
        yield
        return

    import ctypes
    import msvcrt
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    get_mode = kernel32.GetConsoleMode
    get_mode.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    get_mode.restype = wintypes.BOOL
    set_mode = kernel32.SetConsoleMode
    set_mode.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    set_mode.restype = wintypes.BOOL

    handle = msvcrt.get_osfhandle(stream.fileno())
    previous_mode = wintypes.DWORD()
    if not get_mode(handle, ctypes.byref(previous_mode)):
        raise ctypes.WinError(ctypes.get_last_error())

    flags = (
        _ENABLE_PROCESSED_OUTPUT
        | _ENABLE_VIRTUAL_TERMINAL_PROCESSING
        | _DISABLE_NEWLINE_AUTO_RETURN
    )
    try:
        if not set_mode(handle, previous_mode.value | flags):
            raise ctypes.WinError(ctypes.get_last_error())
        yield
    finally:
        if not set_mode(handle, previous_mode.value):
            raise ctypes.WinError(ctypes.get_last_error())


def encode_frame(frame: Framebuffer, mode: ColorMode, *, clear_screen: bool = False) -> str:
    return _encode_rows(
        ((index, 0, row) for index, row in enumerate(frame.rows())), mode, clear_screen,
    )


def _encode_rows(
    rows: Iterable[tuple[int, int, Iterable[Cell]]], mode: ColorMode, clear_screen: bool,
) -> str:
    parts: list[str] = []
    if clear_screen:
        parts.extend((foreground(None, mode), _CLEAR))
    active_color: Color = None
    active_background: Color = None
    for y, x, row in rows:
        if not parts:
            parts.append(foreground(None, mode))
        # Cursor addressing cancels pending wrap and avoids newline translation.
        parts.append(f"\x1b[{y + 1};{x + 1}H")
        for cell in row:
            glyph, color = cell[0], cell[1]
            backdrop = cell[2] if len(cell) == 3 else None
            if color != active_color and backdrop != active_background:
                fg = foreground(color, mode)
                bg = background(backdrop, mode)
                parts.append(f"{fg[:-1]};{bg[2:]}")
            elif color != active_color:
                parts.append(foreground(color, mode))
            elif backdrop != active_background:
                parts.append(background(backdrop, mode))
            active_color, active_background = color, backdrop
            parts.append(glyph)
    if active_background is not None:
        parts.append(background(None, mode))
    return "".join(parts)


def _changed_spans(
    current: list[tuple[Cell, ...]], previous: list[tuple[Cell, ...]],
) -> Iterator[tuple[int, int, Iterable[Cell]]]:
    for y, (row, old_row) in enumerate(zip(current, previous)):
        if row == old_row:
            continue
        start = last = None
        for x, (cell, old_cell) in enumerate(zip(row, old_row)):
            if cell == old_cell:
                continue
            if start is None:
                start = x
            elif last is not None and x - last > 8:
                yield y, start, row[start:last + 1]
                start = x
            last = x
        if start is not None and last is not None:
            yield y, start, row[start:last + 1]


class TerminalRenderer:
    def __init__(self, stream: TextIO, mode: ColorMode) -> None:
        self.stream = stream
        self.mode = mode
        self._last_size: tuple[int, int] | None = None
        self._previous: list[tuple[Cell, ...]] = []

    def size(self) -> os.terminal_size:
        return os.get_terminal_size(self.stream.fileno())

    @contextmanager
    def session(self) -> Iterator[None]:
        if not self.stream.isatty():
            raise OSError("Run this application in an interactive terminal")
        with _windows_console_mode(self.stream):
            self._last_size = None
            self._previous.clear()
            try:
                self._write(_ENTER)
                yield
            finally:
                self._write(_LEAVE)

    def render(self, frame: Framebuffer) -> None:
        size = frame.width, frame.height
        current = [tuple(row) for row in frame.rows()]
        resized = size != self._last_size
        spans = (
            ((y, 0, row) for y, row in enumerate(current))
            if resized else _changed_spans(current, self._previous)
        )
        payload = _encode_rows(spans, self.mode, clear_screen=resized)
        if payload:
            self._write(payload)
        self._last_size = size
        self._previous = current

    def _write(self, payload: str) -> None:
        self.stream.write(payload)
        self.stream.flush()
