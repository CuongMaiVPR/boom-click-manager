"""Modern minimalist dark theme stylesheet for Boom Online Background Click Manager."""

DARK_THEME_QSS = """
QMainWindow, QWidget {
    background-color: #0F172A;
    color: #E2E8F0;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

QMenuBar {
    background-color: #0B1120;
    color: #CBD5E1;
    border-bottom: 1px solid #1E293B;
    padding: 4px 8px;
}

QMenuBar::item {
    padding: 4px 10px;
    border-radius: 4px;
}

QMenuBar::item:selected {
    background-color: #1E293B;
    color: #F8FAFC;
}

QMenu {
    background-color: #1E293B;
    color: #E2E8F0;
    border: 1px solid #334155;
    padding: 4px;
}

QMenu::item {
    padding: 6px 20px;
    border-radius: 4px;
}

QMenu::item:selected {
    background-color: #2563EB;
    color: #FFFFFF;
}

QGroupBox {
    background-color: #111C33;
    border: 1px solid #1E293B;
    border-radius: 8px;
    margin-top: 14px;
    padding: 12px 10px 10px 10px;
    font-weight: 600;
    color: #94A3B8;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 6px;
    color: #38BDF8;
    font-size: 12px;
    letter-spacing: 0.4px;
}

QLabel#sectionHint {
    color: #64748B;
    font-size: 12px;
}

QLabel#detailKey {
    color: #94A3B8;
    font-weight: 600;
}

QLabel#detailValue {
    color: #F1F5F9;
    font-family: "Consolas", "Cascadia Code", monospace;
}

QLabel#badgePhase {
    background-color: #1E293B;
    color: #38BDF8;
    border: 1px solid #334155;
    border-radius: 10px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 600;
}

QLineEdit {
    background-color: #0B1120;
    color: #F8FAFC;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 6px 10px;
    selection-background-color: #2563EB;
}

QLineEdit:focus {
    border: 1px solid #38BDF8;
}

QComboBox {
    background-color: #0B1120;
    color: #F8FAFC;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 5px 10px;
    min-width: 110px;
}

QComboBox:hover {
    border-color: #475569;
}

QComboBox::drop-down {
    border: none;
    width: 20px;
}

QComboBox QAbstractItemView {
    background-color: #1E293B;
    color: #E2E8F0;
    border: 1px solid #334155;
    selection-background-color: #2563EB;
}

QSpinBox {
    background-color: #0B1120;
    color: #F8FAFC;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 4px 6px;
}

QSpinBox:focus {
    border: 1px solid #38BDF8;
}

QPushButton:checked {
    background-color: #0284C7;
    color: #FFFFFF;
    border: 1px solid #38BDF8;
}

QProgressBar {
    background-color: #0B1120;
    color: #E2E8F0;
    border: 1px solid #1E293B;
    border-radius: 6px;
    text-align: center;
    height: 20px;
}

QProgressBar::chunk {
    background-color: #2563EB;
    border-radius: 5px;
}

QPlainTextEdit {
    background-color: #0B1120;
    color: #CBD5E1;
    border: 1px solid #1E293B;
    border-radius: 6px;
    padding: 6px;
    font-family: "Consolas", "Cascadia Code", monospace;
    font-size: 12px;
}

QPushButton {
    background-color: #1E293B;
    color: #E2E8F0;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #273549;
    border-color: #475569;
}

QPushButton:pressed {
    background-color: #0F172A;
}

QPushButton:disabled {
    background-color: #131C2E;
    color: #475569;
    border-color: #1E293B;
}

QPushButton#primaryButton {
    background-color: #2563EB;
    color: #FFFFFF;
    border: 1px solid #3B82F6;
}

QPushButton#primaryButton:hover {
    background-color: #1D4ED8;
}

QPushButton#primaryButton:disabled {
    background-color: #1E3A5F;
    color: #64748B;
    border-color: #1E3A5F;
}

QPushButton#accentButton {
    background-color: #0284C7;
    color: #FFFFFF;
    border: 1px solid #0EA5E9;
}

QPushButton#accentButton:hover {
    background-color: #0369A1;
}

QPushButton#accentButton:disabled {
    background-color: #16324A;
    color: #64748B;
    border-color: #16324A;
}

QTableWidget {
    background-color: #0B1120;
    alternate-background-color: #0F172A;
    color: #E2E8F0;
    border: 1px solid #1E293B;
    border-radius: 6px;
    gridline-color: #1E293B;
    selection-background-color: #1D4ED8;
    selection-color: #FFFFFF;
}

QTableWidget::item {
    padding: 6px 8px;
}

QHeaderView::section {
    background-color: #1E293B;
    color: #94A3B8;
    border: none;
    border-bottom: 1px solid #334155;
    padding: 6px 8px;
    font-weight: 600;
    font-size: 12px;
}

QFrame#infoCard {
    background-color: #0B1120;
    border: 1px solid #1E293B;
    border-radius: 6px;
    padding: 8px;
}

QFrame#placeholderPanel {
    background-color: #0B1120;
    border: 1px dashed #334155;
    border-radius: 8px;
}

QSplitter::handle {
    background-color: #1E293B;
    width: 2px;
    height: 2px;
}

QStatusBar {
    background-color: #0B1120;
    color: #94A3B8;
    border-top: 1px solid #1E293B;
    padding: 2px 8px;
}

QScrollBar:vertical {
    background: #0B1120;
    width: 10px;
    margin: 0;
}

QScrollBar::handle:vertical {
    background: #334155;
    border-radius: 5px;
    min-height: 24px;
}

QScrollBar::handle:vertical:hover {
    background: #475569;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}

QScrollBar:horizontal {
    background: #0B1120;
    height: 10px;
    margin: 0;
}

QScrollBar::handle:horizontal {
    background: #334155;
    border-radius: 5px;
    min-width: 24px;
}

QScrollBar::handle:horizontal:hover {
    background: #475569;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}
"""
