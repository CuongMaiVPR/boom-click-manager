"""Area A — Window Manager panel for discovering, inspecting, and selecting windows."""

from __future__ import annotations

import logging
from typing import Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.window_manager import WindowManager
from models.window_model import WindowInfo

logger = logging.getLogger(__name__)


class _WindowRefreshWorker(QThread):
    """Background worker thread to enumerate Windows without blocking the UI thread."""

    windows_loaded = Signal(list)
    error_occurred = Signal(str)

    def __init__(
        self,
        window_manager: WindowManager,
        filter_text: str = "",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._window_manager = window_manager
        self._filter_text = filter_text

    def run(self) -> None:
        try:
            windows = self._window_manager.list_windows(filter_text=self._filter_text)
            self.windows_loaded.emit(windows)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Error while refreshing window list")
            self.error_occurred.emit(str(exc))


class WindowSelectorWidget(QWidget):
    """UI widget for Area A: Window discovery, selection, and live window metadata."""

    window_selected = Signal(object)  # Emits WindowInfo
    capture_requested = Signal(object)  # Emits WindowInfo
    status_message = Signal(str)

    def __init__(
        self,
        window_manager: WindowManager,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._window_manager = window_manager
        self._windows: list[WindowInfo] = []
        self._selected_window: Optional[WindowInfo] = None
        self._refresh_worker: Optional[_WindowRefreshWorker] = None

        self._build_ui()
        self._connect_signals()

    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)

        group = QGroupBox("AREA A — WINDOW MANAGER")
        group_layout = QVBoxLayout(group)
        group_layout.setSpacing(10)

        # Filter + Refresh bar
        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)

        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText("Filter window title (e.g. Boom)...")
        self.filter_input.setClearButtonEnabled(True)

        self.refresh_btn = QPushButton("Refresh Windows")
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        top_bar.addWidget(self.filter_input, stretch=1)
        top_bar.addWidget(self.refresh_btn)
        group_layout.addLayout(top_bar)

        # Open windows table
        self.window_table = QTableWidget(0, 4)
        self.window_table.setHorizontalHeaderLabels(["Window Title", "Handle", "Size", "State"])
        self.window_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.window_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.window_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.window_table.setAlternatingRowColors(True)
        self.window_table.verticalHeader().setVisible(False)
        self.window_table.setShowGrid(False)

        header = self.window_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)

        group_layout.addWidget(self.window_table, stretch=1)

        # Selected window details card
        details_card = QFrame()
        details_card.setObjectName("infoCard")
        details_grid = QGridLayout(details_card)
        details_grid.setContentsMargins(10, 8, 10, 8)
        details_grid.setHorizontalSpacing(10)
        details_grid.setVerticalSpacing(6)

        self._val_title = self._add_detail_row(details_grid, 0, "Selected:")
        self._val_handle = self._add_detail_row(details_grid, 1, "Handle (HWND):")
        self._val_size = self._add_detail_row(details_grid, 2, "Window Size:")
        self._val_client = self._add_detail_row(details_grid, 3, "Client Size:")
        self._val_dpi = self._add_detail_row(details_grid, 4, "DPI / Scale:")
        self._val_state = self._add_detail_row(details_grid, 5, "State / PID:")

        group_layout.addWidget(details_card)

        # Action buttons
        action_bar = QHBoxLayout()
        action_bar.setSpacing(8)

        self.select_btn = QPushButton("Select Window")
        self.select_btn.setObjectName("primaryButton")
        self.select_btn.setEnabled(False)
        self.select_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.capture_btn = QPushButton("Capture Window")
        self.capture_btn.setObjectName("accentButton")
        self.capture_btn.setEnabled(False)
        self.capture_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        action_bar.addWidget(self.select_btn, stretch=1)
        action_bar.addWidget(self.capture_btn, stretch=1)
        group_layout.addLayout(action_bar)

        root_layout.addWidget(group)

    @staticmethod
    def _add_detail_row(grid: QGridLayout, row: int, label_text: str) -> QLabel:
        key_label = QLabel(label_text)
        key_label.setObjectName("detailKey")
        val_label = QLabel("—")
        val_label.setObjectName("detailValue")
        val_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        val_label.setWordWrap(False)
        grid.addWidget(key_label, row, 0, Qt.AlignmentFlag.AlignLeft)
        grid.addWidget(val_label, row, 1, Qt.AlignmentFlag.AlignLeft)
        grid.setColumnStretch(1, 1)
        return val_label

    def _connect_signals(self) -> None:
        self.refresh_btn.clicked.connect(self.refresh_windows)
        self.filter_input.returnPressed.connect(self.refresh_windows)
        self.window_table.itemSelectionChanged.connect(self._on_table_selection_changed)
        self.window_table.cellDoubleClicked.connect(self._on_row_double_clicked)
        self.select_btn.clicked.connect(self._on_select_clicked)
        self.capture_btn.clicked.connect(self._on_capture_clicked)

    @property
    def selected_window(self) -> Optional[WindowInfo]:
        return self._selected_window

    def refresh_windows(self) -> None:
        """Asynchronously refresh the list of open desktop windows."""
        if self._refresh_worker is not None and self._refresh_worker.isRunning():
            return

        self.refresh_btn.setEnabled(False)
        self.refresh_btn.setText("Refreshing...")
        self.status_message.emit("Scanning open Windows...")

        self._refresh_worker = _WindowRefreshWorker(
            self._window_manager,
            filter_text=self.filter_input.text(),
            parent=self,
        )
        self._refresh_worker.windows_loaded.connect(self._on_windows_loaded)
        self._refresh_worker.error_occurred.connect(self._on_refresh_error)
        self._refresh_worker.finished.connect(self._on_refresh_finished)
        self._refresh_worker.start()

    def _on_windows_loaded(self, windows: list[WindowInfo]) -> None:
        previous_hwnd = self._selected_window.hwnd if self._selected_window else None
        self._windows = windows
        self.window_table.setRowCount(len(windows))

        restored_row = -1
        for row, win in enumerate(windows):
            title_item = QTableWidgetItem(win.title)
            title_item.setToolTip(f"{win.title}\nClass: {win.class_name}\nPID: {win.pid}")

            hwnd_item = QTableWidgetItem(win.hwnd_hex)
            hwnd_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            size_item = QTableWidgetItem(win.size_str)
            size_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            state_item = QTableWidgetItem(win.status_label)
            state_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            self.window_table.setItem(row, 0, title_item)
            self.window_table.setItem(row, 1, hwnd_item)
            self.window_table.setItem(row, 2, size_item)
            self.window_table.setItem(row, 3, state_item)

            if previous_hwnd is not None and win.hwnd == previous_hwnd:
                restored_row = row

        if restored_row >= 0:
            self.window_table.selectRow(restored_row)
            self._update_selected_window(windows[restored_row], emit_signal=False)
        elif self._selected_window is not None:
            # Keep detail card fresh if selected window still exists
            refreshed = self._window_manager.get_window_info(self._selected_window.hwnd)
            if refreshed is not None:
                self._update_selected_window(refreshed, emit_signal=False)
            else:
                self._clear_selected_window()

        self.status_message.emit(f"Found {len(windows)} open window(s).")

    def _on_refresh_error(self, error_msg: str) -> None:
        self.status_message.emit(f"Failed to refresh windows: {error_msg}")

    def _on_refresh_finished(self) -> None:
        self.refresh_btn.setEnabled(True)
        self.refresh_btn.setText("Refresh Windows")

    def set_capturing(self, capturing: bool) -> None:
        """Toggle Capture button state while a background capture is running."""
        if capturing:
            self.capture_btn.setEnabled(False)
            self.capture_btn.setText("Capturing...")
        else:
            self.capture_btn.setText("Capture Window")
            self.capture_btn.setEnabled(self._selected_window is not None)

    def shutdown(self) -> None:
        """Wait for any in-flight background worker to finish before closing."""
        if self._refresh_worker is not None and self._refresh_worker.isRunning():
            self._refresh_worker.wait(1500)

    def _get_highlighted_window(self) -> Optional[WindowInfo]:
        row = self.window_table.currentRow()
        if 0 <= row < len(self._windows):
            return self._windows[row]
        return None

    def _on_table_selection_changed(self) -> None:
        has_row = self._get_highlighted_window() is not None
        self.select_btn.setEnabled(has_row)

    def _on_row_double_clicked(self, _row: int, _col: int) -> None:
        self._on_select_clicked()

    def _on_select_clicked(self) -> None:
        candidate = self._get_highlighted_window()
        if candidate is None:
            return

        live_info = self._window_manager.get_window_info(candidate.hwnd)
        if live_info is None:
            self.status_message.emit(
                f"Window {candidate.hwnd_hex} no longer exists. Please refresh."
            )
            self._clear_selected_window()
            return

        self._update_selected_window(live_info, emit_signal=True)

    def _on_capture_clicked(self) -> None:
        if self._selected_window is None:
            return

        live_info = self._window_manager.get_window_info(self._selected_window.hwnd)
        if live_info is None:
            self.status_message.emit("Selected window was closed. Please select another window.")
            self._clear_selected_window()
            return

        self._update_selected_window(live_info, emit_signal=False)
        self.capture_requested.emit(live_info)

    def _update_selected_window(self, info: WindowInfo, *, emit_signal: bool) -> None:
        self._selected_window = info
        display_title = info.title if len(info.title) <= 36 else f"{info.title[:33]}..."
        self._val_title.setText(display_title)
        self._val_title.setToolTip(info.title)
        self._val_handle.setText(f"{info.hwnd_hex} ({info.hwnd})")
        self._val_size.setText(info.size_str)
        self._val_client.setText(info.client_size_str)
        self._val_dpi.setText(f"{info.dpi} DPI ({info.dpi_scale:.2f}x)")
        self._val_state.setText(f"{info.status_label} | PID {info.pid}")
        self.capture_btn.setEnabled(True)

        if emit_signal:
            logger.info("Window selected: %s (%s)", info.title, info.hwnd_hex)
            self.window_selected.emit(info)
            self.status_message.emit(
                f"Selected: {info.title} [{info.hwnd_hex}] ({info.client_size_str})"
            )

    def _clear_selected_window(self) -> None:
        self._selected_window = None
        for lbl in (
            self._val_title,
            self._val_handle,
            self._val_size,
            self._val_client,
            self._val_dpi,
            self._val_state,
        ):
            lbl.setText("—")
        self.capture_btn.setEnabled(False)
