"""Diagnostic autonome du chargement, du thread et de l’export pour les builds."""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

import numpy as np
from PyQt6.QtCore import QTimer

from .io_utils import load_image, write_image

if TYPE_CHECKING:
    from .ui.main_window import MainWindow


class StartupCheck:
    """Exécute un parcours court sur une image générée dans un dossier temporaire."""

    def __init__(self, window: MainWindow) -> None:
        self.window = window
        self.ok = False
        self.errors: list[str] = []
        self.temporary = TemporaryDirectory(prefix="photo-decay-verification-")
        folder = Path(self.temporary.name)
        self.source = folder / "épreuve.png"
        self.output = folder / "résultat.png"
        image = np.random.default_rng(72).integers(25, 230, (64, 96, 4), np.uint8)
        image[:, :, 3] = 255
        write_image(self.source, image)
        window.worker.error.disconnect(window.alert)
        window.worker.error.connect(self.errors.append)
        window.worker.finished.connect(self.advance)
        QTimer.singleShot(0, lambda: window.submit("load", (self.source, 72)))

    def advance(self, action: str, ok: bool) -> None:
        if action == "shutdown":
            return
        try:
            if not ok or self.errors:
                self.window.submit("shutdown")
            elif action == "load":
                self.window.power.setValue(85)
                self.window.submit("start")
            elif action == "start":
                QTimer.singleShot(450, lambda: self.window.submit("stop"))
            elif action == "stop":
                self.window.submit("save", (self.output, False))
            elif action == "save":
                result = load_image(self.output)
                self.ok = result.shape == (64, 96, 4) and self.window.data["elapsed"] > 0
                self.window.submit("shutdown")
        except Exception:
            self.ok = False
            self.window.submit("shutdown")

    def close(self) -> None:
        self.temporary.cleanup()
