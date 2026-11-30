"""Aperçu transparent, redimensionnable, zoomable et déplaçable."""
from __future__ import annotations

import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QBrush, QImage, QPainter, QPixmap
from PyQt6.QtWidgets import QWidget

from .. import strings_fr as text


class ImageView(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.image = QImage()
        self.setMinimumSize(220,190)
        self.setToolTip(text.VIEW_TIP)
        self.fill_view = True
        self.zoom = 1.
        self.pan = QPointF()
        self.drag = None
        self.checker = True
        tile = QPixmap(24,24)
        tile.fill(QColor("#232326"))
        with QPainter(tile) as painter:
            painter.fillRect(0,0,12,12,QColor("#2e2e32"))
            painter.fillRect(12,12,12,12,QColor("#2e2e32"))
        self.pattern = QBrush(tile)

    def set_image(self, pixels: np.ndarray) -> None:
        pixels = np.ascontiguousarray(pixels)
        height, width = pixels.shape[:2]
        # Le tampon reste vivant aussi longtemps que le QImage le référence.
        self.pixels = pixels
        self.image = QImage(
            pixels.data, width, height, pixels.strides[0], QImage.Format.Format_ARGB32
        )
        self.update()

    def fit(self, *, fill: bool = False) -> None:
        self.fill_view = fill
        self.zoom = 1.
        self.pan = QPointF()
        self.update()

    def set_background(self, index: int) -> None:
        self.checker = index == 0
        self.update()

    def paintEvent(self, event) -> None:
        with QPainter(self) as painter:
            painter.fillRect(self.rect(),QColor("#101012"))
            if self.image.isNull():
                painter.setPen(QColor("#a5a4ae"))
                painter.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,text.EMPTY)
                return
            image_width, image_height = self.image.width(), self.image.height()
            width_ratio = self.width() / image_width
            height_ratio = self.height() / image_height
            base_scale = max(width_ratio, height_ratio) if self.fill_view else min(width_ratio, height_ratio)
            scale = base_scale * self.zoom
            width, height = image_width * scale, image_height * scale
            rect = QRectF(
                (self.width() - width) / 2 + self.pan.x(),
                (self.height() - height) / 2 + self.pan.y(),
                width,
                height,
            )
            painter.fillRect(rect,self.pattern if self.checker else QBrush(QColor("#19191b")))
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(rect,self.image)

    def wheelEvent(self, event) -> None:
        if self.image.isNull():
            return
        new = min(24.,max(.12,self.zoom*1.18**(event.angleDelta().y()/120)))
        relative = event.position()-QPointF(self.width()/2,self.height()/2)
        self.pan = relative+(self.pan-relative)*(new/self.zoom)
        self.zoom = new
        self.update()
        event.accept()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and not self.image.isNull():
            self.drag = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event) -> None:
        if self.drag is not None:
            self.pan += event.position()-self.drag
            self.drag = event.position()
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        self.drag = None
        self.unsetCursor()

    def mouseDoubleClickEvent(self, event) -> None:
        self.fit()
