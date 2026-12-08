"""Unit tests for Phase 2 MSS screen capture and Pillow conversion."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

from core.screen_capture import (
    CaptureResult,
    ScreenCaptureError,
    ScreenCaptureService,
    clamp_rect_to_bounds,
)
from models.window_model import WindowInfo, WindowRect


def _make_window_info(
    *,
    hwnd: int = 0x1001,
    is_minimized: bool = False,
    is_visible: bool = True,
    client_rect: WindowRect = WindowRect(100, 100, 500, 400),
    window_rect: WindowRect = WindowRect(92, 69, 508, 408),
) -> WindowInfo:
    return WindowInfo(
        hwnd=hwnd,
        title="Boom Online",
        class_name="BoomWnd",
        pid=999,
        window_rect=window_rect,
        client_rect=client_rect,
        is_minimized=is_minimized,
        is_visible=is_visible,
        is_foreground=False,
        dpi=96,
    )


def test_clamp_rect_to_bounds_inside() -> None:
    bounds = WindowRect(0, 0, 1920, 1080)
    rect = WindowRect(100, 200, 900, 800)
    clamped, clipped = clamp_rect_to_bounds(rect, bounds)
    assert clamped == rect
    assert clipped is False


def test_clamp_rect_to_bounds_partial_clip() -> None:
    bounds = WindowRect(0, 0, 1920, 1080)
    rect = WindowRect(-50, 100, 400, 500)
    clamped, clipped = clamp_rect_to_bounds(rect, bounds)
    assert clamped == WindowRect(0, 100, 400, 500)
    assert clipped is True


def test_clamp_rect_to_bounds_completely_outside() -> None:
    bounds = WindowRect(0, 0, 1920, 1080)
    rect = WindowRect(2000, 2000, 2400, 2300)
    clamped, clipped = clamp_rect_to_bounds(rect, bounds)
    assert clamped.is_empty
    assert clipped is True


def test_capture_rejects_closed_window() -> None:
    wm = MagicMock()
    wm.get_window_info.return_value = None
    svc = ScreenCaptureService(window_manager=wm)

    with pytest.raises(ScreenCaptureError, match="no longer exists"):
        svc.capture_window(0x1234)


def test_capture_rejects_minimized_window() -> None:
    wm = MagicMock()
    wm.get_window_info.return_value = _make_window_info(is_minimized=True)
    svc = ScreenCaptureService(window_manager=wm)

    with pytest.raises(ScreenCaptureError, match="minimized"):
        svc.capture_window(0x1001)


def test_capture_window_client_area_with_mocked_mss() -> None:
    wm = MagicMock()
    info = _make_window_info(client_rect=WindowRect(10, 20, 110, 80))
    wm.get_window_info.return_value = info

    fake_bgra = bytes([10, 20, 30, 255]) * (100 * 60)  # B=10, G=20, R=30
    fake_shot = SimpleNamespace(size=(100, 60), bgra=fake_bgra)

    mock_sct = MagicMock()
    mock_sct.monitors = [{"left": 0, "top": 0, "width": 1920, "height": 1080}]
    mock_sct.grab.return_value = fake_shot

    mock_cm = MagicMock()
    mock_cm.__enter__.return_value = mock_sct
    mock_cm.__exit__.return_value = False

    svc = ScreenCaptureService(window_manager=wm)
    with patch("core.screen_capture.mss.mss", return_value=mock_cm):
        result = svc.capture_window(0x1001, mode="client")

    assert isinstance(result, CaptureResult)
    assert result.width == 100
    assert result.height == 60
    assert result.capture_mode == "client"
    assert result.was_clipped is False
    # Verify BGRX -> RGB conversion
    assert result.image.getpixel((0, 0)) == (30, 20, 10)
    mock_sct.grab.assert_called_once_with(
        {"left": 10, "top": 20, "width": 100, "height": 60}
    )


def test_save_capture_writes_png(tmp_path: Path) -> None:
    img = Image.new("RGB", (64, 48), color=(12, 34, 56))
    result = CaptureResult(
        image=img,
        window_info=_make_window_info(),
        capture_rect=WindowRect(0, 0, 64, 48),
        capture_mode="client",
        captured_at="2026-12-08 12:00:00",
    )
    out = tmp_path / "snapshots" / "test.png"
    saved = ScreenCaptureService.save_capture(result, out)
    assert saved.exists()
    with Image.open(saved) as loaded:
        assert loaded.size == (64, 48)
        assert loaded.getpixel((0, 0)) == (12, 34, 56)
