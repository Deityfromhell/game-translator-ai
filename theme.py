"""Dark, modern theme for the control panel."""

ACCENT = "#7C5CFF"

DARK_THEME = f"""
QWidget {{
    background-color: #12131A;
    color: #E6E7EE;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}}
QGroupBox QLabel, QGroupBox QCheckBox {{ background: transparent; }}
QLabel#title {{ font-size: 22px; font-weight: 700; color: #FFFFFF; }}
QLabel#subtitle {{ color: #8A8FA3; font-size: 12px; }}
QLabel#status {{
    background-color: #1B1D27; border: 1px solid #2A2D3A; border-radius: 8px;
    padding: 8px 10px; color: #B9BCCB;
}}
QLabel#source {{ color: #8A8FA3; font-size: 12px; }}
QGroupBox {{
    background-color: #181A23; border: 1px solid #262936; border-radius: 12px;
    margin-top: 14px; padding: 14px 12px 10px 12px; font-weight: 600;
}}
QGroupBox::title {{
    subcontrol-origin: margin; left: 14px; padding: 0 6px; color: {ACCENT};
}}
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox, QTextEdit {{
    background-color: #222533; border: 1px solid #2F3344; border-radius: 8px;
    padding: 6px 8px; selection-background-color: {ACCENT};
}}
QComboBox:hover, QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover {{ border-color: #4A4F66; }}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background-color: #222533; border: 1px solid #2F3344; selection-background-color: {ACCENT};
    outline: none;
}}
QPushButton {{
    background-color: #262A3A; border: 1px solid #333850; border-radius: 9px;
    padding: 9px 14px; font-weight: 600;
}}
QPushButton:hover {{ background-color: #30354A; }}
QPushButton:pressed {{ background-color: #1F2230; }}
QPushButton#primary {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7C5CFF, stop:1 #4FA3FF);
    border: none; color: white;
}}
QPushButton#primary:hover {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #8D71FF, stop:1 #66B1FF);
}}
QPushButton#danger {{ color: #FF7A8A; }}
QToolTip {{ background-color: #222533; color: #E6E7EE; border: 1px solid {ACCENT}; padding: 6px; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: #333850; border-radius: 4px; }}
"""
