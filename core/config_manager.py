"""JSON persistence for saving and loading coordinate profiles."""

from __future__ import annotations

import json
import logging
import shutil
import sys
from pathlib import Path
from typing import Optional

from models.point_model import PointProfile

logger = logging.getLogger(__name__)


def get_app_base_dir() -> Path:
    """Return the writable base directory (exe folder when frozen, repo root in dev)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_bundled_resource_dir() -> Path:
    """Return PyInstaller's temporary bundle directory when frozen, else repo root."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent.parent


class ConfigError(RuntimeError):
    """Raised when reading or writing a profile JSON file fails."""


class ConfigManager:
    """Handles reading, writing, and listing JSON coordinate profiles."""

    def __init__(self, profiles_dir: Optional[Path] = None) -> None:
        if profiles_dir is None:
            profiles_dir = get_app_base_dir() / "data" / "profiles"
        self._profiles_dir = profiles_dir
        self._profiles_dir.mkdir(parents=True, exist_ok=True)
        self._seed_bundled_profiles()

    def _seed_bundled_profiles(self) -> None:
        """Copy bundled default profiles into the writable profiles folder on first run."""
        bundled_dir = get_bundled_resource_dir() / "data" / "profiles"
        if not bundled_dir.exists() or bundled_dir.resolve() == self._profiles_dir.resolve():
            return
        for src in bundled_dir.glob("*.json"):
            dst = self._profiles_dir / src.name
            if not dst.exists():
                try:
                    shutil.copy2(src, dst)
                    logger.info("Seeded default profile %s -> %s", src.name, dst)
                except OSError as exc:
                    logger.warning("Could not seed bundled profile %s: %s", src.name, exc)

    @property
    def profiles_dir(self) -> Path:
        return self._profiles_dir

    def list_profiles(self) -> list[Path]:
        """Return all `.json` profile files inside the default profiles directory."""
        if not self._profiles_dir.exists():
            return []
        return sorted(self._profiles_dir.glob("*.json"))

    def save_profile(self, profile: PointProfile, file_path: Path) -> Path:
        """Serialize a PointProfile to UTF-8 JSON."""
        try:
            target = file_path if file_path.suffix.lower() == ".json" else file_path.with_suffix(".json")
            target.parent.mkdir(parents=True, exist_ok=True)
            payload = profile.to_dict()
            target.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            logger.info("Saved profile '%s' to %s", profile.name, target)
            return target
        except OSError as exc:
            logger.exception("Failed to save profile to %s", file_path)
            raise ConfigError(f"Could not save profile: {exc}") from exc

    def load_profile(self, file_path: Path) -> PointProfile:
        """Load and validate a PointProfile from a JSON file."""
        if not file_path.exists():
            raise ConfigError(f"Profile file not found: {file_path}")

        try:
            raw = file_path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (OSError, json.JSONDecodeError) as exc:
            logger.exception("Failed to read JSON profile %s", file_path)
            raise ConfigError(f"Invalid JSON profile: {exc}") from exc

        if not isinstance(data, dict):
            raise ConfigError("Profile JSON root must be an object.")

        try:
            profile = PointProfile.from_dict(data)
        except (KeyError, TypeError, ValueError) as exc:
            raise ConfigError(f"Malformed profile data: {exc}") from exc

        logger.info("Loaded profile '%s' (%d points) from %s", profile.name, len(profile.points), file_path)
        return profile
