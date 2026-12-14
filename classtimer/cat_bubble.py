"""Remaining-time bubble shown above the cat while the timer runs in 小猫 form."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .timer_widget import draw_fixed_text, fixed_text_width, heartbeat

BASE_PIXEL_SIZE = 17  # 100 %; the default scale is 300 %
LEVEL_COLORS = {
    "normal": QColor(21, 32, 52, 232),
    "warn": QColor(214, 120, 0, 240),
    "urgent": QColor(217, 45, 32, 245),
}
PAUSED_COLOR = QColor(100, 116, 139, 235)


class CatBubble(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = "00:00"
        self._level = "normal"
        self._paused = False
        self._scale = 300
        self._beat = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._apply_size()

    def text(self) -> str:
        return self._text

    def level(self) -> str:
        return self._level

    def is_paused(self) -> bool:
        return self._paused

    def scale(self) -> int:
        return self._scale

    def _font(self) -> QFont:
        font = QFont("Segoe UI")
        font.setWeight(QFont.Weight.Bold)
        font.setPixelSize(max(10, round(BASE_PIXEL_SIZE * self._scale / 100)))
        return font

    def _metrics(self) -> tuple[float, float, float]:
        """(pixel size, horizontal padding, pause-icon room)."""
        pixel = float(self._font().pixelSize())
        return pixel, pixel * 0.55, pixel * 0.75 if self._paused else 0.0

    def sizeHint(self) -> QSize:  # noqa: N802
        pixel, padding, icon = self._metrics()
        width = fixed_text_width(self._font(), self._text) + padding * 2 + icon
        return QSize(int(width) + 2, int(pixel * 1.5) + 2)

    def _apply_size(self) -> bool:
        size = self.sizeHint()
        if size == self.size():
            return False
        self.setFixedSize(size)
        return True

    def set_scale(self, percent: int) -> bool:
        self._scale = max(100, min(500, int(percent)))
        changed = self._apply_size()
        self.update()
        return changed

    def set_state(self, text: str, level: str, paused: bool, remaining: float | None = None) -> bool:
        """Update the bubble; returns True when its size changed (window must refit).

        Passing the live remaining seconds enables the final-ten-seconds heartbeat.
        """
        self._beat = heartbeat(remaining) if remaining is not None and level == "urgent" and not paused else 0.0
        self._text = text
        self._level = level if level in LEVEL_COLORS else "normal"
        self._paused = bool(paused)
        changed = self._apply_size()
        self.update()
        return changed

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        painter.setPen(QPen(QColor(255, 255, 255, 120), 1))
        painter.setBrush(PAUSED_COLOR if self._paused else LEVEL_COLORS[self._level])
        painter.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)

        pixel, padding, icon = self._metrics()
        text_rect = QRectF(rect)
        if self._paused:
            # Two bars: the universal pause mark, left of the digits.
            bar_height = pixel * 0.62
            bar_width = pixel * 0.16
            x = rect.left() + padding
            y = rect.center().y() - bar_height / 2
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255))
            for offset in (0.0, bar_width * 1.9):
                painter.drawRoundedRect(QRectF(x + offset, y, bar_width, bar_height), bar_width / 3, bar_width / 3)
            text_rect.setLeft(rect.left() + icon)
        font = self._font()
        painter.setFont(font)
        painter.setPen(QColor(255, 255, 255))
        # Digits sit in fixed cells so the bubble never jitters as time passes.
        if self._beat > 0.01:
            factor = 1.0 + 0.06 * self._beat
            painter.translate(text_rect.center())
            painter.scale(factor, factor)
            painter.translate(-text_rect.center())
        draw_fixed_text(painter, text_rect, self._text)
