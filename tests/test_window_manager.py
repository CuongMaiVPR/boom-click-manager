"""Unit and integration tests for Phase 1 WindowManager and WindowInfo models."""

from __future__ import annotations

from unittest.mock import patch

from core.window_manager import WindowManager
from models.window_model import WindowInfo, WindowRect


def test_window_rect_dimensions() -> None:
    rect = WindowRect(left=100, top=200, right=900, bottom=800)
    assert rect.width == 800
    assert rect.height == 600
    assert not rect.is_empty
    assert rect.as_tuple() == (100, 200, 900, 800)

    empty = WindowRect(left=50, top=50, right=50, bottom=20)
    assert empty.width == 0
    assert empty.height == 0
    assert empty.is_empty


def test_window_info_properties() -> None:
    info = WindowInfo(
        hwnd=0x0012ABCD,
        title="Boom Online",
        class_name="BoomClass",
        pid=4321,
        window_rect=WindowRect(0, 0, 1024, 768),
        client_rect=WindowRect(8, 31, 1016, 760),
        is_minimized=False,
        is_visible=True,
        is_foreground=False,
        dpi=144,
    )
    assert info.hwnd_hex == "0x0012ABCD"
    assert info.dpi_scale == 1.5
    assert info.size_str == "1024 x 768"
    assert info.client_size_str == "1008 x 729"
    assert info.status_label == "Background"


def test_window_info_status_labels() -> None:
    base = dict(
        hwnd=1,
        title="Test",
        class_name="Cls",
        pid=10,
        window_rect=WindowRect(0, 0, 100, 100),
        client_rect=WindowRect(0, 0, 100, 100),
        dpi=96,
    )
    minimized = WindowInfo(**base, is_minimized=True, is_visible=True, is_foreground=False)
    focused = WindowInfo(**base, is_minimized=False, is_visible=True, is_foreground=True)
    hidden = WindowInfo(**base, is_minimized=False, is_visible=False, is_foreground=False)

    assert minimized.status_label == "Minimized"
    assert focused.status_label == "Focused"
    assert hidden.status_label == "Hidden"


def test_invalid_hwnd_handled_safely() -> None:
    manager = WindowManager()
    assert manager.is_window_valid(0) is False
    assert manager.is_window_valid(-1) is False
    assert manager.get_window_info(0) is None


def test_list_windows_live_windows_api() -> None:
    manager = WindowManager()
    windows = manager.list_windows()
    assert isinstance(windows, list)
    for win in windows:
        assert isinstance(win, WindowInfo)
        assert win.hwnd > 0
        assert win.title != ""
        assert win.dpi >= 96


def test_find_windows_by_title_filters_and_prioritizes_boom() -> None:
    manager = WindowManager()
    fake_windows = {
        101: WindowInfo(
            hwnd=101,
            title="Notepad",
            class_name="Notepad",
            pid=111,
            window_rect=WindowRect(0, 0, 800, 600),
            client_rect=WindowRect(0, 0, 780, 560),
            is_minimized=False,
            is_visible=True,
            is_foreground=False,
            dpi=96,
        ),
        202: WindowInfo(
            hwnd=202,
            title="Boom Online - Client",
            class_name="BoomWnd",
            pid=222,
            window_rect=WindowRect(0, 0, 800, 600),
            client_rect=WindowRect(0, 0, 800, 600),
            is_minimized=False,
            is_visible=True,
            is_foreground=False,
            dpi=96,
        ),
    }

    def fake_enum(callback, extra):
        for hwnd in fake_windows:
            callback(hwnd, extra)

    with (
        patch("core.window_manager.win32gui.EnumWindows", side_effect=fake_enum),
        patch.object(manager, "_is_candidate_window", return_value=True),
        patch.object(manager, "get_window_info", side_effect=lambda h: fake_windows.get(h)),
    ):
        all_wins = manager.list_windows()
        assert [w.hwnd for w in all_wins] == [202, 101]

        boom_only = manager.find_windows_by_title("boom")
        assert len(boom_only) == 1
        assert boom_only[0].hwnd == 202
