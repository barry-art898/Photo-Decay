"""Fermeture sûre depuis le menu de l’application, notamment sous macOS."""
from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QEvent
from PyQt6.QtWidgets import QApplication

if TYPE_CHECKING:
    from .main_window import MainWindow


class DecayApplication(QApplication):
    main_window: MainWindow | None = None

    def event(self, event: QEvent) -> bool:
        window = self.main_window
        if event.type() == QEvent.Type.Quit and window is not None and not window.closing:
            event.ignore()
            window.close()
            return True
        return super().event(event)
