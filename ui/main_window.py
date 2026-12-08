"""Main application window composing Areas A, B, C, and D."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from core.config_manager import ConfigError, ConfigManager
from core.coordinate_manager import CoordinateManager
from core.screen_capture import (
    CaptureMode,
    CaptureResult,
    ScreenCaptureError,
    ScreenCaptureService,
)
from core.window_manager import WindowManager
from models.window_model import WindowInfo
from ui.image_viewer import ImageViewerWidget
from ui.point_manager import PointManagerWidget
from ui.window_selector import WindowSelectorWidget

logger = logging.getLogger(__name__)


class _CaptureWorker(QThread):
    """Background worker thread running MSS screen capture without freezing the UI."""

    capture_succeeded = Signal(object)  # Emits CaptureResult
    capture_failed = Signal(str)

    def __init__(
        self,
        capture_service: ScreenCaptureService,
        hwnd: int,
        mode: CaptureMode,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._capture_service = capture_service
        self._hwnd = hwnd
        self._mode = mode

    def run(self) -> None:
        try:
            result = self._capture_service.capture_window(self._hwnd, mode=self._mode)
            self.capture_succeeded.emit(result)
        except ScreenCaptureError as exc:
            self.capture_failed.emit(str(exc))
        except Exception as exc:  # noqa: BLE001
            logger.exception("Unexpected error in capture worker")
            self.capture_failed.emit(f"Unexpected capture error: {exc}")


class _PhaseContainerPanel(QGroupBox):
    """Minimal workspace panel indicating upcoming phases in the main layout."""

    def __init__(
        self,
        title: str,
        phase_tag: str,
        description: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(title, parent)
        layout = QVBoxLayout(self)

        frame = QFrame()
        frame.setObjectName("placeholderPanel")
        inner = QVBoxLayout(frame)
        inner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        inner.setSpacing(8)

        badge = QLabel(phase_tag)
        badge.setObjectName("badgePhase")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)

        desc = QLabel(description)
        desc.setObjectName("sectionHint")
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setWordWrap(True)

        inner.addWidget(badge, alignment=Qt.AlignmentFlag.AlignCenter)
        inner.addWidget(desc)
        layout.addWidget(frame)


class MainWindow(QMainWindow):
    """Primary desktop window for Boom Online Background Click Manager."""

    def __init__(
        self,
        window_manager: Optional[WindowManager] = None,
        capture_service: Optional[ScreenCaptureService] = None,
        coordinate_manager: Optional[CoordinateManager] = None,
        config_manager: Optional[ConfigManager] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._window_manager = window_manager or WindowManager()
        self._capture_service = capture_service or ScreenCaptureService(self._window_manager)
        self._coordinate_manager = coordinate_manager or CoordinateManager()
        self._config_manager = config_manager or ConfigManager()

        self._active_window: Optional[WindowInfo] = None
        self._selected_point_id: Optional[int] = None
        self._capture_worker: Optional[_CaptureWorker] = None

        self.setWindowTitle("Boom Online Background Click Manager")
        self.resize(1380, 840)
        self.setMinimumSize(1040, 680)

        self._build_menu_bar()
        self._build_central_layout()
        self._build_status_bar()
        self._connect_signals()

        # Perform initial window scan after UI setup
        self.window_selector.refresh_windows()

    def _build_menu_bar(self) -> None:
        menu_bar = self.menuBar()

        file_menu = menu_bar.addMenu("&File")
        save_action = QAction("&Save Point Profile...", self)
        save_action.setShortcut("Ctrl+S")
        save_action.triggered.connect(self._on_save_profile)
        file_menu.addAction(save_action)

        load_action = QAction("&Load Point Profile...", self)
        load_action.setShortcut("Ctrl+O")
        load_action.triggered.connect(self._on_load_profile)
        file_menu.addAction(load_action)

        file_menu.addSeparator()
        exit_action = QAction("E&xit", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        view_menu = menu_bar.addMenu("&View")
        refresh_action = QAction("&Refresh Windows", self)
        refresh_action.setShortcut("F5")
        refresh_action.triggered.connect(lambda: self.window_selector.refresh_windows())
        view_menu.addAction(refresh_action)

        capture_action = QAction("&Capture Selected Window", self)
        capture_action.setShortcut("F6")
        capture_action.triggered.connect(self._trigger_capture_from_shortcut)
        view_menu.addAction(capture_action)

        help_menu = menu_bar.addMenu("&Help")
        about_action = QAction("&About", self)
        about_action.triggered.connect(self._show_about_dialog)
        help_menu.addAction(about_action)

    def _build_central_layout(self) -> None:
        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)

        main_splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left column: Area A (Window Manager) + Area D (Compatibility Tester)
        left_splitter = QSplitter(Qt.Orientation.Vertical)
        self.window_selector = WindowSelectorWidget(self._window_manager)
        self.compatibility_panel = _PhaseContainerPanel(
            title="AREA D — COMPATIBILITY TESTER",
            phase_tag="Phase 4",
            description=(
                "Inspects window existence, minimized/focus state, and safe "
                "background input compatibility without altering focus."
            ),
        )
        left_splitter.addWidget(self.window_selector)
        left_splitter.addWidget(self.compatibility_panel)
        left_splitter.setStretchFactor(0, 3)
        left_splitter.setStretchFactor(1, 1)

        # Center column: Area B (Coordinate Editor)
        self.image_viewer = ImageViewerWidget()

        # Right column: Area C (Point Manager)
        self.point_manager = PointManagerWidget()

        main_splitter.addWidget(left_splitter)
        main_splitter.addWidget(self.image_viewer)
        main_splitter.addWidget(self.point_manager)
        main_splitter.setSizes([370, 650, 340])

        root.addWidget(main_splitter)
        self.setCentralWidget(central)

    def _build_status_bar(self) -> None:
        status_bar = QStatusBar()
        self.setStatusBar(status_bar)

        self._status_target_label = QLabel("Target: None")
        self._status_phase_label = QLabel("Phase 3 Active")
        self._status_phase_label.setObjectName("badgePhase")

        status_bar.addPermanentWidget(self._status_target_label)
        status_bar.addPermanentWidget(self._status_phase_label)
        status_bar.showMessage("Ready — Capture a window, then click on the image to mark points.")

    def _connect_signals(self) -> None:
        # Area A
        self.window_selector.window_selected.connect(self._on_window_selected)
        self.window_selector.capture_requested.connect(self._on_capture_requested)
        self.window_selector.status_message.connect(self._show_status)

        # Area B
        self.image_viewer.status_message.connect(self._show_status)
        self.image_viewer.point_added_at.connect(self._on_add_point)
        self.image_viewer.point_repicked_at.connect(self._on_repick_point)
        self.image_viewer.point_selected.connect(self._on_select_point)
        self.image_viewer.delete_selected_requested.connect(self._on_delete_selected_point)
        self.image_viewer.clear_all_requested.connect(self._on_clear_all_points)

        # Area C
        self.point_manager.add_point_requested.connect(self._on_add_point)
        self.point_manager.delete_point_requested.connect(self._on_delete_point)
        self.point_manager.clear_all_requested.connect(self._on_clear_all_points)
        self.point_manager.move_up_requested.connect(self._on_move_point_up)
        self.point_manager.move_down_requested.connect(self._on_move_point_down)
        self.point_manager.save_profile_requested.connect(self._on_save_profile)
        self.point_manager.load_profile_requested.connect(self._on_load_profile)
        self.point_manager.point_selection_changed.connect(self._on_select_point)

    def _sync_point_views(self) -> None:
        points = self._coordinate_manager.points
        if self._selected_point_id is not None and not any(
            p.point_id == self._selected_point_id for p in points
        ):
            self._selected_point_id = None

        self.image_viewer.set_points(points, self._selected_point_id)
        self.point_manager.set_points(points, self._selected_point_id)

    def _on_window_selected(self, window_info: WindowInfo) -> None:
        self._active_window = window_info
        self._status_target_label.setText(
            f"Target: {window_info.title} [{window_info.hwnd_hex}] | "
            f"Client {window_info.client_size_str} | DPI {window_info.dpi}"
        )

    def _trigger_capture_from_shortcut(self) -> None:
        selected = self.window_selector.selected_window
        if selected is None:
            self._show_status("Select a window in Area A before capturing.")
            return
        self._on_capture_requested(selected)

    def _on_capture_requested(self, window_info: WindowInfo) -> None:
        if self._capture_worker is not None and self._capture_worker.isRunning():
            return

        mode = self.image_viewer.capture_mode
        self.window_selector.set_capturing(True)
        self.image_viewer.set_loading(True)
        self._show_status(f"Capturing '{window_info.title}' ({mode})...")

        self._capture_worker = _CaptureWorker(
            self._capture_service,
            hwnd=window_info.hwnd,
            mode=mode,
            parent=self,
        )
        self._capture_worker.capture_succeeded.connect(self._on_capture_succeeded)
        self._capture_worker.capture_failed.connect(self._on_capture_failed)
        self._capture_worker.finished.connect(self._on_capture_finished)
        self._capture_worker.start()

    def _on_capture_succeeded(self, result: CaptureResult) -> None:
        self._active_window = result.window_info
        self._coordinate_manager.set_reference_size(
            result.width,
            result.height,
            dpi=result.window_info.dpi,
            rescale_existing=True,
        )
        self.point_manager.set_coordinate_bounds(result.width, result.height)
        self.image_viewer.display_capture(result)
        self._sync_point_views()
        self._show_status(
            f"Captured '{result.window_info.title}' ({result.size_str}, {result.capture_mode})."
        )

    def _on_capture_failed(self, error_message: str) -> None:
        logger.warning("Capture failed: %s", error_message)
        self._show_status(f"Capture failed: {error_message}")
        QMessageBox.warning(self, "Capture Window Failed", error_message)

    def _on_capture_finished(self) -> None:
        self.window_selector.set_capturing(False)
        self.image_viewer.set_loading(False)

    # --- Coordinate & Point Manager handlers ---

    def _on_add_point(self, x: int, y: int) -> None:
        pt = self._coordinate_manager.add_point(x, y)
        self._selected_point_id = pt.point_id
        self._sync_point_views()
        self._show_status(f"Added Point #{pt.point_id} at ({pt.x}, {pt.y}).")

    def _on_repick_point(self, point_id: int, x: int, y: int) -> None:
        try:
            pt = self._coordinate_manager.update_point(point_id, x=x, y=y)
            self._selected_point_id = pt.point_id
            self._sync_point_views()
            self._show_status(f"Repicked Point #{pt.point_id} -> ({pt.x}, {pt.y}).")
        except (KeyError, ValueError) as exc:
            self._show_status(f"Failed to repick point: {exc}")

    def _on_select_point(self, point_id: Optional[int]) -> None:
        self._selected_point_id = point_id
        self._sync_point_views()

    def _on_delete_selected_point(self) -> None:
        if self._selected_point_id is not None:
            self._on_delete_point(self._selected_point_id)

    def _on_delete_point(self, point_id: int) -> None:
        if self._coordinate_manager.remove_point(point_id):
            if self._selected_point_id == point_id:
                self._selected_point_id = None
            self._sync_point_views()
            self._show_status(f"Deleted Point #{point_id}.")

    def _on_clear_all_points(self) -> None:
        if len(self._coordinate_manager) == 0:
            return
        self._coordinate_manager.clear_points()
        self._selected_point_id = None
        self._sync_point_views()
        self._show_status("Cleared all marked points.")

    def _on_move_point_up(self, point_id: int) -> None:
        new_id = self._coordinate_manager.move_point_up(point_id)
        if new_id is not None:
            self._selected_point_id = new_id
            self._sync_point_views()
            self._show_status(f"Moved Point #{point_id} up to #{new_id}.")

    def _on_move_point_down(self, point_id: int) -> None:
        new_id = self._coordinate_manager.move_point_down(point_id)
        if new_id is not None:
            self._selected_point_id = new_id
            self._sync_point_views()
            self._show_status(f"Moved Point #{point_id} down to #{new_id}.")

    def _on_save_profile(self) -> None:
        if len(self._coordinate_manager) == 0:
            self._show_status("No points to save. Mark at least one point first.")
            return

        default_path = str(self._config_manager.profiles_dir / "boom_profile.json")
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Coordinate Profile",
            default_path,
            "JSON Profiles (*.json)",
        )
        if not file_path:
            return

        path = Path(file_path)
        profile = self._coordinate_manager.to_profile(
            name=path.stem,
            window_title=self._active_window.title if self._active_window else "",
            capture_mode=self.image_viewer.capture_mode,
        )
        try:
            saved = self._config_manager.save_profile(profile, path)
            self._show_status(f"Saved {len(profile.points)} point(s) to '{saved.name}'.")
        except ConfigError as exc:
            QMessageBox.warning(self, "Save Profile Failed", str(exc))

    def _on_load_profile(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Load Coordinate Profile",
            str(self._config_manager.profiles_dir),
            "JSON Profiles (*.json)",
        )
        if not file_path:
            return

        try:
            profile = self._config_manager.load_profile(Path(file_path))
        except ConfigError as exc:
            QMessageBox.warning(self, "Load Profile Failed", str(exc))
            return

        self._coordinate_manager.load_profile(profile, rescale_to_current=True)
        self._selected_point_id = 1 if len(self._coordinate_manager) > 0 else None
        self._sync_point_views()
        self._show_status(
            f"Loaded profile '{profile.name}' ({len(self._coordinate_manager)} point(s))."
        )

    def _show_status(self, message: str) -> None:
        self.statusBar().showMessage(message, 6000)

    def closeEvent(self, event) -> None:  # noqa: N802
        self.window_selector.shutdown()
        if self._capture_worker is not None and self._capture_worker.isRunning():
            self._capture_worker.wait(1500)
        super().closeEvent(event)

    def _show_about_dialog(self) -> None:
        QMessageBox.information(
            self,
            "About Boom Online Background Click Manager",
            (
                "Boom Online Background Click Manager\n\n"
                "Desktop utility for window inspection, coordinate mapping, "
                "profile management, and background compatibility diagnostics.\n\n"
                "Current Milestone: Phase 3 (Coordinate Editor, Point Manager & JSON Profiles)"
            ),
        )
