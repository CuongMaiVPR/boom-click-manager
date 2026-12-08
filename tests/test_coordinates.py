"""Unit tests for Phase 3 CoordinateManager and ClickPoint models."""

from __future__ import annotations

import pytest

from core.coordinate_manager import CoordinateManager
from models.point_model import ClickPoint, PointProfile


def test_add_remove_and_reindex_points() -> None:
    mgr = CoordinateManager(ref_width=1000, ref_height=500)
    p1 = mgr.add_point(100, 50)
    p2 = mgr.add_point(500, 250)
    p3 = mgr.add_point(900, 450)

    assert [p.point_id for p in mgr.points] == [1, 2, 3]
    assert p1.norm_x == pytest.approx(0.1)
    assert p1.norm_y == pytest.approx(0.1)
    assert p2.status == "Selected"

    assert mgr.remove_point(2) is True
    assert mgr.remove_point(99) is False
    assert [(p.point_id, p.x, p.y) for p in mgr.points] == [
        (1, 100, 50),
        (2, 900, 450),
    ]


def test_move_point_up_and_down() -> None:
    mgr = CoordinateManager(ref_width=800, ref_height=600)
    mgr.add_point(10, 10)
    mgr.add_point(20, 20)
    mgr.add_point(30, 30)

    assert mgr.move_point_up(1) is None
    assert mgr.move_point_down(3) is None

    new_id = mgr.move_point_up(3)
    assert new_id == 2
    assert [(p.point_id, p.x) for p in mgr.points] == [(1, 10), (2, 30), (3, 20)]

    new_id2 = mgr.move_point_down(1)
    assert new_id2 == 2
    assert [(p.point_id, p.x) for p in mgr.points] == [(1, 30), (2, 10), (3, 20)]


def test_update_and_clamp_coordinates() -> None:
    mgr = CoordinateManager(ref_width=800, ref_height=600)
    p1 = mgr.add_point(9999, 9999)
    assert (p1.x, p1.y) == (799, 599)

    updated = mgr.update_point(1, x=400, y=300, status="Ready")
    assert (updated.x, updated.y) == (400, 300)
    assert updated.norm_x == pytest.approx(0.5)
    assert updated.norm_y == pytest.approx(0.5)
    assert updated.status == "Ready"

    with pytest.raises(ValueError):
        mgr.add_point(-5, 10)


def test_rescale_points_when_window_resizes() -> None:
    mgr = CoordinateManager(ref_width=1000, ref_height=500)
    mgr.add_point(250, 250)  # norm (0.25, 0.5)
    mgr.add_point(500, 100)  # norm (0.50, 0.2)

    mgr.set_reference_size(2000, 1000, dpi=144, rescale_existing=True)
    pts = mgr.points
    assert (pts[0].x, pts[0].y) == (500, 500)
    assert (pts[1].x, pts[1].y) == (1000, 200)
    assert mgr.ref_dpi == 144


def test_load_profile_rescales_to_current_window() -> None:
    profile = PointProfile(
        name="BoomTest",
        window_title="Boom Online",
        capture_mode="client",
        ref_width=800,
        ref_height=600,
        ref_dpi=96,
        points=[
            ClickPoint(point_id=1, x=400, y=300, norm_x=0.5, norm_y=0.5, status="Selected"),
        ],
    )
    mgr = CoordinateManager(ref_width=1600, ref_height=1200)
    mgr.load_profile(profile, rescale_to_current=True)
    assert len(mgr) == 1
    assert (mgr.points[0].x, mgr.points[0].y) == (800, 600)
