"""Area C — Point Manager panel for listing, reordering, adding, removing, and saving points."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from models.point_model import ClickPoint


class PointManagerWidget(QWidget):
    """UI widget for Area C: manages the ordered table of marked relative coordinates."""

    add_point_requested = Signal(int, int)  # (x, y)
    delete_point_requested = Signal(int)  # point_id
    clear_all_requested = Signal()
    move_up_requested = Signal(int)  # point_id
    move_down_requested = Signal(int)  # point_id
    save_profile_requested = Signal()
    load_profile_requested = Signal()
    point_selection_changed = Signal(object)  # Optional[int]

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._points: list[ClickPoint] = []
        self._suppress_selection_signal: bool = False

        self._build_ui()
        self._connect_signals()

    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)

        group = QGroupBox("AREA C — POINT MANAGER")
        group_layout = QVBoxLayout(group)
        group_layout.setSpacing(10)

        # Point table: ID | X | Y | Status
        self.point_table = QTableWidget(0, 4)
        self.point_table.setHorizontalHeaderLabels(["ID", "X", "Y", "Status"])
        self.point_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.point_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.point_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.point_table.setAlternatingRowColors(True)
        self.point_table.verticalHeader().setVisible(False)
        self.point_table.setShowGrid(False)

        header = self.point_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)

        group_layout.addWidget(self.point_table, stretch=1)

        # Manual coordinate add bar
        add_card = QFrame()
        add_card.setObjectName("infoCard")
        add_layout = QHBoxLayout(add_card)
        add_layout.setContentsMargins(8, 6, 8, 6)
        add_layout.setSpacing(6)

        lbl_x = QLabel("X:")
        lbl_x.setObjectName("detailKey")
        self.spin_x = QSpinBox()
        self.spin_x.setRange(0, 10000)

        lbl_y = QLabel("Y:")
        lbl_y.setObjectName("detailKey")
        self.spin_y = QSpinBox()
        self.spin_y.setRange(0, 10000)

        self.add_btn = QPushButton("Add Point")
        self.add_btn.setObjectName("primaryButton")
        self.add_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        add_layout.addWidget(lbl_x)
        add_layout.addWidget(self.spin_x, stretch=1)
        add_layout.addWidget(lbl_y)
        add_layout.addWidget(self.spin_y, stretch=1)
        add_layout.addWidget(self.add_btn)

        group_layout.addWidget(add_card)

        # Reorder & Delete controls
        order_bar = QHBoxLayout()
        order_bar.setSpacing(6)

        self.up_btn = QPushButton("Up")
        self.up_btn.setToolTip("Move selected point earlier in sequence")
        self.down_btn = QPushButton("Down")
        self.down_btn.setToolTip("Move selected point later in sequence")
        self.delete_btn = QPushButton("Delete")
        self.clear_btn = QPushButton("Clear All")

        for btn in (self.up_btn, self.down_btn, self.delete_btn, self.clear_btn):
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setEnabled(False)

        order_bar.addWidget(self.up_btn)
        order_bar.addWidget(self.down_btn)
        order_bar.addWidget(self.delete_btn)
        order_bar.addWidget(self.clear_btn)
        group_layout.addLayout(order_bar)

        # Save / Load JSON profile buttons
        profile_bar = QHBoxLayout()
        profile_bar.setSpacing(8)

        self.save_btn = QPushButton("Save List")
        self.save_btn.setObjectName("accentButton")
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.load_btn = QPushButton("Load List")
        self.load_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        profile_bar.addWidget(self.save_btn, stretch=1)
        profile_bar.addWidget(self.load_btn, stretch=1)
        group_layout.addLayout(profile_bar)

        # Summary label
        self._summary_label = QLabel("Total points: 0")
        self._summary_label.setObjectName("sectionHint")
        group_layout.addWidget(self._summary_label)

        root_layout.addWidget(group)

    def _connect_signals(self) -> None:
        self.point_table.itemSelectionChanged.connect(self._on_table_selection_changed)
        self.add_btn.clicked.connect(self._on_add_clicked)
        self.delete_btn.clicked.connect(self._on_delete_clicked)
        self.clear_btn.clicked.connect(self.clear_all_requested.emit)
        self.up_btn.clicked.connect(self._on_move_up_clicked)
        self.down_btn.clicked.connect(self._on_move_down_clicked)
        self.save_btn.clicked.connect(self.save_profile_requested.emit)
        self.load_btn.clicked.connect(self.load_profile_requested.emit)

    def set_coordinate_bounds(self, width: int, height: int) -> None:
        """Update spinbox max bounds to match the currently captured image."""
        if width > 0:
            self.spin_x.setMaximum(width - 1)
        if height > 0:
            self.spin_y.setMaximum(height - 1)

    def set_points(
        self,
        points: list[ClickPoint],
        selected_point_id: Optional[int] = None,
    ) -> None:
        """Refresh table rows and keep selection synced with Coordinate Editor."""
        self._suppress_selection_signal = True
        try:
            self._points = list(points)
            self.point_table.setRowCount(len(self._points))

            selected_row = -1
            for row, pt in enumerate(self._points):
                id_item = QTableWidgetItem(str(pt.point_id))
                x_item = QTableWidgetItem(str(pt.x))
                y_item = QTableWidgetItem(str(pt.y))
                status_item = QTableWidgetItem(pt.status)

                for item in (id_item, x_item, y_item, status_item):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

                self.point_table.setItem(row, 0, id_item)
                self.point_table.setItem(row, 1, x_item)
                self.point_table.setItem(row, 2, y_item)
                self.point_table.setItem(row, 3, status_item)

                if selected_point_id is not None and pt.point_id == selected_point_id:
                    selected_row = row

            if selected_row >= 0:
                self.point_table.selectRow(selected_row)
            else:
                self.point_table.clearSelection()

            self._summary_label.setText(f"Total points: {len(self._points)}")
            self._update_button_states()
        finally:
            self._suppress_selection_signal = False

    def selected_point_id(self) -> Optional[int]:
        row = self.point_table.currentRow()
        if 0 <= row < len(self._points):
            return self._points[row].point_id
        return None

    def _update_button_states(self) -> None:
        row = self.point_table.currentRow()
        has_points = len(self._points) > 0
        has_selection = 0 <= row < len(self._points)

        self.clear_btn.setEnabled(has_points)
        self.delete_btn.setEnabled(has_selection)
        self.up_btn.setEnabled(has_selection and row > 0)
        self.down_btn.setEnabled(has_selection and row < len(self._points) - 1)

    def _on_table_selection_changed(self) -> None:
        self._update_button_states()
        if self._suppress_selection_signal:
            return
        self.point_selection_changed.emit(self.selected_point_id())

    def _on_add_clicked(self) -> None:
        self.add_point_requested.emit(self.spin_x.value(), self.spin_y.value())

    def _on_delete_clicked(self) -> None:
        pid = self.selected_point_id()
        if pid is not None:
            self.delete_point_requested.emit(pid)

    def _on_move_up_clicked(self) -> None:
        pid = self.selected_point_id()
        if pid is not None:
            self.move_up_requested.emit(pid)

    def _on_move_down_clicked(self) -> None:
        pid = self.selected_point_id()
        if pid is not None:
            self.move_down_requested.emit(pid)
