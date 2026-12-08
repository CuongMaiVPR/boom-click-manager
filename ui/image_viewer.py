"""Area B — Interactive Coordinate Editor with zoom, panning, and numbered point markers."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from PIL import Image
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QImage,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGraphicsItem,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.screen_capture import CaptureMode, CaptureResult, ScreenCaptureService
from models.point_model import ClickPoint

logger = logging.getLogger(__name__)

_MIN_ZOOM = 0.1
_MAX_ZOOM = 8.0
_ZOOM_STEP = 1.2


def pil_image_to_qpixmap(image: Image.Image) -> QPixmap:
    """Convert a Pillow RGB image into a detached QPixmap."""
    rgb = image.convert("RGB")
    raw_bytes = rgb.tobytes("raw", "RGB")
    bytes_per_line = rgb.width * 3
    qimage = QImage(
        raw_bytes,
        rgb.width,
        rgb.height,
        bytes_per_line,
        QImage.Format.Format_RGB888,
    ).copy()
    return QPixmap.fromImage(qimage)


class _PointMarkerItem(QGraphicsItem):
    """Zoom-invariant numbered coordinate marker anchored at exact pixel (x, y)."""

    _RADIUS = 11.0

    def __init__(self, point: ClickPoint, selected: bool = False) -> None:
        super().__init__()
        self.point_id: int = point.point_id
        self._selected: bool = selected
        self.setPos(float(point.x), float(point.y))
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        self.setZValue(20 if selected else 10)
        self.setToolTip(
            f"Point #{point.point_id}\n"
            f"X: {point.x}, Y: {point.y}\n"
            f"Norm: ({point.norm_x:.4f}, {point.norm_y:.4f})\n"
            f"Status: {point.status}"
        )

    def boundingRect(self) -> QRectF:
        pad = self._RADIUS + 5.0
        return QRectF(-pad, -pad, pad * 2.0, pad * 2.0)

    def paint(self, painter: QPainter, _option, _widget=None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if self._selected:
            fill = QColor("#F59E0B")  # Amber highlight
            ring = QColor("#FEF3C7")
            cross_color = QColor("#F59E0B")
        else:
            fill = QColor("#0EA5E9")  # Sky blue
            ring = QColor("#E0F2FE")
            cross_color = QColor("#38BDF8")

        # Subtle outer crosshair for pixel accuracy
        cross_pen = QPen(cross_color, 1.5)
        painter.setPen(cross_pen)
        r = self._RADIUS
        painter.drawLine(QPointF(-r - 4, 0), QPointF(-r + 1, 0))
        painter.drawLine(QPointF(r - 1, 0), QPointF(r + 4, 0))
        painter.drawLine(QPointF(0, -r - 4), QPointF(0, -r + 1))
        painter.drawLine(QPointF(0, r - 1), QPointF(0, r + 4))

        # Filled circle badge
        painter.setPen(QPen(ring, 2.0))
        painter.setBrush(QBrush(fill))
        painter.drawEllipse(QPointF(0, 0), r, r)

        # Sequence number
        font = QFont("Segoe UI", 8, QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(QColor("#0B1120"))
        painter.drawText(
            QRectF(-r, -r, r * 2.0, r * 2.0),
            Qt.AlignmentFlag.AlignCenter,
            str(self.point_id),
        )


class _ZoomableGraphicsView(QGraphicsView):
    """QGraphicsView supporting zoom, panning, and exact image-pixel click events."""

    zoom_changed = Signal(float)
    cursor_moved = Signal(int, int, bool)  # (x, y, inside_image)
    canvas_clicked = Signal(int, int)  # (x, y)
    marker_selected = Signal(int)  # point_id

    def __init__(self, scene: QGraphicsScene, parent: Optional[QWidget] = None) -> None:
        super().__init__(scene, parent)
        self._zoom: float = 1.0
        self._image_width: int = 0
        self._image_height: int = 0
        self._pan_mode: bool = False
        self._repick_mode: bool = False
        self._panning_active: bool = False
        self._pan_start: QPoint = QPoint()

        self.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setBackgroundBrush(QColor("#0B1120"))
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setMouseTracking(True)
        self._update_cursor()

    @property
    def zoom_factor(self) -> float:
        return self._zoom

    def set_image_bounds(self, width: int, height: int) -> None:
        self._image_width = width
        self._image_height = height

    def set_pan_mode(self, enabled: bool) -> None:
        self._pan_mode = enabled
        self._update_cursor()

    def set_repick_mode(self, enabled: bool) -> None:
        self._repick_mode = enabled
        self._update_cursor()

    def _update_cursor(self) -> None:
        if self._panning_active:
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
        elif self._pan_mode:
            self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)

    def set_zoom(self, factor: float) -> None:
        clamped = max(_MIN_ZOOM, min(_MAX_ZOOM, factor))
        if abs(clamped - self._zoom) < 1e-4:
            return
        scale_ratio = clamped / self._zoom
        self.scale(scale_ratio, scale_ratio)
        self._zoom = clamped
        self.zoom_changed.emit(self._zoom)

    def zoom_in(self) -> None:
        self.set_zoom(self._zoom * _ZOOM_STEP)

    def zoom_out(self) -> None:
        self.set_zoom(self._zoom / _ZOOM_STEP)

    def reset_zoom(self) -> None:
        self.resetTransform()
        self._zoom = 1.0
        self.zoom_changed.emit(self._zoom)

    def fit_image(self, rect: QRectF) -> None:
        if rect.isEmpty():
            return
        self.resetTransform()
        self.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)
        self._zoom = self.transform().m11()
        self.zoom_changed.emit(self._zoom)

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802
        if self._image_width <= 0 or self._image_height <= 0:
            super().wheelEvent(event)
            return

        delta = event.angleDelta().y()
        if delta > 0:
            self.zoom_in()
        elif delta < 0:
            self.zoom_out()
        event.accept()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._image_width <= 0 or self._image_height <= 0:
            super().mousePressEvent(event)
            return

        # Pan via middle/right button or left button when Pan mode is active
        is_pan_button = event.button() in (
            Qt.MouseButton.MiddleButton,
            Qt.MouseButton.RightButton,
        ) or (event.button() == Qt.MouseButton.LeftButton and self._pan_mode)

        if is_pan_button:
            self._panning_active = True
            self._pan_start = event.position().toPoint()
            self._update_cursor()
            event.accept()
            return

        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            # If not repicking, check whether the user clicked an existing marker to select it
            if not self._repick_mode:
                for item in self.items(pos):
                    if isinstance(item, _PointMarkerItem):
                        self.marker_selected.emit(item.point_id)
                        event.accept()
                        return

            scene_pos: QPointF = self.mapToScene(pos)
            x = int(scene_pos.x())
            y = int(scene_pos.y())
            if 0 <= x < self._image_width and 0 <= y < self._image_height:
                self.canvas_clicked.emit(x, y)
                event.accept()
                return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        pos = event.position().toPoint()
        if self._panning_active:
            delta = pos - self._pan_start
            self._pan_start = pos
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            event.accept()
            return

        if self._image_width > 0 and self._image_height > 0:
            scene_pos: QPointF = self.mapToScene(pos)
            x = int(scene_pos.x())
            y = int(scene_pos.y())
            inside = 0 <= x < self._image_width and 0 <= y < self._image_height
            self.cursor_moved.emit(x, y, inside)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._panning_active:
            self._panning_active = False
            self._update_cursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.cursor_moved.emit(-1, -1, False)
        super().leaveEvent(event)


class ImageViewerWidget(QWidget):
    """Area B widget: captured frame display + interactive coordinate marking & editing."""

    point_added_at = Signal(int, int)  # (x, y)
    point_repicked_at = Signal(int, int, int)  # (point_id, x, y)
    point_selected = Signal(int)  # point_id
    delete_selected_requested = Signal()
    clear_all_requested = Signal()
    status_message = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._current_capture: Optional[CaptureResult] = None
        self._scene = QGraphicsScene(self)
        self._pixmap_item: Optional[QGraphicsPixmapItem] = None
        self._marker_items: list[_PointMarkerItem] = []
        self._selected_point_id: Optional[int] = None
        self._repick_target_id: Optional[int] = None

        self._build_ui()
        self._connect_signals()

    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)

        group = QGroupBox("AREA B — COORDINATE EDITOR")
        group_layout = QVBoxLayout(group)
        group_layout.setSpacing(8)

        # Row 1 toolbar: Capture mode + Zoom + Save PNG
        toolbar_top = QHBoxLayout()
        toolbar_top.setSpacing(6)

        mode_label = QLabel("Mode:")
        mode_label.setObjectName("detailKey")

        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Client Area", "client")
        self.mode_combo.addItem("Full Window", "window")
        self.mode_combo.setToolTip(
            "Client Area excludes title bar and window borders (recommended for relative coordinates)."
        )

        self.zoom_out_btn = QPushButton("-")
        self.zoom_out_btn.setFixedWidth(32)
        self.zoom_out_btn.setToolTip("Zoom Out")

        self.zoom_reset_btn = QPushButton("100%")
        self.zoom_reset_btn.setFixedWidth(56)
        self.zoom_reset_btn.setToolTip("Reset Zoom to 100%")

        self.zoom_in_btn = QPushButton("+")
        self.zoom_in_btn.setFixedWidth(32)
        self.zoom_in_btn.setToolTip("Zoom In")

        self.fit_btn = QPushButton("Fit")
        self.fit_btn.setToolTip("Fit Image to View")

        self.save_btn = QPushButton("Save PNG")
        self.save_btn.setToolTip("Export current snapshot to PNG")

        toolbar_top.addWidget(mode_label)
        toolbar_top.addWidget(self.mode_combo)
        toolbar_top.addStretch(1)
        toolbar_top.addWidget(self.zoom_out_btn)
        toolbar_top.addWidget(self.zoom_reset_btn)
        toolbar_top.addWidget(self.zoom_in_btn)
        toolbar_top.addWidget(self.fit_btn)
        toolbar_top.addWidget(self.save_btn)

        group_layout.addLayout(toolbar_top)

        # Row 2 toolbar: Coordinate Editor actions
        toolbar_edit = QHBoxLayout()
        toolbar_edit.setSpacing(6)

        self.pan_toggle_btn = QPushButton("Pan Mode: OFF")
        self.pan_toggle_btn.setCheckable(True)
        self.pan_toggle_btn.setToolTip(
            "Toggle left-click panning (Right-click or Middle-click always pans)."
        )

        self.repick_btn = QPushButton("Repick Point")
        self.repick_btn.setCheckable(True)
        self.repick_btn.setToolTip("Click on the image to relocate the selected point.")

        self.delete_point_btn = QPushButton("Delete Point")
        self.delete_point_btn.setToolTip("Delete currently selected point.")

        self.clear_points_btn = QPushButton("Clear All")
        self.clear_points_btn.setToolTip("Remove all marked points.")

        toolbar_edit.addWidget(self.pan_toggle_btn)
        toolbar_edit.addWidget(self.repick_btn)
        toolbar_edit.addWidget(self.delete_point_btn)
        toolbar_edit.addWidget(self.clear_points_btn)
        toolbar_edit.addStretch(1)

        group_layout.addLayout(toolbar_edit)

        # Stacked canvas: empty state vs graphics view
        self._stack = QStackedWidget()

        empty_frame = QFrame()
        empty_frame.setObjectName("placeholderPanel")
        empty_layout = QVBoxLayout(empty_frame)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.setSpacing(8)

        self._empty_title = QLabel("No Snapshot Captured")
        self._empty_title.setStyleSheet("font-size: 15px; font-weight: 600; color: #CBD5E1;")
        self._empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._empty_hint = QLabel(
            "Select a window in Area A and click 'Capture Window' (F6).\n"
            "Left-click on the image to mark coordinates. Right-drag to pan, wheel to zoom."
        )
        self._empty_hint.setObjectName("sectionHint")
        self._empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_hint.setWordWrap(True)

        empty_layout.addWidget(self._empty_title)
        empty_layout.addWidget(self._empty_hint)

        self.graphics_view = _ZoomableGraphicsView(self._scene, self)

        self._stack.addWidget(empty_frame)  # index 0
        self._stack.addWidget(self.graphics_view)  # index 1
        self._stack.setCurrentIndex(0)

        group_layout.addWidget(self._stack, stretch=1)

        # Bottom metadata & live cursor coordinate bar
        footer = QFrame()
        footer.setObjectName("infoCard")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(10, 6, 10, 6)

        self._meta_label = QLabel("Resolution: —")
        self._meta_label.setObjectName("detailValue")

        self._cursor_label = QLabel("Cursor: (—, —)")
        self._cursor_label.setObjectName("detailValue")

        footer_layout.addWidget(self._meta_label, stretch=1)
        footer_layout.addWidget(self._cursor_label, alignment=Qt.AlignmentFlag.AlignRight)

        group_layout.addWidget(footer)
        root_layout.addWidget(group)

        self._set_image_controls_enabled(False)

    def _connect_signals(self) -> None:
        self.zoom_in_btn.clicked.connect(self.graphics_view.zoom_in)
        self.zoom_out_btn.clicked.connect(self.graphics_view.zoom_out)
        self.zoom_reset_btn.clicked.connect(self.graphics_view.reset_zoom)
        self.fit_btn.clicked.connect(self.fit_to_view)
        self.save_btn.clicked.connect(self._on_save_clicked)

        self.pan_toggle_btn.toggled.connect(self._on_pan_toggled)
        self.repick_btn.toggled.connect(self._on_repick_toggled)
        self.delete_point_btn.clicked.connect(self.delete_selected_requested.emit)
        self.clear_points_btn.clicked.connect(self.clear_all_requested.emit)

        self.graphics_view.zoom_changed.connect(self._on_zoom_changed)
        self.graphics_view.cursor_moved.connect(self._on_cursor_moved)
        self.graphics_view.canvas_clicked.connect(self._on_canvas_clicked)
        self.graphics_view.marker_selected.connect(self.point_selected.emit)

    @property
    def capture_mode(self) -> CaptureMode:
        return self.mode_combo.currentData()

    @property
    def current_capture(self) -> Optional[CaptureResult]:
        return self._current_capture

    def set_loading(self, loading: bool) -> None:
        if loading and self._current_capture is None:
            self._empty_title.setText("Capturing Window...")
            self._empty_hint.setText("Grabbing frame with MSS in background thread...")
        elif not loading and self._current_capture is None:
            self._empty_title.setText("No Snapshot Captured")
            self._empty_hint.setText(
                "Select a window in Area A and click 'Capture Window' (F6).\n"
                "Left-click on the image to mark coordinates. Right-drag to pan, wheel to zoom."
            )

    def display_capture(self, result: CaptureResult) -> None:
        """Render a new CaptureResult in the viewer and fit it neatly."""
        self._current_capture = result
        pixmap = pil_image_to_qpixmap(result.image)

        self._scene.clear()
        self._marker_items.clear()
        self._pixmap_item = self._scene.addPixmap(pixmap)
        rect = QRectF(pixmap.rect())
        self._scene.setSceneRect(rect)
        self.graphics_view.set_image_bounds(result.width, result.height)

        self._stack.setCurrentIndex(1)
        self._set_image_controls_enabled(True)
        self.fit_to_view()

        clip_note = " | Clipped to screen" if result.was_clipped else ""
        self._meta_label.setText(
            f"{result.size_str} ({result.capture_mode}) | {result.captured_at}{clip_note}"
        )

    def set_points(
        self,
        points: list[ClickPoint],
        selected_point_id: Optional[int] = None,
    ) -> None:
        """Redraw all coordinate markers on top of the current snapshot."""
        self._selected_point_id = selected_point_id

        for item in self._marker_items:
            self._scene.removeItem(item)
        self._marker_items.clear()

        if self._pixmap_item is not None:
            for pt in points:
                marker = _PointMarkerItem(pt, selected=(pt.point_id == selected_point_id))
                self._scene.addItem(marker)
                self._marker_items.append(marker)

        has_points = len(points) > 0
        has_selection = selected_point_id is not None and any(
            p.point_id == selected_point_id for p in points
        )
        has_image = self._current_capture is not None

        self.clear_points_btn.setEnabled(has_points)
        self.delete_point_btn.setEnabled(has_selection)
        self.repick_btn.setEnabled(has_image and has_selection)
        if not has_selection and self.repick_btn.isChecked():
            self.repick_btn.setChecked(False)

    def fit_to_view(self) -> None:
        if self._pixmap_item is not None:
            self.graphics_view.fit_image(self._pixmap_item.boundingRect())

    def _set_image_controls_enabled(self, enabled: bool) -> None:
        self.zoom_out_btn.setEnabled(enabled)
        self.zoom_reset_btn.setEnabled(enabled)
        self.zoom_in_btn.setEnabled(enabled)
        self.fit_btn.setEnabled(enabled)
        self.save_btn.setEnabled(enabled)
        self.pan_toggle_btn.setEnabled(enabled)
        if not enabled:
            self.repick_btn.setEnabled(False)
            self.delete_point_btn.setEnabled(False)
            self.clear_points_btn.setEnabled(False)

    def _on_pan_toggled(self, checked: bool) -> None:
        self.pan_toggle_btn.setText("Pan Mode: ON" if checked else "Pan Mode: OFF")
        if checked and self.repick_btn.isChecked():
            self.repick_btn.setChecked(False)
        self.graphics_view.set_pan_mode(checked)

    def _on_repick_toggled(self, checked: bool) -> None:
        if checked:
            if self._selected_point_id is None:
                self.repick_btn.setChecked(False)
                return
            if self.pan_toggle_btn.isChecked():
                self.pan_toggle_btn.setChecked(False)
            self._repick_target_id = self._selected_point_id
            self.repick_btn.setText(f"Click New Pos (#{self._repick_target_id})")
            self.graphics_view.set_repick_mode(True)
            self.status_message.emit(
                f"Repick mode: Click anywhere on the image to relocate Point #{self._repick_target_id}."
            )
        else:
            self._repick_target_id = None
            self.repick_btn.setText("Repick Point")
            self.graphics_view.set_repick_mode(False)

    def _on_canvas_clicked(self, x: int, y: int) -> None:
        if self._repick_target_id is not None:
            target_id = self._repick_target_id
            self.repick_btn.setChecked(False)
            self.point_repicked_at.emit(target_id, x, y)
            return
        self.point_added_at.emit(x, y)

    def _on_zoom_changed(self, factor: float) -> None:
        self.zoom_reset_btn.setText(f"{int(round(factor * 100))}%")

    def _on_cursor_moved(self, x: int, y: int, inside: bool) -> None:
        if inside:
            self._cursor_label.setText(f"Cursor: ({x}, {y})")
        else:
            self._cursor_label.setText("Cursor: (—, —)")

    def _on_save_clicked(self) -> None:
        if self._current_capture is None:
            return
        default_name = f"capture_{self._current_capture.window_info.hwnd_hex}.png"
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Snapshot",
            default_name,
            "PNG Images (*.png)",
        )
        if not file_path:
            return
        try:
            saved = ScreenCaptureService.save_capture(self._current_capture, Path(file_path))
            self.status_message.emit(f"Snapshot saved: {saved.name}")
        except OSError as exc:
            logger.exception("Failed to save snapshot")
            self.status_message.emit(f"Failed to save snapshot: {exc}")
