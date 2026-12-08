"""Dark-theme login dialog gating access to the main menu."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.auth_manager import AuthManager


class LoginDialog(QDialog):
    """Modal authentication dialog displayed before launching the main application."""

    def __init__(
        self,
        auth_manager: Optional[AuthManager] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._auth_manager = auth_manager or AuthManager()
        self._authenticated_user: Optional[str] = None

        self.setWindowTitle("Đăng nhập — Boom Online Click Manager")
        self.setFixedSize(380, 310)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)

        self._build_ui()
        self._connect_signals()

    @property
    def authenticated_user(self) -> Optional[str]:
        return self._authenticated_user

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 20)
        root.setSpacing(12)

        title = QLabel("Boom Online Click Manager")
        title.setStyleSheet("font-size: 17px; font-weight: 700; color: #F8FAFC;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        subtitle = QLabel("Vui lòng đăng nhập để vào menu chính")
        subtitle.setObjectName("sectionHint")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)

        root.addWidget(title)
        root.addWidget(subtitle)

        card = QFrame()
        card.setObjectName("infoCard")
        form = QVBoxLayout(card)
        form.setContentsMargins(14, 14, 14, 14)
        form.setSpacing(8)

        lbl_user = QLabel("Tài khoản:")
        lbl_user.setObjectName("detailKey")
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Nhập tài khoản...")

        lbl_pass = QLabel("Mật khẩu:")
        lbl_pass.setObjectName("detailKey")
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Nhập mật khẩu...")
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)

        self.show_pass_cb = QCheckBox("Hiện mật khẩu")
        self.show_pass_cb.setStyleSheet("color: #94A3B8; font-size: 12px;")

        form.addWidget(lbl_user)
        form.addWidget(self.username_input)
        form.addWidget(lbl_pass)
        form.addWidget(self.password_input)
        form.addWidget(self.show_pass_cb)

        root.addWidget(card)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #F87171; font-weight: 600; font-size: 12px;")
        self.error_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.error_label.setVisible(False)
        root.addWidget(self.error_label)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.cancel_btn = QPushButton("Thoát")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.login_btn = QPushButton("Đăng nhập")
        self.login_btn.setObjectName("primaryButton")
        self.login_btn.setDefault(True)
        self.login_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        btn_row.addWidget(self.cancel_btn, stretch=1)
        btn_row.addWidget(self.login_btn, stretch=2)
        root.addLayout(btn_row)

        self.username_input.setFocus()

    def _connect_signals(self) -> None:
        self.show_pass_cb.toggled.connect(self._on_toggle_password)
        self.login_btn.clicked.connect(self._attempt_login)
        self.cancel_btn.clicked.connect(self.reject)
        self.username_input.returnPressed.connect(self.password_input.setFocus)
        self.password_input.returnPressed.connect(self._attempt_login)

    def _on_toggle_password(self, checked: bool) -> None:
        mode = QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        self.password_input.setEchoMode(mode)

    def _attempt_login(self) -> None:
        username = self.username_input.text().strip()
        password = self.password_input.text()

        if not username or not password:
            self._show_error("Vui lòng nhập đầy đủ tài khoản và mật khẩu.")
            return

        if self._auth_manager.authenticate(username, password):
            self._authenticated_user = username
            self.accept()
        else:
            self._show_error("Sai tài khoản hoặc mật khẩu.")
            self.password_input.clear()
            self.password_input.setFocus()

    def _show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.setVisible(True)
