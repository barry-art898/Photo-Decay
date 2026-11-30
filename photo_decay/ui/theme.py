"""Feuille de style de l’atelier."""
STYLE = """
QWidget { color: #e9e8ed; font-size: 12px; }
QMainWindow, QDialog, QMessageBox, QFileDialog { background: #121212; }
QWidget#panel, QScrollArea { background: #1c1c1e; }
QLabel#title { font-size: 25px; font-weight: 700; }
QLabel#subtitle, QLabel#step, QStatusBar { color: #aaa9b3; }
QGroupBox { border: 1px solid #353439; border-radius: 6px; margin-top: 10px;
            padding: 8px 5px 5px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 9px; padding: 0 4px; }
QPushButton, QLineEdit, QSpinBox, QComboBox { background: #27272b; border: 1px solid #39383e;
        border-radius: 5px; padding: 4px 7px; min-height: 19px; }
QPushButton:hover { background: #333238; }
QPushButton:focus, QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border-color: #9b8df3; }
QPushButton:disabled { color: #777580; background: #222225; }
QPushButton#start { font-weight: 700; font-size: 13px; min-height: 29px;
                   background: #ac9df6; color: #171420; border: 1px solid #ac9df6; }
QPushButton#start:hover { background: #baafff; }
QPushButton#start[running="true"] { background: #403654; color: #f0eafa; border: 1px solid #a894ed; }
QPushButton#start:disabled { background: #29262f; color: #817a8d; border-color: #393640; }
QCheckBox { spacing: 6px; min-height: 18px; }
QCheckBox::indicator { width: 12px; height: 12px; border: 1px solid #66636d;
                       border-radius: 3px; background: #222226; }
QCheckBox::indicator:checked { background: #a798f0; border: 1px solid #c1b5f9; }
QSlider::groove:horizontal { height: 4px; background: #3e3c46; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #a798f0; border-radius: 2px; }
QSlider::handle:horizontal { width: 12px; background: #bbadff; margin: -4px 0; border-radius: 6px; }
QScrollArea { border: 0; }
QStatusBar { background: #171719; }
"""
