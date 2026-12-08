"""Executes an ordered sequence of client-relative window clicks via standard Win32 messages."""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable, Optional

import pywintypes
import win32api
import win32con
import win32gui

from core.coordinate_manager import CoordinateManager
from core.window_manager import WindowManager
from models.point_model import ClickPoint

logger = logging.getLogger(__name__)


class ActionRunnerError(RuntimeError):
    """Raised when a click sequence cannot be executed safely."""


class BackgroundClickRunner:
    """Sends standard Win32 client-area click messages (`PostMessage`) without moving the real mouse.

    - Uses relative client coordinates only.
    - Does not alter window focus.
    - Scales coordinates proportionally if the target window has been resized.
    """

    def __init__(self, window_manager: Optional[WindowManager] = None) -> None:
        self._window_manager = window_manager or WindowManager()

    @staticmethod
    def _post_client_click(hwnd: int, x: int, y: int, hold_ms: int = 40) -> None:
        """Send WM_MOUSEMOVE + WM_LBUTTONDOWN + WM_LBUTTONUP to client coordinate (x, y)."""
        lparam = win32api.MAKELONG(int(x), int(y))
        win32gui.PostMessage(hwnd, win32con.WM_MOUSEMOVE, 0, lparam)
        win32gui.PostMessage(hwnd, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lparam)
        if hold_ms > 0:
            time.sleep(hold_ms / 1000.0)
        win32gui.PostMessage(hwnd, win32con.WM_LBUTTONUP, 0, lparam)

    def run_sequence(
        self,
        hwnd: int,
        points: list[ClickPoint],
        *,
        delay_ms: int = 600,
        hold_ms: int = 40,
        cancel_event: Optional[threading.Event] = None,
        on_step: Optional[Callable[[int, int, ClickPoint, int, int], None]] = None,
    ) -> int:
        """Execute all points sequentially against `hwnd`.

        Returns the number of completed steps.
        """
        if not points:
            raise ActionRunnerError("Danh sách điểm đang trống.")

        info = self._window_manager.get_window_info(hwnd)
        if info is None:
            raise ActionRunnerError(
                f"Cửa sổ 0x{hwnd:08X} không còn tồn tại. Vui lòng quét lại BoomViet.exe."
            )
        if info.is_minimized:
            raise ActionRunnerError(
                f"Cửa sổ '{info.title}' đang bị thu nhỏ (minimized). Hãy mở lại cửa sổ trước khi chạy."
            )

        completed = 0
        total = len(points)
        delay_sec = max(0.05, delay_ms / 1000.0)

        for idx, pt in enumerate(points, start=1):
            if cancel_event is not None and cancel_event.is_set():
                logger.info("Sequence cancelled by user at step %d/%d", idx, total)
                break

            live = self._window_manager.get_window_info(hwnd)
            if live is None:
                raise ActionRunnerError("Cửa sổ BoomViet.exe đã bị đóng trong lúc chạy.")
            if live.is_minimized:
                raise ActionRunnerError("Cửa sổ BoomViet.exe bị thu nhỏ trong lúc chạy.")

            target_x, target_y = CoordinateManager.map_to_window_size(
                pt,
                live.client_rect.width,
                live.client_rect.height,
            )

            if on_step is not None:
                on_step(idx, total, pt, target_x, target_y)

            try:
                self._post_client_click(hwnd, target_x, target_y, hold_ms=hold_ms)
            except pywintypes.error as exc:
                logger.exception("PostMessage failed at step %d", idx)
                raise ActionRunnerError(f"Gửi click thất bại ở bước {idx}: {exc}") from exc

            completed += 1
            logger.info(
                "Step %d/%d: PostMessage click (%d, %d) [%s] -> %s",
                idx,
                total,
                target_x,
                target_y,
                pt.label or f"Point #{pt.point_id}",
                live.hwnd_hex,
            )

            # Wait between steps in small chunks so Cancel responds immediately
            if idx < total:
                elapsed = 0.0
                while elapsed < delay_sec:
                    if cancel_event is not None and cancel_event.is_set():
                        break
                    step_sleep = min(0.05, delay_sec - elapsed)
                    time.sleep(step_sleep)
                    elapsed += step_sleep

        return completed
