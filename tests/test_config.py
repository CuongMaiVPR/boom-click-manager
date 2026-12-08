"""Unit tests for Phase 3 ConfigManager JSON persistence."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.config_manager import ConfigError, ConfigManager
from models.point_model import ClickPoint, PointProfile


def test_save_and_load_profile_roundtrip(tmp_path: Path) -> None:
    cfg = ConfigManager(profiles_dir=tmp_path)
    profile = PointProfile(
        name="boom_room",
        window_title="Boom Online",
        capture_mode="client",
        ref_width=1024,
        ref_height=768,
        ref_dpi=120,
        points=[
            ClickPoint(1, 120, 250, 120 / 1024, 250 / 768, "Selected", "Start"),
            ClickPoint(2, 350, 280, 350 / 1024, 280 / 768, "Selected", "Ready"),
        ],
    )

    saved_path = cfg.save_profile(profile, tmp_path / "boom_room")
    assert saved_path.suffix == ".json"
    assert saved_path.exists()

    listed = cfg.list_profiles()
    assert saved_path in listed

    loaded = cfg.load_profile(saved_path)
    assert loaded.name == "boom_room"
    assert loaded.window_title == "Boom Online"
    assert loaded.ref_width == 1024
    assert loaded.ref_height == 768
    assert loaded.ref_dpi == 120
    assert len(loaded.points) == 2
    assert (loaded.points[0].point_id, loaded.points[0].x, loaded.points[0].y) == (1, 120, 250)
    assert loaded.points[1].label == "Ready"


def test_load_profile_missing_file_raises(tmp_path: Path) -> None:
    cfg = ConfigManager(profiles_dir=tmp_path)
    with pytest.raises(ConfigError, match="not found"):
        cfg.load_profile(tmp_path / "missing.json")


def test_load_profile_invalid_json_raises(tmp_path: Path) -> None:
    cfg = ConfigManager(profiles_dir=tmp_path)
    bad = tmp_path / "broken.json"
    bad.write_text("{not valid json", encoding="utf-8")

    with pytest.raises(ConfigError, match="Invalid JSON"):
        cfg.load_profile(bad)


def test_load_profile_malformed_points_raises(tmp_path: Path) -> None:
    cfg = ConfigManager(profiles_dir=tmp_path)
    bad = tmp_path / "malformed.json"
    bad.write_text('{"name": "x", "points": [{"id": "not-an-int"}]}', encoding="utf-8")

    with pytest.raises(ConfigError, match="Malformed"):
        cfg.load_profile(bad)
