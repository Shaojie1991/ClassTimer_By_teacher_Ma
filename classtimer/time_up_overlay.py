"""Full-screen "时间到" flash shown briefly before the window turns back into the cat."""
from __future__ import annotations

import math
import random
import time

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QWidget

FLASH_MS = 2600
CONFETTI_COLORS = ("#FFD60A", "#FF9F0A", "#64D2FF", "#30D158", "#BF5AF2", "#FFFFFF", "#FF6B81")


class TimeUpOverlay(QWidget):
    done = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        # A child widget with Tool flags is still its own top-level window, but
        # it is owned (and deleted) by the main window.
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("点击任意处关闭")
        self._started = 0.0
        self._duration = FLASH_MS / 1000
        self._motion = True
        self._confetti: list[tuple] = []
        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(16)
        self._pulse_timer.timeout.connect(self._advance)

    def is_flashing(self) -> bool:
        return self.isVisible()

    def flash(self, screen, motion: bool = True, duration_ms: int = FLASH_MS) -> None:
        self._motion = motion
        self._duration = duration_ms / 1000
        self._started = time.monotonic()
        if screen is not None:
            self.setGeometry(screen.geometry())
        self._confetti = self._make_confetti() if motion else []
        self.show()
        self.raise_()
        self._pulse_timer.start()
        self.update()

    @staticmethod
    def _make_confetti() -> list[tuple]:
        """(angle, speed, colour, size, spin, wobble) — units relative to the screen."""
        pieces = []
        for _ in range(110):
            pieces.append((
                random.uniform(0, math.tau),
                random.uniform(0.25, 1.05),
                QColor(random.choice(CONFETTI_COLORS)),
                random.uniform(0.014, 0.032),
                random.uniform(-9.0, 9.0),
                random.uniform(0, math.tau),
            ))
        return pieces

    def stop(self, emit: bool = False) -> None:
        if not self.isVisible():
            return
        self._pulse_timer.stop()
        self.hide()
        if emit:
            self.done.emit()

    def _advance(self) -> None:
        if time.monotonic() - self._started >= self._duration:
            self.stop(emit=True)
            return
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self.stop(emit=True)
        event.accept()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        self.stop(emit=True)
        event.accept()

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        elapsed = time.monotonic() - self._started
        motion = self._motion
        # Three gentle flashes of the backdrop over the display time.
        pulse = 0.5 + 0.5 * math.cos(elapsed / self._duration * 3 * math.tau) if motion else 1.0
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(150, 18, 24, int(150 + 70 * pulse)))

        rect = QRectF(self.rect())
        center = rect.center()
        unit = min(rect.width(), rect.height())

        if motion:
            # Shock waves racing outwards from the words.
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for index in range(3):
                age = (elapsed - index * 0.22) / 1.1
                if 0.0 < age < 1.0:
                    radius = unit * (0.12 + 0.75 * (1.0 - (1.0 - age) ** 2))
                    painter.setPen(QPen(QColor(255, 255, 255, int(170 * (1.0 - age))),
                                        max(2.0, unit * 0.012 * (1.0 - age))))
                    painter.drawEllipse(center, radius, radius)

            # Confetti burst that arcs up and falls with gravity.
            painter.setPen(Qt.PenStyle.NoPen)
            fade = max(0.0, min(1.0, (self._duration - elapsed) / 0.5))
            for angle, speed, color, size, spin, wobble in self._confetti:
                x = center.x() + math.cos(angle) * speed * unit * 0.75 * elapsed
                y = (center.y() + math.sin(angle) * speed * unit * 0.6 * elapsed
                     - unit * 0.28 * elapsed + unit * 0.42 * elapsed * elapsed)
                piece = QColor(color)
                piece.setAlpha(int(235 * fade))
                painter.save()
                painter.translate(x, y)
                painter.rotate(math.degrees(wobble + spin * elapsed))
                side = size * unit
                # Squash one axis over time so the pieces look like they tumble.
                painter.scale(1.0, 0.35 + 0.65 * abs(math.cos(wobble + spin * elapsed * 0.7)))
                painter.setBrush(piece)
                painter.drawRoundedRect(QRectF(-side / 2, -side / 2, side, side * 0.62), side * 0.12, side * 0.12)
                painter.restore()

        font = QFont("Microsoft YaHei UI")
        font.setWeight(QFont.Weight.Black)
        font.setPixelSize(max(48, int(min(rect.height() * 0.3, rect.width() * 0.2))))
        painter.setFont(font)
        metrics = QFontMetricsF(font)
        text_rect = QRectF(rect.left(), center.y() - metrics.height() * 0.62, rect.width(), metrics.height())
        painter.save()
        if motion:
            # The words pop in with a little overshoot.
            t = min(1.0, elapsed / 0.42)
            overshoot = 1.70158
            pop = 1.0 + (overshoot + 1.0) * (t - 1.0) ** 3 + overshoot * (t - 1.0) ** 2
            painter.translate(text_rect.center())
            painter.scale(0.35 + 0.65 * pop, 0.35 + 0.65 * pop)
            painter.translate(-text_rect.center())
            painter.setOpacity(min(1.0, elapsed / 0.18))
        painter.setPen(QColor(60, 0, 0, 120))
        painter.drawText(text_rect.translated(0, max(4, font.pixelSize() * 0.03)),
                         Qt.AlignmentFlag.AlignCenter, "时间到")
        painter.setPen(QColor(255, 255, 255, int(215 + 40 * pulse)))
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, "时间到")
        painter.restore()

        hint_font = QFont("Microsoft YaHei UI")
        hint_font.setPixelSize(max(14, int(rect.height() * 0.025)))
        painter.setFont(hint_font)
        painter.setPen(QColor(255, 255, 255, 170))
        painter.drawText(QRectF(rect.left(), text_rect.bottom() + rect.height() * 0.03, rect.width(),
                                rect.height() * 0.06), Qt.AlignmentFlag.AlignCenter, "点击任意处关闭")
