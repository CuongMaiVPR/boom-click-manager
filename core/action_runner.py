"""Executes an ordered sequence of client-relative window clicks via standard Win32 messages."""

from __future__ import annotations

import ctypes
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from ctypes import wintypes
from typing import Callable, Optional

import pywintypes
import win32api
import win32con
import win32gui

from core.coordinate_manager import CoordinateManager
from core.window_manager import WindowManager
from models.point_model import ClickPoint

logger = logging.getLogger(__name__)

# CWP_SKIPINVISIBLE (0x1) | CWP_SKIPDISABLED (0x2) | CWP_SKIPTRANSPARENT (0x4)
_CWP_FLAGS = 0x0007


class ActionRunnerError(RuntimeError):
    """Raised when a click sequence cannot be executed safely."""


class BackgroundClickRunner:
    """Sends standard Win32 client-area click messages (`PostMessage`) without moving the real mouse.

    - Uses relative client coordinates only.
    - Routes messages to the deepest visible child window at `(x, y)` if present.
    - Sends standard `WM_ACTIVATE` + `WM_SETCURSOR` (HTCLIENT) + `WM_MOUSEMOVE` so
      background windows recognize client-area hover without requiring real mouse hover.
    - Does not alter OS foreground focus or move the real OS cursor.
    - Supports synchronized parallel execution across multiple BoomViet.exe tabs.
    """

    def __init__(self, window_manager: Optional[WindowManager] = None) -> None:
        self._window_manager = window_manager or WindowManager()
        self._user32 = ctypes.windll.user32

    def _resolve_target_hwnd(self, hwnd: int, x: int, y: int) -> tuple[int, int, int]:
        """Find the deepest visible child window at client `(x, y)` and map coordinates to it."""
        current_hwnd = hwnd
        cur_x, cur_y = int(x), int(y)

        try:
            for _ in range(5):
                pt = wintypes.POINT(cur_x, cur_y)
                child = int(
                    self._user32.ChildWindowFromPointEx(
                        wintypes.HWND(current_hwnd),
                        pt,
                        wintypes.UINT(_CWP_FLAGS),
                    )
                )
                if not child or child == current_hwnd:
                    break

                screen_pt = win32gui.ClientToScreen(current_hwnd, (cur_x, cur_y))
                child_x, child_y = win32gui.ScreenToClient(child, screen_pt)
                current_hwnd = child
                cur_x, cur_y = int(child_x), int(child_y)
        except (OSError, pywintypes.error) as exc:
            logger.debug("ChildWindowFromPointEx fallback to parent hwnd=%s: %s", hwnd, exc)
            return (hwnd, int(x), int(y))

        return (current_hwnd, cur_x, cur_y)

    def _post_client_click(
        self,
        hwnd: int,
        x: int,
        y: int,
        *,
        move_delay_ms: int = 35,
        hold_ms: int = 40,
    ) -> None:
        """Send standard Win32 hover + click messages to client coordinate (x, y)."""
        target_hwnd, target_x, target_y = self._resolve_target_hwnd(hwnd, x, y)
        lparam = win32api.MAKELONG(target_x, target_y)

        # Notify window WndProc of active client hover without changing OS focus or real cursor
        win32gui.PostMessage(hwnd, win32con.WM_ACTIVATE, win32con.WA_ACTIVE, 0)
        win32gui.PostMessage(
            target_hwnd,
            win32con.WM_SETCURSOR,
            target_hwnd,
            win32api.MAKELONG(win32con.HTCLIENT, win32con.WM_MOUSEMOVE),
        )
        win32gui.PostMessage(target_hwnd, win32con.WM_MOUSEMOVE, 0, lparam)
        if move_delay_ms > 0:
            time.sleep(move_delay_ms / 1000.0)

        win32gui.PostMessage(
            target_hwnd,
            win32con.WM_SETCURSOR,
            target_hwnd,
            win32api.MAKELONG(win32con.HTCLIENT, win32con.WM_LBUTTONDOWN),
        )
        win32gui.PostMessage(target_hwnd, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lparam)
        if hold_ms > 0:
            time.sleep(hold_ms / 1000.0)

        win32gui.PostMessage(target_hwnd, win32con.WM_LBUTTONUP, 0, lparam)

    def run_sequence(
        self,
        hwnd: int,
        points: list[ClickPoint],
        *,
        delay_ms: int = 600,
        move_delay_ms: int = 35,
        hold_ms: int = 40,
        cancel_event: Optional[threading.Event] = None,
        on_step: Optional[Callable[[int, int, ClickPoint, int, int], None]] = None,
    ) -> int:
        """Execute all points sequentially against a single `hwnd`.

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
                self._post_client_click(
                    hwnd,
                    target_x,
                    target_y,
                    move_delay_ms=move_delay_ms,
                    hold_ms=hold_ms,
                )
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

    def run_sequence_multi(
        self,
        hwnds: list[int],
        points: list[ClickPoint],
        *,
        delay_ms: int = 600,
        move_delay_ms: int = 35,
        hold_ms: int = 40,
        cancel_event: Optional[threading.Event] = None,
        on_step: Optional[Callable[[int, int, int, ClickPoint, int, int], None]] = None,
    ) -> dict[int, int]:
        """Execute `points` in parallel across multiple target window handles.

        Returns a mapping `{hwnd: completed_steps}`.
        """
        if not hwnds:
            raise ActionRunnerError("Chưa chọn cửa sổ BoomViet.exe nào.")

        if len(hwnds) == 1:
            h = hwnds[0]
            cb = (
                (lambda idx, total, pt, x, y: on_step(h, idx, total, pt, x, y))
                if on_step is not None
                else None
            )
            return {
                h: self.run_sequence(
                    hwnd=h,
                    points=points,
                    delay_ms=delay_ms,
                    move_delay_ms=move_delay_ms,
                    hold_ms=hold_ms,
                    cancel_event=cancel_event,
                    on_step=cb,
                )
            }

        results: dict[int, int] = {}
        errors: list[str] = []

        with ThreadPoolExecutor(max_workers=len(hwnds)) as pool:
            future_map = {}
            for h in hwnds:
                cb = (
                    (lambda idx, total, pt, x, y, _h=h: on_step(_h, idx, total, pt, x, y))
                    if on_step is not None
                    else None
                )
                fut = pool.submit(
                    self.run_sequence,
                    hwnd=h,
                    points=points,
                    delay_ms=delay_ms,
                    move_delay_ms=move_delay_ms,
                    hold_ms=hold_ms,
                    cancel_event=cancel_event,
                    on_step=cb,
                )
                future_map[fut] = h

            for fut in as_completed(future_map):
                h = future_map[fut]
                try:
                    results[h] = fut.result()
                except ActionRunnerError as exc:
                    errors.append(f"0x{h:08X}: {exc}")

        if errors and not results:
            raise ActionRunnerError("\n".join(errors))
        return results
