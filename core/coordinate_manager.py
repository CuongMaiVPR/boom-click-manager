"""Business logic for managing relative coordinates, ordering, and resize scaling."""

from __future__ import annotations

import logging
from typing import Optional

from models.point_model import ClickPoint, PointProfile

logger = logging.getLogger(__name__)


class CoordinateManager:
    """Manages an ordered sequence of window-relative points.

    All coordinates are stored relative to the target window's captured area
    (alongside normalized `[0.0, 1.0]` ratios so points preserve proportions
    when the target window is resized).
    """

    def __init__(
        self,
        ref_width: int = 0,
        ref_height: int = 0,
        ref_dpi: int = 96,
    ) -> None:
        self._ref_width: int = max(0, ref_width)
        self._ref_height: int = max(0, ref_height)
        self._ref_dpi: int = ref_dpi if ref_dpi > 0 else 96
        self._points: list[ClickPoint] = []

    @property
    def ref_width(self) -> int:
        return self._ref_width

    @property
    def ref_height(self) -> int:
        return self._ref_height

    @property
    def ref_dpi(self) -> int:
        return self._ref_dpi

    @property
    def points(self) -> list[ClickPoint]:
        return list(self._points)

    def __len__(self) -> int:
        return len(self._points)

    def _compute_norm(self, x: int, y: int) -> tuple[float, float]:
        norm_x = (x / self._ref_width) if self._ref_width > 0 else 0.0
        norm_y = (y / self._ref_height) if self._ref_height > 0 else 0.0
        return (
            max(0.0, min(1.0, norm_x)),
            max(0.0, min(1.0, norm_y)),
        )

    def _reindex(self) -> None:
        for idx, pt in enumerate(self._points, start=1):
            pt.point_id = idx

    def _find_index(self, point_id: int) -> Optional[int]:
        for idx, pt in enumerate(self._points):
            if pt.point_id == point_id:
                return idx
        return None

    def set_reference_size(
        self,
        width: int,
        height: int,
        dpi: int = 96,
        *,
        rescale_existing: bool = True,
    ) -> None:
        """Update reference image/window dimensions, optionally rescaling existing points."""
        if width <= 0 or height <= 0:
            raise ValueError("Reference width and height must be positive integers.")

        size_changed = (width != self._ref_width) or (height != self._ref_height)
        had_reference = self._ref_width > 0 and self._ref_height > 0

        self._ref_width = width
        self._ref_height = height
        self._ref_dpi = dpi if dpi > 0 else 96

        if rescale_existing and size_changed and had_reference and self._points:
            for pt in self._points:
                scaled_x, scaled_y = self.map_to_window_size(pt, width, height)
                pt.x = scaled_x
                pt.y = scaled_y
            logger.info(
                "Rescaled %d point(s) to new reference size %dx%d",
                len(self._points),
                width,
                height,
            )

    def get_point(self, point_id: int) -> Optional[ClickPoint]:
        idx = self._find_index(point_id)
        return self._points[idx] if idx is not None else None

    def add_point(
        self,
        x: int,
        y: int,
        *,
        status: str = "Selected",
        label: str = "",
    ) -> ClickPoint:
        """Append a new relative coordinate point."""
        if x < 0 or y < 0:
            raise ValueError("Coordinates X and Y must be non-negative.")

        if self._ref_width > 0 and x >= self._ref_width:
            x = self._ref_width - 1
        if self._ref_height > 0 and y >= self._ref_height:
            y = self._ref_height - 1

        norm_x, norm_y = self._compute_norm(x, y)
        point = ClickPoint(
            point_id=len(self._points) + 1,
            x=int(x),
            y=int(y),
            norm_x=norm_x,
            norm_y=norm_y,
            status=status,
            label=label,
        )
        self._points.append(point)
        logger.debug("Added point #%d at (%d, %d)", point.point_id, point.x, point.y)
        return point

    def update_point(
        self,
        point_id: int,
        *,
        x: Optional[int] = None,
        y: Optional[int] = None,
        status: Optional[str] = None,
        label: Optional[str] = None,
    ) -> ClickPoint:
        """Modify an existing point's coordinates or metadata."""
        idx = self._find_index(point_id)
        if idx is None:
            raise KeyError(f"Point ID {point_id} not found.")

        pt = self._points[idx]
        new_x = pt.x if x is None else int(x)
        new_y = pt.y if y is None else int(y)

        if new_x < 0 or new_y < 0:
            raise ValueError("Coordinates X and Y must be non-negative.")

        if self._ref_width > 0 and new_x >= self._ref_width:
            new_x = self._ref_width - 1
        if self._ref_height > 0 and new_y >= self._ref_height:
            new_y = self._ref_height - 1

        pt.x = new_x
        pt.y = new_y
        pt.norm_x, pt.norm_y = self._compute_norm(new_x, new_y)

        if status is not None:
            pt.status = status
        if label is not None:
            pt.label = label

        logger.debug("Updated point #%d -> (%d, %d)", pt.point_id, pt.x, pt.y)
        return pt

    def remove_point(self, point_id: int) -> bool:
        """Remove a point by ID and re-index remaining points sequentially."""
        idx = self._find_index(point_id)
        if idx is None:
            return False
        self._points.pop(idx)
        self._reindex()
        logger.debug("Removed point #%d; %d remaining", point_id, len(self._points))
        return True

    def clear_points(self) -> None:
        self._points.clear()
        logger.debug("Cleared all points")

    def move_point_up(self, point_id: int) -> Optional[int]:
        """Move point one slot earlier in the execution order. Returns its new ID."""
        idx = self._find_index(point_id)
        if idx is None or idx == 0:
            return None
        self._points[idx - 1], self._points[idx] = self._points[idx], self._points[idx - 1]
        self._reindex()
        return self._points[idx - 1].point_id

    def move_point_down(self, point_id: int) -> Optional[int]:
        """Move point one slot later in the execution order. Returns its new ID."""
        idx = self._find_index(point_id)
        if idx is None or idx >= len(self._points) - 1:
            return None
        self._points[idx + 1], self._points[idx] = self._points[idx], self._points[idx + 1]
        self._reindex()
        return self._points[idx + 1].point_id

    @staticmethod
    def map_to_window_size(
        point: ClickPoint,
        target_width: int,
        target_height: int,
    ) -> tuple[int, int]:
        """Map a point's normalized ratios onto any target window width/height."""
        if target_width <= 0 or target_height <= 0:
            return (point.x, point.y)
        mapped_x = int(round(point.norm_x * target_width))
        mapped_y = int(round(point.norm_y * target_height))
        mapped_x = max(0, min(target_width - 1, mapped_x))
        mapped_y = max(0, min(target_height - 1, mapped_y))
        return (mapped_x, mapped_y)

    def to_profile(
        self,
        name: str,
        *,
        window_title: str = "",
        capture_mode: str = "client",
    ) -> PointProfile:
        return PointProfile(
            name=name,
            window_title=window_title,
            capture_mode=capture_mode,
            ref_width=self._ref_width,
            ref_height=self._ref_height,
            ref_dpi=self._ref_dpi,
            points=[
                ClickPoint(
                    point_id=p.point_id,
                    x=p.x,
                    y=p.y,
                    norm_x=p.norm_x,
                    norm_y=p.norm_y,
                    status=p.status,
                    label=p.label,
                )
                for p in self._points
            ],
        )

    def load_profile(
        self,
        profile: PointProfile,
        *,
        rescale_to_current: bool = True,
    ) -> None:
        """Load points from a PointProfile, rescaling if a different image is currently loaded."""
        loaded_points: list[ClickPoint] = []
        has_current_ref = self._ref_width > 0 and self._ref_height > 0

        for idx, pt in enumerate(profile.points, start=1):
            norm_x = pt.norm_x
            norm_y = pt.norm_y
            if norm_x == 0.0 and pt.x > 0 and profile.ref_width > 0:
                norm_x = pt.x / profile.ref_width
            if norm_y == 0.0 and pt.y > 0 and profile.ref_height > 0:
                norm_y = pt.y / profile.ref_height

            new_pt = ClickPoint(
                point_id=idx,
                x=pt.x,
                y=pt.y,
                norm_x=max(0.0, min(1.0, norm_x)),
                norm_y=max(0.0, min(1.0, norm_y)),
                status=pt.status,
                label=pt.label,
            )

            if rescale_to_current and has_current_ref and (
                profile.ref_width != self._ref_width or profile.ref_height != self._ref_height
            ):
                new_pt.x, new_pt.y = self.map_to_window_size(
                    new_pt, self._ref_width, self._ref_height
                )

            loaded_points.append(new_pt)

        if not has_current_ref and profile.ref_width > 0 and profile.ref_height > 0:
            self._ref_width = profile.ref_width
            self._ref_height = profile.ref_height
            self._ref_dpi = profile.ref_dpi

        self._points = loaded_points
        logger.info("Loaded profile '%s' with %d point(s)", profile.name, len(self._points))
