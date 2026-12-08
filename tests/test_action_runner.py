"""Unit tests for BoomViet.exe process matching and BackgroundClickRunner."""

from __future__ import annotations

import threading
from unittest.mock import MagicMock, patch

import pytest

from core.action_runner import ActionRunnerError, BackgroundClickRunner
from core.window_manager import WindowManager
from models.point_model import ClickPoint
from models.window_model import WindowInfo, WindowRect


def _win(hwnd: int, title: str, proc: str, minimized: bool = False) -> WindowInfo:
    return WindowInfo(
        hwnd=hwnd,
        title=title,
        class_name="BoomWnd",
        pid=1000 + hwnd,
        window_rect=WindowRect(0, 0, 808, 631),
        client_rect=WindowRect(4, 27, 804, 627),  # 800x600
        is_minimized=minimized,
        is_visible=True,
        is_foreground=False,
        dpi=96,
        process_name=proc,
    )


def test_find_windows_by_process_matches_boomviet() -> None:
    wm = WindowManager()
    sample = [
        _win(1, "Notepad", "notepad.exe"),
        _win(2, "Sặc Nước Online 3.0.5", "BoomViet.exe"),
    ]
    with patch.object(wm, "list_windows", return_value=sample):
        matched = wm.find_windows_by_process("boomviet.exe")
        assert len(matched) == 1
        assert matched[0].hwnd == 2
        assert matched[0].process_name == "BoomViet.exe"


def test_runner_executes_points_via_post_message() -> None:
    wm = MagicMock()
    wm.get_window_info.return_value = _win(42, "Sặc Nước Online 3.0.5", "BoomViet.exe")
    runner = BackgroundClickRunner(window_manager=wm)

    pts = [
        ClickPoint(1, 286, 82, 286 / 800, 82 / 600, "Selected", "TẠO PHÒNG"),
        ClickPoint(2, 545, 250, 545 / 800, 250 / 600, "Selected", "ĐẤU TRƯỜNG"),
    ]
    steps_seen: list[tuple[int, int, int]] = []

    with patch.object(runner, "_post_client_click") as mock_click:
        completed = runner.run_sequence(
            hwnd=42,
            points=pts,
            delay_ms=10,
            hold_ms=0,
            on_step=lambda idx, _total, _pt, x, y: steps_seen.append((idx, x, y)),
        )

    assert completed == 2
    assert steps_seen == [(1, 286, 82), (2, 545, 250)]
    assert mock_click.call_count == 2


def test_runner_rejects_minimized_window() -> None:
    wm = MagicMock()
    wm.get_window_info.return_value = _win(42, "Sặc Nước Online 3.0.5", "BoomViet.exe", minimized=True)
    runner = BackgroundClickRunner(window_manager=wm)

    pts = [ClickPoint(1, 100, 100, 0.125, 0.166, "Selected", "Test")]
    with pytest.raises(ActionRunnerError, match="thu nhỏ"):
        runner.run_sequence(hwnd=42, points=pts)


def test_runner_respects_cancel_event() -> None:
    wm = MagicMock()
    wm.get_window_info.return_value = _win(42, "Sặc Nước Online 3.0.5", "BoomViet.exe")
    runner = BackgroundClickRunner(window_manager=wm)

    cancel = threading.Event()
    cancel.set()
    pts = [ClickPoint(1, 100, 100, 0.125, 0.166, "Selected", "Test")]

    with patch.object(runner, "_post_client_click") as mock_click:
        completed = runner.run_sequence(hwnd=42, points=pts, cancel_event=cancel)

    assert completed == 0
    mock_click.assert_not_called()


def test_post_client_click_routes_to_child_window() -> None:
    wm = MagicMock()
    runner = BackgroundClickRunner(window_manager=wm)

    with (
        patch.object(runner, "_resolve_target_hwnd", return_value=(99, 120, 80)),
        patch("core.action_runner.win32gui.PostMessage") as mock_post,
    ):
        runner._post_client_click(42, 120, 80, move_delay_ms=0, hold_ms=0)

    # WM_ACTIVATE (parent 42) + WM_SETCURSOR + WM_MOUSEMOVE + WM_SETCURSOR + WM_LBUTTONDOWN + WM_LBUTTONUP (child 99)
    assert mock_post.call_count == 6
    assert mock_post.call_args_list[0].args[0] == 42
    assert [call.args[0] for call in mock_post.call_args_list[1:]] == [99, 99, 99, 99, 99]


def test_run_sequence_multi_executes_parallel_tabs() -> None:
    wm = MagicMock()
    wm.get_window_info.side_effect = lambda h: _win(h, f"Sặc Nước #{h}", "BoomViet.exe")
    runner = BackgroundClickRunner(window_manager=wm)

    pts = [ClickPoint(1, 286, 82, 286 / 800, 82 / 600, "Selected", "TẠO PHÒNG")]
    with patch.object(runner, "_post_client_click") as mock_click:
        results = runner.run_sequence_multi([10, 20], pts, delay_ms=10, move_delay_ms=0, hold_ms=0)

    assert results == {10: 1, 20: 1}
    assert mock_click.call_count == 2
