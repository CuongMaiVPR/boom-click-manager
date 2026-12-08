"""Windows API window discovery, metadata inspection, and DPI awareness helpers."""

from __future__ import annotations

import ctypes
import logging
import os
from ctypes import wintypes
from pathlib import Path
from typing import Optional

import pywintypes
import win32con
import win32gui
import win32process

from models.window_model import WindowInfo, WindowRect

logger = logging.getLogger(__name__)

# DWM attribute constant for detecting cloaked (hidden UWP/virtual desktop) windows
_DWMWA_CLOAKED = 14
_DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def enable_dpi_awareness() -> bool:
    """Enable Per-Monitor V2 DPI awareness so Win32 coordinates match physical pixels.

    Should be invoked once at application startup before creating GUI windows.
    Returns True if any DPI awareness API succeeded.
    """
    try:
        user32 = ctypes.windll.user32
        if hasattr(user32, "SetProcessDpiAwarenessContext"):
            if user32.SetProcessDpiAwarenessContext(
                _DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
            ):
                logger.info("DPI awareness enabled: Per-Monitor V2")
                return True
    except (AttributeError, OSError) as exc:
        logger.debug("SetProcessDpiAwarenessContext unavailable: %s", exc)

    try:
        shcore = ctypes.windll.shcore
        # PROCESS_PER_MONITOR_DPI_AWARE = 2
        hr = shcore.SetProcessDpiAwareness(2)
        if hr in (0, -2147024891):  # S_OK or E_ACCESSDENIED (already set)
            logger.info("DPI awareness enabled: Per-Monitor (shcore)")
            return True
    except (AttributeError, OSError) as exc:
        logger.debug("SetProcessDpiAwareness unavailable: %s", exc)

    try:
        if ctypes.windll.user32.SetProcessDPIAware():
            logger.info("DPI awareness enabled: System DPI Aware")
            return True
    except (AttributeError, OSError) as exc:
        logger.warning("Failed to enable DPI awareness: %s", exc)

    return False


