"""Thread-safe window screen capture using MSS and Pillow."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal, Optional

import mss
from PIL import Image

from core.window_manager import WindowManager
from models.window_model import WindowInfo, WindowRect

logger = logging.getLogger(__name__)

CaptureMode = Literal["client", "window"]


class ScreenCaptureError(RuntimeError):
    """Raised when a target window cannot be captured."""


@dataclass(frozen=True, slots=True)
class CaptureResult:
    """Immutable result of a single window capture operation."""

    image: Image.Image
    window_info: WindowInfo
    capture_rect: WindowRect
    capture_mode: CaptureMode
    captured_at: str
    was_clipped: bool = False

    @property
    def width(self) -> int:
        return self.image.width

    @property
    def height(self) -> int:
        return self.image.height

    @property
    def size_str(self) -> str:
        return f"{self.width} x {self.height}"


def clamp_rect_to_bounds(
    rect: WindowRect,
    bounds: WindowRect,
) -> tuple[WindowRect, bool]:
    """Clamp `rect` to virtual desktop `bounds`.

    Returns `(clamped_rect, was_clipped)`.
    """
    left = max(rect.left, bounds.left)
    top = max(rect.top, bounds.top)
    right = min(rect.right, bounds.right)
    bottom = min(rect.bottom, bounds.bottom)

    clamped = WindowRect(left=left, top=top, right=right, bottom=bottom)
    was_clipped = clamped != rect
    return clamped, was_clipped


class ScreenCaptureService:
    """Captures a window's client or full bounding region via MSS and Pillow.

    Each call creates a fresh `mss.mss()` instance so this service is safe to
    invoke from background worker threads (e.g. `QThread`).
    """

    def __init__(self, window_manager: Optional[WindowManager] = None) -> None:
        self._window_manager = window_manager or WindowManager()

    def capture_window(
        self,
        hwnd: int,
        *,
        mode: CaptureMode = "client",
    ) -> CaptureResult:
        """Capture the given window handle without altering window focus."""
        info = self._window_manager.get_window_info(hwnd)
        if info is None:
            raise ScreenCaptureError(
                f"Window handle 0x{hwnd:08X} no longer exists. Please refresh the window list."
            )

        if info.is_minimized:
            raise ScreenCaptureError(
                f"Window '{info.title}' is minimized. Restore it on screen before capturing."
            )

        if not info.is_visible:
            raise ScreenCaptureError(
                f"Window '{info.title}' is hidden and cannot be captured via screen capture."
            )

        target_rect = info.client_rect if mode == "client" else info.window_rect
        if target_rect.is_empty:
            raise ScreenCaptureError(
                f"Window '{info.title}' has an empty {mode} area ({target_rect.width}x{target_rect.height})."
            )

        try:
            with mss.mss() as sct:
                virtual = sct.monitors[0]
                virtual_bounds = WindowRect(
                    left=int(virtual["left"]),
                    top=int(virtual["top"]),
                    right=int(virtual["left"]) + int(virtual["width"]),
                    bottom=int(virtual["top"]) + int(virtual["height"]),
                )

                clamped_rect, was_clipped = clamp_rect_to_bounds(target_rect, virtual_bounds)
                if clamped_rect.is_empty:
                    raise ScreenCaptureError(
                        f"Window '{info.title}' is completely outside the visible desktop area."
                    )

                monitor_region = {
                    "left": clamped_rect.left,
                    "top": clamped_rect.top,
                    "width": clamped_rect.width,
                    "height": clamped_rect.height,
                }
                raw = sct.grab(monitor_region)
                image = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
        except ScreenCaptureError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.exception("MSS capture failed for hwnd=%s", info.hwnd_hex)
            raise ScreenCaptureError(f"Screen capture failed: {exc}") from exc

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        logger.info(
            "Captured %s [%s] (%s, %dx%d, clipped=%s)",
            info.title,
            info.hwnd_hex,
            mode,
            image.width,
            image.height,
            was_clipped,
        )
        return CaptureResult(
            image=image,
            window_info=info,
            capture_rect=clamped_rect,
            capture_mode=mode,
            captured_at=timestamp,
            was_clipped=was_clipped,
        )

    @staticmethod
    def save_capture(result: CaptureResult, output_path: Path) -> Path:
        """Save a captured image to disk as PNG."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        result.image.save(output_path, format="PNG")
        logger.info("Saved snapshot to %s", output_path)
        return output_path
