from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QWidget

from .theme import LIGHT_THEME, Theme


def _blend(a: QColor, b: QColor, t: float) -> QColor:
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
    )


class ToggleSwitch(QCheckBox):
    """iOS-style switch: still a QCheckBox, so toggled/setChecked work as before."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._theme: Theme = LIGHT_THEME
        self._position = 0.0
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(52, 30)
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(140)
        self._animation.valueChanged.connect(self._set_position)
        self.toggled.connect(self._animate)

    def sizeHint(self) -> QSize:
        return QSize(52, 30)

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def setChecked(self, checked: bool) -> None:  # noqa: N802
        super().setChecked(checked)
        self._animation.stop()
        self._position = 1.0 if checked else 0.0
        self.update()

    def _animate(self, checked: bool) -> None:
        self._animation.stop()
        self._animation.setStartValue(self._position)
        self._animation.setEndValue(1.0 if checked else 0.0)
        self._animation.start()

    def _set_position(self, value) -> None:
        self._position = float(value)
        self.update()

    def hitButton(self, pos) -> bool:  # noqa: N802
        return self.rect().contains(pos)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        track = QRectF(1, 2, self.width() - 2, self.height() - 4)
        off = QColor("#C9D3E2") if self._theme.name == "light" else QColor("#46556E")
        color = _blend(off, QColor(self._theme.accent), self._position)
        if not self.isEnabled():
            color.setAlpha(120)
        painter.setPen(QPen(QColor(self._theme.accent), 1.2) if self.hasFocus() else Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(track, track.height() / 2, track.height() / 2)
        radius = track.height() / 2 - 3
        x = track.left() + 3 + radius + (track.width() - 6 - radius * 2) * self._position
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 40))
        painter.drawEllipse(QPointF(x, track.center().y() + 1), radius, radius)
        painter.setBrush(QColor("white"))
        painter.drawEllipse(QPointF(x, track.center().y()), radius, radius)