class WindowManager:
    """Encapsulates read-only Windows API queries for enumerating and inspecting windows.

    Strictly avoids modifying window focus, injecting input, or altering target processes.
    """

    def __init__(self) -> None:
        self._self_pid: int = os.getpid()
        self._dwmapi = self._load_dwmapi()
        self._user32 = ctypes.windll.user32
        self._kernel32 = ctypes.windll.kernel32

    def _get_process_name(self, pid: int) -> str:
        """Return executable filename (e.g. 'BoomViet.exe') for a PID, or '' if unavailable."""
        if pid <= 0:
            return ""
        handle = self._kernel32.OpenProcess(
            _PROCESS_QUERY_LIMITED_INFORMATION,
            False,
            int(pid),
        )
        if not handle:
            return ""
        try:
            buf_size = wintypes.DWORD(260)
            buf = ctypes.create_unicode_buffer(buf_size.value)
            if self._kernel32.QueryFullProcessImageNameW(
                handle,
                0,
                buf,
                ctypes.byref(buf_size),
            ):
                return Path(buf.value).name
        except OSError:
            pass
        finally:
            self._kernel32.CloseHandle(handle)
        return ""

    @staticmethod
    def _load_dwmapi() -> Optional[ctypes.WinDLL]:
        try:
            return ctypes.windll.dwmapi
        except OSError:
            logger.debug("dwmapi.dll could not be loaded; cloaked-window filtering disabled.")
            return None

    def is_window_valid(self, hwnd: int) -> bool:
        """Return True if the given window handle refers to an existing window."""
        if not hwnd or hwnd <= 0:
            return False
        try:
            return bool(win32gui.IsWindow(hwnd))
        except pywintypes.error:
            return False

    def _is_window_cloaked(self, hwnd: int) -> bool:
        """Check whether a window is DWM-cloaked (e.g., suspended UWP app on Win10/11)."""
        if self._dwmapi is None:
            return False
        try:
            cloaked = wintypes.DWORD(0)
            hr = self._dwmapi.DwmGetWindowAttribute(
                wintypes.HWND(hwnd),
                wintypes.DWORD(_DWMWA_CLOAKED),
                ctypes.byref(cloaked),
                ctypes.sizeof(cloaked),
            )
            return hr == 0 and cloaked.value != 0
        except OSError:
            return False

    def _get_window_dpi(self, hwnd: int) -> int:
        """Return the DPI for a window, defaulting to 96 if unavailable."""
        try:
            if hasattr(self._user32, "GetDpiForWindow"):
                dpi = int(self._user32.GetDpiForWindow(wintypes.HWND(hwnd)))
                if dpi > 0:
                    return dpi
        except (AttributeError, OSError):
            pass
        return 96

    def _get_client_rect_screen(self, hwnd: int) -> WindowRect:
        """Return the client area bounding box in screen coordinates."""
        try:
            left, top, right, bottom = win32gui.GetClientRect(hwnd)
            origin_x, origin_y = win32gui.ClientToScreen(hwnd, (left, top))
            end_x, end_y = win32gui.ClientToScreen(hwnd, (right, bottom))
            return WindowRect(
                left=origin_x,
                top=origin_y,
                right=end_x,
                bottom=end_y,
            )
        except pywintypes.error:
            return WindowRect(0, 0, 0, 0)

    def get_window_info(self, hwnd: int) -> Optional[WindowInfo]:
        """Collect a fresh WindowInfo snapshot for the given handle, or None if invalid."""
        if not self.is_window_valid(hwnd):
            return None

        try:
            title = win32gui.GetWindowText(hwnd).strip()
            class_name = win32gui.GetClassName(hwnd)
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            w_left, w_top, w_right, w_bottom = win32gui.GetWindowRect(hwnd)
            is_minimized = bool(win32gui.IsIconic(hwnd))
            is_visible = bool(win32gui.IsWindowVisible(hwnd))
            is_foreground = win32gui.GetForegroundWindow() == hwnd
            client_rect = (
                WindowRect(0, 0, 0, 0)
                if is_minimized
                else self._get_client_rect_screen(hwnd)
            )
            dpi = self._get_window_dpi(hwnd)
            process_name = self._get_process_name(pid)

            return WindowInfo(
                hwnd=hwnd,
                title=title,
                class_name=class_name,
                pid=pid,
                window_rect=WindowRect(w_left, w_top, w_right, w_bottom),
                client_rect=client_rect,
                is_minimized=is_minimized,
                is_visible=is_visible,
                is_foreground=is_foreground,
                dpi=dpi,
                process_name=process_name,
            )
        except pywintypes.error as exc:
            logger.debug("Failed to inspect window hwnd=%s: %s", hwnd, exc)
            return None

    def _is_candidate_window(
        self,
        hwnd: int,
        *,
        include_minimized: bool,
        exclude_self_pid: bool,
    ) -> bool:
        """Filter out invisible, tool, owner-only, or cloaked system windows."""
        if not win32gui.IsWindowVisible(hwnd):
            return False

        title = win32gui.GetWindowText(hwnd).strip()
        if not title:
            return False

        if not include_minimized and win32gui.IsIconic(hwnd):
            return False

        ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        if ex_style & win32con.WS_EX_TOOLWINDOW:
            return False

        if exclude_self_pid:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if pid == self._self_pid:
                return False

        if self._is_window_cloaked(hwnd):
            return False

        return True

    def list_windows(
        self,
        filter_text: str = "",
        *,
        include_minimized: bool = True,
        exclude_self_pid: bool = True,
    ) -> list[WindowInfo]:
        """Enumerate visible top-level desktop windows, optionally filtered by title."""
        windows: list[WindowInfo] = []
        needle = filter_text.strip().lower()

        def _enum_callback(hwnd: int, _extra: object) -> bool:
            try:
                if not self._is_candidate_window(
                    hwnd,
                    include_minimized=include_minimized,
                    exclude_self_pid=exclude_self_pid,
                ):
                    return True

                info = self.get_window_info(hwnd)
                if info is None:
                    return True

                if needle and needle not in info.title.lower():
                    return True

                windows.append(info)
            except pywintypes.error as exc:
                logger.debug("Skipping hwnd=%s during enumeration: %s", hwnd, exc)
            return True

        try:
            win32gui.EnumWindows(_enum_callback, None)
        except pywintypes.error as exc:
            logger.error("EnumWindows failed: %s", exc)
            return []

        # Prioritize Boom Online matches at the top, then sort alphabetically
        windows.sort(
            key=lambda w: (
                0 if "boom" in w.title.lower() else 1,
                w.title.lower(),
                w.hwnd,
            )
        )
        logger.info("Enumerated %d window(s) (filter=%r)", len(windows), filter_text)
        return windows

    def find_windows_by_title(self, keyword: str) -> list[WindowInfo]:
        """Convenience helper to find open windows whose title contains `keyword`."""
        return self.list_windows(filter_text=keyword)

    def find_windows_by_process(self, exe_name: str) -> list[WindowInfo]:
        """Find open windows belonging to an executable name (case-insensitive, e.g. 'BoomViet.exe')."""
        target = exe_name.strip().lower()
        if not target:
            return []
        all_windows = self.list_windows(include_minimized=True, exclude_self_pid=True)
        matched = [w for w in all_windows if w.process_name.lower() == target]
        logger.info("Found %d window(s) matching process %r", len(matched), exe_name)
        return matched

    def find_boom_windows(self, exe_name: str = "BoomViet.exe") -> list[WindowInfo]:
        """Detect BoomViet.exe windows (windowed, background, or minimized) with title fallback."""
        target = exe_name.strip().lower()
        all_windows = self.list_windows(include_minimized=True, exclude_self_pid=True)

        exact_proc = [w for w in all_windows if w.process_name.lower() == target]
        if exact_proc:
            logger.info("Found %d Boom window(s) by process %r", len(exact_proc), exe_name)
            return exact_proc

        keywords = ("sặc nước", "boomviet", "boom online")
        by_title = [
            w for w in all_windows if any(kw in w.title.lower() for kw in keywords)
        ]
        logger.info("Found %d Boom window(s) by title fallback", len(by_title))
        return by_title
