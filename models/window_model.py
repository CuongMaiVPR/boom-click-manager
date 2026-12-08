"""Data models representing Windows desktop windows and geometry."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class WindowRect:
    """Represents a rectangle in screen coordinates (physical pixels when DPI-aware)."""

    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return max(0, self.right - self.left)

    @property
    def height(self) -> int:
        return max(0, self.bottom - self.top)

    @property
    def is_empty(self) -> bool:
        return self.width <= 0 or self.height <= 0

    def as_tuple(self) -> tuple[int, int, int, int]:
        return (self.left, self.top, self.right, self.bottom)


@dataclass(frozen=True, slots=True)
class WindowInfo:
    """Immutable snapshot of a Windows top-level window's state and geometry."""

    hwnd: int
    title: str
    class_name: str
    pid: int
    window_rect: WindowRect
    client_rect: WindowRect
    is_minimized: bool
    is_visible: bool
    is_foreground: bool
    dpi: int = 96
    process_name: str = ""

    @property
    def hwnd_hex(self) -> str:
        return f"0x{self.hwnd:08X}"

    @property
    def dpi_scale(self) -> float:
        return round(self.dpi / 96.0, 2) if self.dpi > 0 else 1.0

    @property
    def size_str(self) -> str:
        return f"{self.window_rect.width} x {self.window_rect.height}"

    @property
    def client_size_str(self) -> str:
        return f"{self.client_rect.width} x {self.client_rect.height}"

    @property
    def status_label(self) -> str:
        if self.is_minimized:
            return "Minimized"
        if self.is_foreground:
            return "Focused"
        if self.is_visible:
            return "Background"
        return "Hidden"
