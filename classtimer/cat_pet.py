from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import QSizePolicy, QWidget

from .config import resource_path


class CatPetWidget(QWidget):
    """Front-facing desktop pet with alternating yawn and stretch animations."""

    FRAME_NAMES = (
        "idle",
        "yawn",
        "stretch",
    )

    def __init__(self, parent: QWidget | None = None, compact: bool = False) -> None:
        super().__init__(parent)
        self._compact = compact
        self._frames = {
            name: QPixmap(resource_path(f"assets/pet_anim/{name}.png"))
            for name in self.FRAME_NAMES
        }

        self._phase = 0.0
        self._behavior_index = 0
        self._behavior = "yawn"
        self._behavior_elapsed = 0.0
        self._behavior_sequence = (
            ("yawn", 3.0),
            ("stretch", 3.0),
            ("idle", 120.0),
        )

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)

        self._motion_timer = QTimer(self)
        self._motion_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._motion_timer.setInterval(50)
        self._motion_timer.timeout.connect(self._advance_motion)
        self._motion_timer.start()

    def showEvent(self, event) -> None:
        self._motion_timer.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:
        self._motion_timer.stop()
        super().hideEvent(event)

    def _advance_motion(self) -> None:
        self._phase = (self._phase + 0.052) % math.tau
        self._behavior_elapsed += self._motion_timer.interval() / 1000.0
        duration = self._behavior_sequence[self._behavior_index][1]
        if self._behavior_elapsed >= duration:
            self._behavior_elapsed = 0.0
            self._behavior_index = (self._behavior_index + 1) % len(self._behavior_sequence)
            self._behavior = self._behavior_sequence[self._behavior_index][0]
        self.update()

    def _destination(self) -> QRectF:
        area = self.rect().adjusted(1, 1, -1, -1)
        side = min(area.height() * 1.075, area.width() / 0.76)
        x = area.center().x() - side / 2
        y = area.bottom() - side + side * 0.015
        return QRectF(x, y, side, side)

    def _draw_frame(
        self,
        painter: QPainter,
        frame_name: str,
        destination: QRectF,
        opacity: float = 1.0,
    ) -> None:
        pixmap = self._frames.get(frame_name, QPixmap())
        if pixmap.isNull() or opacity <= 0.001:
            return
        painter.save()
        painter.setOpacity(max(0.0, min(1.0, opacity)))
        painter.drawPixmap(destination, pixmap, QRectF(pixmap.rect()))
        painter.restore()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        destination = self._destination()

        shadow_center = QPointF(destination.center().x(), destination.bottom() - destination.height() * 0.055)
        shadow = QRadialGradient(shadow_center, destination.width() * 0.27)
        shadow.setColorAt(0.0, QColor(13, 20, 30, 70))
        shadow.setColorAt(1.0, QColor(13, 20, 30, 0))
        painter.save()
        painter.translate(0, shadow_center.y() * 0.78)
        painter.scale(1.0, 0.22)
        painter.translate(0, -shadow_center.y() * 0.78)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(shadow)
        painter.drawEllipse(QRectF(
            destination.left() + destination.width() * 0.27,
            destination.bottom() - destination.height() * 0.09,
            destination.width() * 0.46,
            destination.height() * 0.12,
        ))
        painter.restore()

        if self._behavior in {"stretch", "yawn"}:
            self._draw_frame(painter, self._behavior, destination)
        else:
            breathing = math.sin(self._phase * 0.72) * destination.height() * 0.0025
            self._draw_frame(painter, "idle", destination.translated(0, breathing))
