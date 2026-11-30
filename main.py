"""Point d’entrée de Photo Decay."""
import sys

from PyQt6.QtCore import QLibraryInfo, QLocale, QTranslator
from PyQt6.QtGui import QColor, QPalette

from photo_decay import strings_fr as text
from photo_decay import __version__
from photo_decay.ui.main_window import MainWindow
from photo_decay.ui.theme import STYLE
from photo_decay.ui.application import DecayApplication


def main() -> int:
    app = DecayApplication(sys.argv)
    app.setApplicationName(text.TITLE)
    app.setApplicationVersion(__version__)
    QLocale.setDefault(QLocale(QLocale.Language.French,QLocale.Country.France))
    translator = QTranslator(app)
    if translator.load("qtbase_fr",QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(translator)
    app.setStyle("Fusion")
    palette = app.palette()
    for role, color in {QPalette.ColorRole.Window:"#121212", QPalette.ColorRole.Base:"#202024",
                        QPalette.ColorRole.AlternateBase:"#26262a", QPalette.ColorRole.Text:"#ededf0",
                        QPalette.ColorRole.WindowText:"#ededf0", QPalette.ColorRole.ButtonText:"#ededf0",
                        QPalette.ColorRole.Highlight:"#7765c9", QPalette.ColorRole.HighlightedText:"#ffffff"}.items():
        palette.setColor(role,QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
    window = MainWindow()
    app.main_window = window
    window.show()
    verification = None
    if "--verification-demarrage" in sys.argv:
        from photo_decay.startup_check import StartupCheck
        verification = StartupCheck(window)
    result = app.exec()
    if verification is not None:
        verification.close()
        return 0 if verification.ok and not verification.errors else 1
    return result


if __name__ == "__main__":
    sys.exit(main())
