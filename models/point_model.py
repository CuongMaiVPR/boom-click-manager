"""Data models for relative click coordinates and saved JSON profiles."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class ClickPoint:
    """Represents a single window-relative coordinate point."""

    point_id: int
    x: int
    y: int
    norm_x: float
    norm_y: float
    status: str = "Selected"
    label: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.point_id,
            "x": self.x,
            "y": self.y,
            "norm_x": round(self.norm_x, 6),
            "norm_y": round(self.norm_y, 6),
            "status": self.status,
            "label": self.label,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ClickPoint:
        return cls(
            point_id=int(data["id"]),
            x=int(data["x"]),
            y=int(data["y"]),
            norm_x=float(data.get("norm_x", 0.0)),
            norm_y=float(data.get("norm_y", 0.0)),
            status=str(data.get("status", "Selected")),
            label=str(data.get("label", "")),
        )


@dataclass(slots=True)
class PointProfile:
    """Serializable collection of relative points tied to reference window dimensions."""

    name: str
    window_title: str = ""
    capture_mode: str = "client"
    ref_width: int = 0
    ref_height: int = 0
    ref_dpi: int = 96
    points: list[ClickPoint] = field(default_factory=list)
    schema_version: str = "1.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "name": self.name,
            "window_title": self.window_title,
            "capture_mode": self.capture_mode,
            "ref_width": self.ref_width,
            "ref_height": self.ref_height,
            "ref_dpi": self.ref_dpi,
            "points": [p.to_dict() for p in self.points],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PointProfile:
        raw_points = data.get("points", [])
        if not isinstance(raw_points, list):
            raise ValueError("'points' must be a list.")

        points = [ClickPoint.from_dict(item) for item in raw_points]
        return cls(
            name=str(data.get("name", "Unnamed Profile")),
            window_title=str(data.get("window_title", "")),
            capture_mode=str(data.get("capture_mode", "client")),
            ref_width=int(data.get("ref_width", 0)),
            ref_height=int(data.get("ref_height", 0)),
            ref_dpi=int(data.get("ref_dpi", 96)),
            points=points,
            schema_version=str(data.get("schema_version", "1.0")),
        )
