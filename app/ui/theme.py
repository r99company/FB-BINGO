from __future__ import annotations

from PySide6.QtWidgets import QApplication


APP_STYLESHEET = """
QMainWindow, QWidget { background: #111522; color: #F5F7FB; }
QFrame#Sidebar { background: #171C2B; border-right: 1px solid #2A3145; }
QFrame#TopBar, QFrame#Panel { background: #1A2030; border: 1px solid #2A3145; border-radius: 14px; }
QLabel#Brand { color: #FFFFFF; font-size: 25px; font-weight: 900; letter-spacing: 1px; }
QLabel#BrandAccent { color: #FF4FA3; font-size: 25px; font-weight: 900; }
QLabel#SectionTitle { color: #8FD9FF; font-size: 12px; font-weight: 800; letter-spacing: 1px; }
QLabel#CurrentBall { color: #FFFFFF; font-size: 72px; font-weight: 900; }
QLabel#CurrentCaption { color: #8D98AD; font-size: 12px; font-weight: 700; }
QLabel#StatValue { color: #FFFFFF; font-size: 22px; font-weight: 800; }
QLabel#Muted { color: #8D98AD; }
QPushButton#Nav { text-align: left; padding: 12px 14px; border: 0; border-radius: 10px; color: #B7C0D2; font-weight: 700; }
QPushButton#Nav:hover { background: #222A3D; color: #FFFFFF; }
QPushButton#Nav[active="true"] { background: #6C4DFF; color: #FFFFFF; }
QPushButton#Primary { background: #FF4FA3; color: #FFFFFF; border: 0; border-radius: 10px; padding: 12px 18px; font-weight: 900; }
QPushButton#Primary:hover { background: #FF68B1; }
QPushButton#Secondary { background: #273149; color: #EAF2FF; border: 1px solid #39445F; border-radius: 10px; padding: 10px 14px; font-weight: 800; }
QPushButton#Secondary:hover { background: #303B56; }
QPushButton#Ball { background: #20273A; color: #DCE4F2; border: 1px solid #323C54; border-radius: 8px; font-size: 15px; font-weight: 800; }
QPushButton#Ball:hover { border: 1px solid #8FD9FF; }
QPushButton#Ball[called="true"] { background: #FF4FA3; color: #FFFFFF; border: 1px solid #FF75BB; }
QPushButton#Ball[current="true"] { background: #6C4DFF; color: #FFFFFF; border: 2px solid #8FD9FF; }
QLineEdit, QSpinBox, QComboBox { background: #111827; color: #F5F7FB; border: 1px solid #34405B; border-radius: 8px; padding: 8px; }
QGroupBox { border: 1px solid #2A3145; border-radius: 12px; margin-top: 12px; padding-top: 12px; font-weight: 800; }
QTabWidget::pane { border: 0; }
QTabBar::tab { background: #171C2B; color: #9DA8BC; padding: 10px 18px; border-radius: 8px; margin: 3px; }
QTabBar::tab:selected { background: #6C4DFF; color: white; }
"""


def apply_theme(app: QApplication) -> None:
    app.setStyleSheet(APP_STYLESHEET)


OPERATOR_STYLESHEET = """
#Root { background: #101725; }
#Root QLabel, #Root QPushButton, #Root QLineEdit, #Root QComboBox {
    color: #f1f5fc; font-family: "Segoe UI"; font-size: 14px;
}
#Root QFrame#Panel, #Root QFrame#TopBar {
    background: #192333; border: 1px solid #303e52; border-radius: 14px;
}
#Root QFrame#HeaderCard { background: #151e2d; border-radius: 8px; }
#Root QLabel#Brand { color: #f1f5fc; font-size: 28px; font-weight: 750; }
#Root QLabel#BrandAccent { color: #a6e6fc; font-size: 28px; font-weight: 750; }
#Root QLabel#SectionTitle { font-size: 20px; font-weight: 700; }
#Root QLabel#HeaderSmall, #Root QLabel#CurrentCaption, #Root QLabel#Muted,
#Root QLabel#ClockLabel { color: #b5c5d9; font-size: 12px; }
#Root QLabel#HeaderValue, #Root QLabel#HeaderValuePink,
#Root QLabel#CallState, #Root QLabel#Called { font-weight: 700; }
#Root QLabel#CallState { color: #a6e6fc; }
#Root QLabel#CurrentBall {
    background: #a6e6fc; color: #142333; border: 4px solid #d9f6ff;
    border-radius: 78px; font-size: 84px; font-weight: 800;
}
#Root QLabel#CurrentBall[empty="true"] {
    background: #202e41; color: #b5c5d9; border-color: #465a73;
}
#Root QLabel#HistoryBall {
    background: #263449; border: 1px solid #43546a; border-radius: 17px;
    font-weight: 700;
}
#Root QPushButton, #Root QComboBox, #Root QLineEdit {
    background: #243246; border: 1px solid #445570; border-radius: 8px;
    padding: 7px 12px; min-height: 20px;
}
#Root QPushButton:hover { background: #334761; border-color: #a6e6fc; }
#Root QPushButton:focus, #Root QLineEdit:focus, #Root QComboBox:focus {
    border: 2px solid #f5b8d3;
}
#Root QPushButton#VerifyNav, #Root QPushButton#RegisterBall {
    background: #a6e6fc; color: #142333; border-color: #a6e6fc; font-weight: 700;
}
#Root QPushButton#VerifyNav:hover, #Root QPushButton#RegisterBall:hover {
    background: #d9f6ff;
}
#Root QPushButton#VerifyNav:focus, #Root QPushButton#RegisterBall:focus {
    border: 2px solid #9e3867;
}
#Root QPushButton#Ball {
    background: #202d40; color: #e8f0fc; border-color: #3b4c64; border-radius: 7px;
    padding: 0; min-width: 32px; min-height: 28px; font-size: 17px; font-weight: 650;
}
#Root QPushButton#Ball:hover { background: #334761; border-color: #a6e6fc; }
#Root QPushButton#Ball[called="true"] { background: #36546b; color: #d9f6ff; }
#Root QPushButton#Ball[current="true"] {
    background: #a6e6fc; color: #142333; border: 2px solid #e3f8ff; font-weight: 800;
}
#Root QLineEdit#BallInput { font-size: 21px; font-weight: 700; padding: 4px 8px; }
#Root QProgressBar {
    background: #101725; border: none; border-radius: 3px; max-height: 6px;
}
#Root QProgressBar::chunk { background: #a6e6fc; border-radius: 3px; }
QMenu { background: #192333; color: #f1f5fc; border: 1px solid #445570; padding: 5px; }
QMenu::item { padding: 7px 14px; }
QMenu::item:selected { background: #36546b; }
"""
