"""Dark navy, blue, and cyan Qt stylesheet (QSS) and color tokens for AulaSense AI."""

PALETTE = {
    "bg_root": "#040B1A",
    "bg_sidebar": "#061126",
    "bg_topbar": "#07132A",
    "bg_card": "#0B1933",
    "bg_elevated": "#112447",
    "border": "#1B335C",
    "border_bright": "#0EA5E9",
    "text_primary": "#F1F5F9",
    "text_secondary": "#94A3B8",
    "accent": "#22D3EE",
    "accent_blue": "#0EA5E9",
    "accent_hover": "#38BDF8",
    "success": "#22C55E",
    "warning": "#F59E0B",
    "danger": "#EF4444",
}

DARK_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #040B1A;
    color: #F1F5F9;
}

QWidget {
    color: #F1F5F9;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 13px;
}

QFrame#SidebarFrame {
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #07142C,
        stop: 1 #040C1D
    );
    border-right: 1px solid #162D54;
}

QFrame#TopBarFrame {
    background-color: #07132A;
    border-bottom: 1px solid #162D54;
}

QFrame#CardFrame {
    background-color: #0B1933;
    border: 1px solid #1A325C;
    border-radius: 12px;
}

QFrame#CardFrame:hover {
    border: 1px solid #24457D;
}

QFrame#AccentCardFrame {
    background-color: #0B1933;
    border: 1px solid #0EA5E9;
    border-radius: 12px;
}

QFrame#AlertBanner {
    background-color: #3F0D12;
    border: 1px solid #EF4444;
    border-radius: 8px;
}

QFrame#SuccessBanner {
    background-color: #072C24;
    border: 1px solid #10B981;
    border-radius: 10px;
}

QPushButton#NavButton {
    background-color: transparent;
    color: #94A3B8;
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 9px 13px;
    text-align: left;
    font-size: 13px;
    font-weight: 500;
}

QPushButton#NavButton:hover {
    background-color: #0E2040;
    color: #E2E8F0;
    border: 1px solid #1C3866;
}

QPushButton#NavButton:checked {
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #0E2A4F,
        stop: 1 #0B203E
    );
    color: #22D3EE;
    border: 1px solid #184E77;
    border-left: 3px solid #22D3EE;
    font-weight: 600;
}

QPushButton {
    background-color: #102344;
    color: #E2E8F0;
    border: 1px solid #234070;
    border-radius: 8px;
    padding: 8px 15px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #16305C;
    border-color: #38BDF8;
    color: #FFFFFF;
}

QPushButton:pressed {
    background-color: #0D1E3A;
}

QPushButton:disabled {
    background-color: #081225;
    color: #475569;
    border-color: #152645;
}

QPushButton#PrimaryButton {
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #0284C7,
        stop: 1 #0EA5E9
    );
    border: 1px solid #38BDF8;
    color: #FFFFFF;
}

QPushButton#PrimaryButton:hover {
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #0EA5E9,
        stop: 1 #22D3EE
    );
    border-color: #67E8F9;
}

QPushButton#SuccessButton {
    background-color: #15803D;
    border: 1px solid #22C55E;
    color: #FFFFFF;
}

QPushButton#SuccessButton:hover {
    background-color: #16A34A;
    border-color: #4ADE80;
}

QPushButton#WarningButton {
    background-color: #B45309;
    border: 1px solid #F59E0B;
    color: #FFFFFF;
}

QPushButton#WarningButton:hover {
    background-color: #D97706;
    border-color: #FBBF24;
}

QPushButton#DangerButton {
    background-color: #991B1B;
    border: 1px solid #EF4444;
    color: #FFFFFF;
}

QPushButton#DangerButton:hover {
    background-color: #DC2626;
    border-color: #F87171;
}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QTextEdit {
    background-color: #061024;
    color: #F1F5F9;
    border: 1px solid #1E3A66;
    border-radius: 7px;
    padding: 7px 10px;
    selection-background-color: #0284C7;
}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus, QTextEdit:focus {
    border: 1px solid #22D3EE;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QComboBox QAbstractItemView {
    background-color: #07132A;
    color: #F1F5F9;
    border: 1px solid #1E3A66;
    selection-background-color: #112C54;
    selection-color: #22D3EE;
}

QTableWidget, QListWidget {
    background-color: #07132A;
    alternate-background-color: #0A1833;
    border: 1px solid #1A325C;
    border-radius: 10px;
    gridline-color: #14284B;
    color: #F1F5F9;
}

QTableWidget::item:selected, QListWidget::item:selected {
    background-color: #13315C;
    color: #67E8F9;
}

QHeaderView::section {
    background-color: #0E2040;
    color: #BAE6FD;
    padding: 8px 10px;
    border: none;
    border-bottom: 1px solid #1E3A66;
    border-right: 1px solid #173056;
    font-weight: 600;
}

QScrollArea {
    border: none;
    background-color: transparent;
}

QScrollBar:vertical {
    background: #050D1E;
    width: 9px;
    margin: 0px;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    background: #1E3A66;
    min-height: 28px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background: #0EA5E9;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QGroupBox {
    background-color: #09162E;
    border: 1px solid #1A325C;
    border-radius: 10px;
    margin-top: 14px;
    padding: 14px 12px 12px 12px;
    font-weight: 600;
    color: #7DD3FC;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 8px;
    background-color: #040B1A;
    border-radius: 4px;
}

QCheckBox {
    spacing: 8px;
    color: #CBD5E1;
}

QProgressBar {
    background-color: #061024;
    border: 1px solid #1E3A66;
    border-radius: 7px;
    text-align: center;
    height: 18px;
    color: #E2E8F0;
    font-weight: 600;
}

QProgressBar::chunk {
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #0284C7,
        stop: 1 #22D3EE
    );
    border-radius: 6px;
}
"""
