"""Minimalist one-click UI for scanning BoomViet.exe tabs and running synchronized clicks."""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.action_runner import ActionRunnerError, BackgroundClickRunner
from core.config_manager import ConfigError, ConfigManager
from core.window_manager import WindowManager
from models.point_model import PointProfile
from models.window_model import WindowInfo
from ui.main_window import MainWindow

logger = logging.getLogger(__name__)

_TARGET_PROCESS = "BoomViet.exe"
_DEFAULT_PROFILE_NAME = "boom_tao_phong_su_kien_2.json"


class _ScanProcessWorker(QThread):
    """Scans open windows for BoomViet.exe without blocking the UI thread."""

    scan_finished = Signal(list)  # list[WindowInfo]
    scan_error = Signal(str)

    def __init__(
        self,
        window_manager: WindowManager,
        process_name: str = _TARGET_PROCESS,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._window_manager = window_manager
        self._process_name = process_name

    def run(self) -> None:
        try:
            matches = self._window_manager.find_boom_windows(self._process_name)
            self.scan_finished.emit(matches)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Error scanning for %s", self._process_name)
            self.scan_error.emit(str(exc))


class _RunSequenceWorker(QThread):
    """Executes the click sequence in parallel across selected BoomViet.exe tabs."""

    step_progress = Signal(int, int, str)  # (done_steps, total_steps, description)
    run_completed = Signal(dict, bool)  # ({hwnd: completed}, was_cancelled)
    run_failed = Signal(str)

    def __init__(
        self,
        runner: BackgroundClickRunner,
        hwnds: list[int],
        profile: PointProfile,
        delay_ms: int,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._runner = runner
        self._hwnds = list(hwnds)
        self._profile = profile
        self._delay_ms = delay_ms
        self._cancel_event = threading.Event()
        self._lock = threading.Lock()
        self._completed_steps = 0
        self._total_steps = len(self._hwnds) * len(self._profile.points)

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        try:
            results = self._runner.run_sequence_multi(
                hwnds=self._hwnds,
                points=self._profile.points,
                delay_ms=self._delay_ms,
                cancel_event=self._cancel_event,
                on_step=self._emit_step,
            )
            self.run_completed.emit(results, self._cancel_event.is_set())
        except ActionRunnerError as exc:
            self.run_failed.emit(str(exc))
        except Exception as exc:  # noqa: BLE001
            logger.exception("Unexpected error during click sequence")
            self.run_failed.emit(f"Lỗi không mong muốn: {exc}")

    def _emit_step(self, hwnd: int, idx: int, total: int, pt, x: int, y: int) -> None:
        label = pt.label or f"Điểm #{pt.point_id}"
        with self._lock:
            self._completed_steps += 1
            done = self._completed_steps
        prefix = f"[0x{hwnd:08X}] " if len(self._hwnds) > 1 else ""
        self.step_progress.emit(done, self._total_steps, f"{prefix}[{idx}/{total}] {label} -> ({x}, {y})")


class SimpleRunnerWindow(QMainWindow):
    """Compact, simple menu: Scan BoomViet.exe -> Auto-select all tabs -> Run."""

    def __init__(
        self,
        window_manager: Optional[WindowManager] = None,
        config_manager: Optional[ConfigManager] = None,
        runner: Optional[BackgroundClickRunner] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._window_manager = window_manager or WindowManager()
        self._config_manager = config_manager or ConfigManager()
        self._runner = runner or BackgroundClickRunner(self._window_manager)

        self._matched_windows: list[WindowInfo] = []
        self._profile: Optional[PointProfile] = None

        self._scan_worker: Optional[_ScanProcessWorker] = None
        self._run_worker: Optional[_RunSequenceWorker] = None
        self._editor_window: Optional[MainWindow] = None

        self.setWindowTitle("Boom Online — Quick Runner")
        self.resize(500, 600)
        self.setMinimumSize(450, 520)

        self._build_ui()
        self._connect_signals()
        self._load_default_profile()
        self.scan_boomviet()

    def _build_ui(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        # Title
        title = QLabel("Boom Online Quick Runner")
        title.setStyleSheet("font-size: 18px; font-weight: 700; color: #F8FAFC;")
        subtitle = QLabel("Quét BoomViet.exe → Tự động chọn (hỗ trợ nhiều tab đồng bộ) → Bấm thực thi")
        subtitle.setObjectName("sectionHint")
        root.addWidget(title)
        root.addWidget(subtitle)

        # Card 1: Target BoomViet.exe scanner + multi-tab checklist
        scan_card = QFrame()
        scan_card.setObjectName("infoCard")
        scan_layout = QVBoxLayout(scan_card)
        scan_layout.setContentsMargins(12, 12, 12, 12)
        scan_layout.setSpacing(8)

        scan_top = QHBoxLayout()
        self._status_badge = QLabel("Đang kiểm tra BoomViet.exe...")
        self._status_badge.setStyleSheet("font-weight: 600; color: #94A3B8;")

        self.scan_btn = QPushButton("Quét tab BoomViet.exe")
        self.scan_btn.setObjectName("accentButton")
        self.scan_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        scan_top.addWidget(self._status_badge, stretch=1)
        scan_top.addWidget(self.scan_btn)
        scan_layout.addLayout(scan_top)

        self.tab_list = QListWidget()
        self.tab_list.setMaximumHeight(110)
        self.tab_list.setStyleSheet(
            "QListWidget { background-color: #0F172A; border: 1px solid #1E293B; border-radius: 6px; padding: 4px; }"
            "QListWidget::item { padding: 4px; color: #E2E8F0; }"
        )
        scan_layout.addWidget(self.tab_list)

        self._target_detail = QLabel("Chưa chọn cửa sổ.")
        self._target_detail.setObjectName("sectionHint")
        self._target_detail.setWordWrap(True)
        scan_layout.addWidget(self._target_detail)

        root.addWidget(scan_card)

        # Card 2: Profile & Delay
        cfg_card = QFrame()
        cfg_card.setObjectName("infoCard")
        cfg_layout = QVBoxLayout(cfg_card)
        cfg_layout.setContentsMargins(12, 10, 12, 10)
        cfg_layout.setSpacing(8)

        profile_row = QHBoxLayout()
        self._profile_label = QLabel("Profile: chưa nạp")
        self._profile_label.setObjectName("detailValue")

        self.load_profile_btn = QPushButton("Đổi JSON")
        self.load_profile_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.editor_btn = QPushButton("Chỉnh tọa độ")
        self.editor_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.editor_btn.setToolTip("Mở giao diện nâng cao để chụp ảnh và chỉnh điểm click")

        profile_row.addWidget(self._profile_label, stretch=1)
        profile_row.addWidget(self.load_profile_btn)
        profile_row.addWidget(self.editor_btn)
        cfg_layout.addLayout(profile_row)

        delay_row = QHBoxLayout()
        delay_lbl = QLabel("Độ trễ mỗi bước (ms):")
        delay_lbl.setObjectName("detailKey")
        self.delay_spin = QSpinBox()
        self.delay_spin.setRange(100, 5000)
        self.delay_spin.setSingleStep(50)
        self.delay_spin.setValue(600)
        self.delay_spin.setSuffix(" ms")

        delay_row.addWidget(delay_lbl)
        delay_row.addStretch(1)
        delay_row.addWidget(self.delay_spin)
        cfg_layout.addLayout(delay_row)

        root.addWidget(cfg_card)

        # Action Buttons
        action_row = QHBoxLayout()
        action_row.setSpacing(10)

        self.run_btn = QPushButton("BẮT ĐẦU THỰC THI")
        self.run_btn.setObjectName("primaryButton")
        self.run_btn.setMinimumHeight(44)
        self.run_btn.setEnabled(False)
        self.run_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.stop_btn = QPushButton("Dừng")
        self.stop_btn.setMinimumHeight(44)
        self.stop_btn.setFixedWidth(90)
        self.stop_btn.setEnabled(False)
        self.stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        action_row.addWidget(self.run_btn, stretch=1)
        action_row.addWidget(self.stop_btn)
        root.addLayout(action_row)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        root.addWidget(self.progress_bar)

        # Live step log
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setPlaceholderText("Nhật ký thực thi sẽ hiển thị tại đây...")
        root.addWidget(self.log_view, stretch=1)

        self.setCentralWidget(central)

    def _connect_signals(self) -> None:
        self.scan_btn.clicked.connect(self.scan_boomviet)
        self.tab_list.itemChanged.connect(lambda _item: self._update_run_button())
        self.load_profile_btn.clicked.connect(self._on_load_profile_clicked)
        self.editor_btn.clicked.connect(self._open_editor)
        self.run_btn.clicked.connect(self._on_run_clicked)
        self.stop_btn.clicked.connect(self._on_stop_clicked)

    def _append_log(self, text: str) -> None:
        self.log_view.appendPlainText(text)

    def _get_checked_windows(self) -> list[WindowInfo]:
        checked: list[WindowInfo] = []
        for idx in range(self.tab_list.count()):
            item = self.tab_list.item(idx)
            if item.checkState() == Qt.CheckState.Checked and idx < len(self._matched_windows):
                checked.append(self._matched_windows[idx])
        return checked

    def _load_default_profile(self) -> None:
        default_path = self._config_manager.profiles_dir / _DEFAULT_PROFILE_NAME
        if not default_path.exists():
            self._profile = None
            self._profile_label.setText("Profile: chưa có (bấm Đổi JSON)")
            self._update_run_button()
            return
        try:
            self._profile = self._config_manager.load_profile(default_path)
            self._update_profile_label()
            self._append_log(
                f"Đã nạp sẵn profile '{self._profile.name}' ({len(self._profile.points)} bước)."
            )
        except ConfigError as exc:
            self._append_log(f"Không nạp được profile mặc định: {exc}")
        self._update_run_button()

    def _update_profile_label(self) -> None:
        if self._profile is None:
            self._profile_label.setText("Profile: chưa nạp")
        else:
            count = len(self._profile.points)
            self._profile_label.setText(f"{self._profile.name} ({count} bước)")
        self._update_run_button()

    def _update_run_button(self) -> None:
        running = self._run_worker is not None and self._run_worker.isRunning()
        checked = self._get_checked_windows()
        has_profile = self._profile is not None and len(self._profile.points) > 0
        can_run = not running and len(checked) > 0 and has_profile

        if has_profile and self._profile is not None:
            steps = len(self._profile.points)
            tab_suffix = f" × {len(checked)} tab" if len(checked) > 1 else ""
            self.run_btn.setText(f"BẮT ĐẦU THỰC THI ({steps} bước{tab_suffix})")
        else:
            self.run_btn.setText("BẮT ĐẦU THỰC THI")

        self.run_btn.setEnabled(can_run)
        self.stop_btn.setEnabled(running)
        self.scan_btn.setEnabled(not running)

    def scan_boomviet(self) -> None:
        """Scan all open tabs/windows for BoomViet.exe and auto-select them."""
        if self._scan_worker is not None and self._scan_worker.isRunning():
            return

        self.scan_btn.setEnabled(False)
        self.scan_btn.setText("Đang quét...")
        self._status_badge.setText("Đang quét BoomViet.exe...")
        self._status_badge.setStyleSheet("font-weight: 600; color: #38BDF8;")

        self._scan_worker = _ScanProcessWorker(
            self._window_manager,
            process_name=_TARGET_PROCESS,
            parent=self,
        )
        self._scan_worker.scan_finished.connect(self._on_scan_finished)
        self._scan_worker.scan_error.connect(self._on_scan_error)
        self._scan_worker.finished.connect(self._on_scan_done)
        self._scan_worker.start()

    def _on_scan_finished(self, matches: list[WindowInfo]) -> None:
        self._matched_windows = matches
        self.tab_list.blockSignals(True)
        self.tab_list.clear()

        if not matches:
            self._status_badge.setText("✕ Không tìm thấy BoomViet.exe")
            self._status_badge.setStyleSheet("font-weight: 700; color: #F87171;")
            self._target_detail.setText("Hãy mở game BoomViet.exe rồi bấm 'Quét tab BoomViet.exe'.")
            self._append_log("Quét xong: không tìm thấy cửa sổ BoomViet.exe nào đang mở.")
        else:
            for win in matches:
                text = (
                    f"{win.title}  [{win.hwnd_hex}]  "
                    f"({win.client_size_str} | {win.status_label})"
                )
                item = QListWidgetItem(text)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked)
                self.tab_list.addItem(item)

            self._status_badge.setText(f"✓ Tìm thấy {len(matches)} tab BoomViet.exe")
            self._status_badge.setStyleSheet("font-weight: 700; color: #4ADE80;")
            self._target_detail.setText(
                "Đã tự động tick tất cả tab BoomViet.exe (bỏ tick nếu muốn loại trừ tab)."
            )
            self._append_log(
                f"Tìm thấy {len(matches)} tab BoomViet.exe → Đã tự động chọn sẵn."
            )

        self.tab_list.blockSignals(False)
        self._update_run_button()

    def _on_scan_error(self, message: str) -> None:
        self._status_badge.setText("Lỗi khi quét cửa sổ")
        self._status_badge.setStyleSheet("font-weight: 700; color: #F87171;")
        self._append_log(f"Lỗi quét: {message}")

    def _on_scan_done(self) -> None:
        self.scan_btn.setText("Quét tab BoomViet.exe")
        self._update_run_button()

    def _on_load_profile_clicked(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Chọn file JSON tọa độ",
            str(self._config_manager.profiles_dir),
            "JSON Profiles (*.json)",
        )
        if not file_path:
            return
        try:
            self._profile = self._config_manager.load_profile(Path(file_path))
            self._update_profile_label()
            self._append_log(
                f"Đã đổi profile: '{self._profile.name}' ({len(self._profile.points)} bước)."
            )
        except ConfigError as exc:
            QMessageBox.warning(self, "Lỗi nạp JSON", str(exc))
        self._update_run_button()

    def _open_editor(self) -> None:
        if self._editor_window is None:
            self._editor_window = MainWindow(
                window_manager=self._window_manager,
                config_manager=self._config_manager,
            )
        self._editor_window.show()
        self._editor_window.raise_()
        self._editor_window.activateWindow()

    def _on_run_clicked(self) -> None:
        checked = self._get_checked_windows()
        if not checked or self._profile is None:
            return
        if self._run_worker is not None and self._run_worker.isRunning():
            return

        hwnds = [w.hwnd for w in checked]
        total = len(hwnds) * len(self._profile.points)
        self.progress_bar.setRange(0, total)
        self.progress_bar.setValue(0)
        self._append_log(
            f"--- Bắt đầu chạy đồng bộ {len(self._profile.points)} bước trên {len(hwnds)} tab "
            f"(delay {self.delay_spin.value()} ms) ---"
        )

        self._run_worker = _RunSequenceWorker(
            runner=self._runner,
            hwnds=hwnds,
            profile=self._profile,
            delay_ms=self.delay_spin.value(),
            parent=self,
        )
        self._run_worker.step_progress.connect(self._on_step_progress)
        self._run_worker.run_completed.connect(self._on_run_completed)
        self._run_worker.run_failed.connect(self._on_run_failed)
        self._run_worker.finished.connect(self._update_run_button)
        self._run_worker.start()
        self._update_run_button()

    def _on_stop_clicked(self) -> None:
        if self._run_worker is not None and self._run_worker.isRunning():
            self._run_worker.cancel()
            self._append_log("Đang dừng chuỗi hành động...")

    def _on_step_progress(self, done: int, total: int, description: str) -> None:
        self.progress_bar.setMaximum(total)
        self.progress_bar.setValue(done)
        self._append_log(description)

    def _on_run_completed(self, results: dict[int, int], was_cancelled: bool) -> None:
        summary = ", ".join(f"0x{h:08X}: {c} bước" for h, c in results.items())
        if was_cancelled:
            self._append_log(f"Đã dừng ({summary}).")
        else:
            self._append_log(f"✓ Hoàn thành đồng bộ ({summary})!")

    def _on_run_failed(self, error_message: str) -> None:
        self._append_log(f"✕ Lỗi: {error_message}")
        QMessageBox.warning(self, "Không thể thực thi", error_message)

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._run_worker is not None and self._run_worker.isRunning():
            self._run_worker.cancel()
            self._run_worker.wait(1500)
        if self._scan_worker is not None and self._scan_worker.isRunning():
            self._scan_worker.wait(1500)
        if self._editor_window is not None:
            self._editor_window.close()
        super().closeEvent(event)
