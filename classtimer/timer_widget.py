from __future__ import annotations

import math
import time
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QBrush,
    QConicalGradient,
    QFont,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from .theme import LIGHT_THEME, Theme

# Ring colour stops per alert level: calm blue → amber when time is running low → red.
LEVEL_STOPS = {
    "normal": None,  # uses the theme accent
    "warn": ("#FF9F0A", "#FFC53D", "#FF7A1A"),
    "urgent": ("#FF453A", "#FF7A70", "#E0245E"),
}


def _qcolor(value: str) -> QColor:
    """Parse CSS-style rgba values as well as ordinary QColor strings."""
    normalized = value.strip()
    if normalized.startswith("rgba(") and normalized.endswith(")"):
        try:
            red, green, blue, alpha = (
                int(part.strip()) for part in normalized[5:-1].split(",")
            )
            return QColor(red, green, blue, alpha)
        except (TypeError, ValueError):
            pass
    return QColor(normalized)


def heartbeat(remaining: float) -> float:
    """0..1 pulse that kicks at every whole second and fades within it."""
    if remaining <= 0:
        return 0.0
    since_tick = 1.0 - (remaining % 1.0)
    return math.exp(-since_tick * 5.0)


def format_clock(seconds: float, count_up: bool = False) -> str:
    if count_up:
        value = int(max(0.0, seconds))
    else:
        value = int(math.ceil(seconds)) if seconds > 0 else 0
    minutes, value = divmod(value, 60)
    return f"{minutes:02d}:{value:02d}"


def _cells(font: QFont, text: str) -> tuple[list[tuple[str, float, float]], float]:
    """Lay characters out in fixed cells: every digit gets the widest digit's width.

    The colon therefore stays in exactly the same place while the numbers change.
    """
    metrics = QFontMetricsF(font)
    digit_width = max(metrics.horizontalAdvance(d) for d in "0123456789")
    cells, x = [], 0.0
    for char in text:
        width = digit_width if char.isdigit() else metrics.horizontalAdvance(char)
        cells.append((char, x, width))
        x += width
    return cells, x


def fixed_text_width(font: QFont, text: str) -> float:
    return _cells(font, text)[1]


def fixed_text_path(font: QFont, text: str) -> QPainterPath:
    """Glyph outlines on baseline y=0, starting at x=0, in fixed digit cells."""
    metrics = QFontMetricsF(font)
    path = QPainterPath()
    for char, x, width in _cells(font, text)[0]:
        path.addText(QPointF(x + (width - metrics.horizontalAdvance(char)) / 2, 0), font, char)
    return path


def draw_fixed_text(painter: QPainter, rect: QRectF, text: str) -> None:
    font = painter.font()
    metrics = QFontMetricsF(font)
    cells, total = _cells(font, text)
    left = rect.center().x() - total / 2
    baseline = rect.center().y() + (metrics.ascent() - metrics.descent()) / 2
    for char, x, width in cells:
        painter.drawText(QPointF(left + x + (width - metrics.horizontalAdvance(char)) / 2, baseline), char)


class TimerWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._remaining_seconds = 5 * 60.0
        self._total_seconds = 5 * 60
        self._theme: Theme = LIGHT_THEME
        self._flash_enabled = False
        self._flash_on = False
        self._completion_mode = False
        self._countdown_mode = False
        self._completion_pixmap = QPixmap()
        self._animation_phase = 0.0
        self._motion_enabled = True
        self._paused = False
        self._stopwatch = False
        self._level = "normal"
        self._caption = ""
        self._overtime: float | None = None
        self._stage_count = 0
        self._stage_index = 0
        self._stamp = time.monotonic()
        self._intro_start = 0.0

        self._flash_timer = QTimer(self)
        self._flash_timer.setInterval(180)
        self._flash_timer.timeout.connect(self._toggle_flash)

        self._animation_timer = QTimer(self)
        self._animation_timer.setInterval(33)
        self._animation_timer.timeout.connect(self._advance_animation)

        self.setMinimumSize(180, 180)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def sizeHint(self) -> QSize:
        return QSize(250, 250)

    def play_intro(self) -> None:
        """Sweep the ring from empty to full when a countdown starts."""
        self._intro_start = time.monotonic()

    def _live_remaining(self) -> float:
        # The value arrives 10×/s; extrapolate so 30 fps effects stay smooth.
        if self._paused or self._stopwatch:
            return self._remaining_seconds
        return max(0.0, self._remaining_seconds - (time.monotonic() - self._stamp))

    def _effects_on(self) -> bool:
        return self._motion_enabled and not self._paused and self._countdown_mode

    def _heartbeat(self) -> float:
        if not self._effects_on() or self._level != "urgent" or self._stopwatch:
            return 0.0
        return heartbeat(self._live_remaining())

    def set_time(self, remaining_seconds: float, total_seconds: int) -> None:
        self._stamp = time.monotonic()
        self._total_seconds = max(0, int(total_seconds))
        if self._stopwatch:
            self._remaining_seconds = max(0.0, float(remaining_seconds))
        elif self._total_seconds <= 0:
            self._remaining_seconds = 0.0
        else:
            self._remaining_seconds = max(
                0.0, min(float(remaining_seconds), float(self._total_seconds))
            )
        self.update()

    def set_stopwatch(self, enabled: bool) -> None:
        """In stopwatch mode the value counts up and the ring sweeps once per minute."""
        self._stopwatch = bool(enabled)
        self.update()

    def set_level(self, level: str) -> None:
        level = level if level in LEVEL_STOPS else "normal"
        if level != self._level:
            self._level = level
            self.update()

    def set_caption(self, text: str) -> None:
        if text != self._caption:
            self._caption = text
            self.update()

    def set_stages(self, count: int, index: int) -> None:
        self._stage_count = max(0, int(count))
        self._stage_index = max(0, int(index))
        self.update()

    def set_overtime(self, seconds: float | None) -> None:
        self._overtime = seconds
        self.update()

    def set_countdown_mode(self, enabled: bool) -> None:
        self._countdown_mode = bool(enabled)
        self._sync_animation()
        self.update()

    def set_motion_enabled(self, enabled: bool) -> None:
        self._motion_enabled = enabled
        self._sync_animation()
        self.update()

    def set_paused(self, paused: bool) -> None:
        self._paused = paused
        self._sync_animation()
        self.update()

    def _sync_animation(self) -> None:
        if self.isVisible() and self._countdown_mode and self._motion_enabled and not self._paused:
            self._animation_timer.start()
        else:
            self._animation_timer.stop()

    def showEvent(self, event) -> None:
        self._sync_animation()
        super().showEvent(event)

    def hideEvent(self, event) -> None:
        self._animation_timer.stop()
        super().hideEvent(event)

    def _fit_font(self, font: QFont, width: float, height: float, text: str | None = None) -> QFont:
        metrics = QFontMetricsF(font)
        text = self._formatted_time() if text is None else text
        factor = min(1.0, width / max(1, fixed_text_width(font, text)),
                     height / max(1, metrics.height()))
        font.setPixelSize(max(12, int(font.pixelSize() * factor)))
        return font

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.update()

    def set_completion_image_path(self, image_path: str) -> None:
        if image_path and Path(image_path).exists():
            self._completion_pixmap = QPixmap(image_path)
        else:
            self._completion_pixmap = QPixmap()
        self.update()

    def set_completion_mode(self, enabled: bool) -> None:
        self._completion_mode = enabled
        if not enabled:
            self._overtime = None
        self._sync_animation()
        self.update()

    def set_flash_enabled(self, enabled: bool) -> None:
        self._flash_enabled = enabled
        if enabled:
            self._flash_timer.start()
        else:
            self._flash_timer.stop()
            self._flash_on = False
        self.update()

    def _toggle_flash(self) -> None:
        self._flash_on = not self._flash_on
        self.update()

    def _advance_animation(self) -> None:
        self._animation_phase = (self._animation_phase + 0.0092) % 1.0
        self.update()

    def _formatted_time(self) -> str:
        return format_clock(self._remaining_seconds, self._stopwatch)

    def _progress(self) -> float:
        if self._stopwatch:
            return (self._remaining_seconds % 60.0) / 60.0
        if self._total_seconds <= 0:
            return 0.0
        return max(0.0, min(1.0, self._remaining_seconds / self._total_seconds))

    def _level_stops(self) -> tuple[QColor, QColor, QColor]:
        stops = LEVEL_STOPS.get(self._level)
        if stops is None:
            return QColor(self._theme.accent), QColor("#64D2FF"), QColor("#BF5AF2")
        return tuple(QColor(value) for value in stops)

    def _text_color(self) -> QColor:
        if self._level == "urgent":
            return QColor("#FF453A") if self._theme.name == "dark" else QColor("#D92D20")
        if self._level == "warn":
            return QColor("#FFB340") if self._theme.name == "dark" else QColor("#C56A00")
        return QColor(self._theme.text_primary)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        width = self.width()
        height = self.height()
        side = min(width, height)

        if not self._countdown_mode and not self._completion_mode:
            painter.setPen(QColor(self._theme.text_primary))
            setup_font = QFont("Segoe UI")
            setup_font.setWeight(QFont.Weight.DemiBold)
            setup_font.setPixelSize(max(48, int(height * 0.90)))
            painter.setFont(self._fit_font(setup_font, width - 16, height))
            draw_fixed_text(painter, QRectF(self.rect()), self._formatted_time())
            return

        margin = max(18.0, side * 0.08)
        pen_width = max(10.0, side * 0.035)
        diameter = side - margin * 2
        left = (width - diameter) / 2
        top = (height - diameter) / 2
        base_rect = QRectF(left, top, diameter, diameter)

        breath_wave = math.sin(self._animation_phase * math.tau)
        pulse = (breath_wave + 1.0) * 0.5
        breath_delta = diameter * breath_wave * 0.012
        rect = base_rect.adjusted(-breath_delta, -breath_delta, breath_delta, breath_delta)
        first, second, third = self._level_stops()
        if self._completion_mode:
            first, second, third = (QColor(value) for value in LEVEL_STOPS["urgent"])

        # A faint glass lens and outer aurora establish depth.
        inner_glass = QRadialGradient(rect.center(), rect.width() * 0.52)
        lens_edge = QColor(second)
        lens_edge.setAlpha(22 + int(pulse * 12))
        inner_glass.setColorAt(0.0, QColor(255, 255, 255, 20 + int(pulse * 10)))
        inner_glass.setColorAt(0.68, QColor(second.red(), second.green(), second.blue(), 3))
        inner_glass.setColorAt(1.0, lens_edge)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(inner_glass))
        painter.drawEllipse(rect.adjusted(pen_width * 0.45, pen_width * 0.45, -pen_width * 0.45, -pen_width * 0.45))

        aurora_rect = rect.adjusted(-pen_width * 1.18, -pen_width * 1.18, pen_width * 1.18, pen_width * 1.18)
        aurora = QConicalGradient(aurora_rect.center(), 90 - self._animation_phase * 360)
        aurora.setColorAt(0.00, QColor(second.red(), second.green(), second.blue(), 0))
        aurora.setColorAt(0.18, QColor(second.red(), second.green(), second.blue(), 90 + int(pulse * 45)))
        aurora.setColorAt(0.42, QColor(third.red(), third.green(), third.blue(), 22))
        aurora.setColorAt(0.68, QColor(first.red(), first.green(), first.blue(), 100 + int(pulse * 35)))
        aurora.setColorAt(1.00, QColor(second.red(), second.green(), second.blue(), 0))
        aurora_pen = QPen(QBrush(aurora), max(1.5, pen_width * 0.16))
        aurora_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(aurora_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(aurora_rect, 0, 360 * 16)

        glow_color = QColor(first)
        glow_color.setAlpha(30 + int(pulse * 46))
        glow_pen = QPen(glow_color, pen_width * (1.65 + pulse * 0.42))
        glow_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(glow_pen)
        painter.drawArc(rect, 0, 360 * 16)

        track_pen = QPen(_qcolor(self._theme.ring_track), pen_width)
        track_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(track_pen)
        painter.drawArc(rect, 0, 360 * 16)

        if self._completion_mode:
            self._draw_completion_state(painter, rect, pen_width, first)
            return

        progress = self._progress()
        if self._effects_on() and not self._stopwatch:
            intro = (time.monotonic() - self._intro_start) / 0.75
            if intro < 1.0:
                progress *= 1.0 - (1.0 - max(0.0, intro)) ** 3  # ease-out "charge up"

        beat = self._heartbeat()
        if beat > 0.01:
            # Last 10 seconds: a ripple leaves the ring at every second.
            since_tick = 1.0 - (self._live_remaining() % 1.0)
            grow = rect.width() * 0.07 * since_tick
            ripple_color = QColor(first)
            ripple_color.setAlpha(int(150 * (1.0 - since_tick)))
            painter.setPen(QPen(ripple_color, max(2.0, pen_width * 0.3)))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(rect.adjusted(-pen_width - grow, -pen_width - grow, pen_width + grow, pen_width + grow))

        if progress > 0:
            gradient = QConicalGradient(rect.center(), 90 - self._animation_phase * 120)
            gradient.setColorAt(0.00, first)
            gradient.setColorAt(0.32, second)
            gradient.setColorAt(0.64, third)
            gradient.setColorAt(1.00, first)
            progress_pen = QPen(QBrush(gradient), pen_width)
            progress_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(progress_pen)
            painter.drawArc(rect, 90 * 16, int(-360 * 16 * progress))

            # A cool-white specular stroke makes the ring read as polished glass.
            highlight = QColor(255, 255, 255, 105 + int(pulse * 70))
            highlight_pen = QPen(highlight, max(1.2, pen_width * 0.17))
            highlight_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(highlight_pen)
            painter.drawArc(rect.adjusted(pen_width * 0.08, pen_width * 0.08, -pen_width * 0.08, -pen_width * 0.08), 38 * 16, 82 * 16)

            # The leading edge of the progress arc carries a bright bead, so the
            # remaining time is readable from the back of the classroom.
            angle = math.radians(90 - 360 * progress)
            bead = QPointF(
                rect.center().x() + math.cos(angle) * rect.width() / 2,
                rect.center().y() - math.sin(angle) * rect.height() / 2,
            )
            if self._effects_on():
                # Comet tail: fading light on the track the bead has just left.
                segments = 14
                for index in range(segments):
                    fade = 1.0 - index / segments
                    tail_color = QColor(255, 255, 255, int(120 * fade * fade))
                    tail_pen = QPen(tail_color, pen_width * (0.25 + 0.6 * fade))
                    tail_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                    painter.setPen(tail_pen)
                    start_angle = 90 - 360 * progress - index * 2.2
                    painter.drawArc(rect, int(start_angle * 16), int(-2.2 * 16))
            bead_radius = pen_width * 0.95
            bead_glow = QRadialGradient(bead, bead_radius * 1.9)
            bead_glow.setColorAt(0.0, QColor(255, 255, 255, 255))
            bead_glow.setColorAt(0.36, QColor(255, 255, 255, 235))
            edge = QColor(first)
            edge.setAlpha(0)
            bead_glow.setColorAt(0.62, QColor(first.red(), first.green(), first.blue(), 150))
            bead_glow.setColorAt(1.0, edge)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(bead_glow))
            painter.drawEllipse(bead, bead_radius * 1.9, bead_radius * 1.9)

            # Two small orbiting glints make the liquid ring feel alive.
            if self._motion_enabled and not self._paused:
                for index in range(2):
                    orbit = (-90 + self._animation_phase * 360 + index * 180) * math.pi / 180.0
                    center = QPointF(
                        rect.center().x() + math.cos(orbit) * rect.width() * 0.555,
                        rect.center().y() + math.sin(orbit) * rect.height() * 0.555,
                    )
                    radius = max(1.3, pen_width * 0.12)
                    particle = QRadialGradient(center, radius * 2.6)
                    particle.setColorAt(0.0, QColor(255, 255, 255, 230))
                    particle.setColorAt(0.32, QColor(second.red(), second.green(), second.blue(), 180))
                    particle.setColorAt(1.0, QColor(second.red(), second.green(), second.blue(), 0))
                    painter.setBrush(QBrush(particle))
                    painter.drawEllipse(center, radius * 2.6, radius * 2.6)

        self._draw_center_text(painter, rect, side)

    def _draw_center_text(self, painter: QPainter, rect: QRectF, side: float) -> None:
        text_color = self._text_color()
        if self._paused:
            text_color.setAlpha(150)
        painter.setPen(text_color)
        countdown_font = QFont("Segoe UI")
        countdown_font.setWeight(QFont.Weight.DemiBold)
        countdown_font.setPixelSize(max(77, int(side * 0.28)))
        painter.setFont(self._fit_font(countdown_font, rect.width() * 0.78, rect.height() * 0.42))
        beat = self._heartbeat()
        if beat > 0.01:
            # Heartbeat: the digits swell at every second of the final ten.
            painter.save()
            painter.translate(rect.center())
            painter.scale(1.0 + 0.07 * beat, 1.0 + 0.07 * beat)
            painter.translate(-rect.center())
            draw_fixed_text(painter, rect, self._formatted_time())
            painter.restore()
        else:
            draw_fixed_text(painter, rect, self._formatted_time())

        secondary = QColor(self._theme.text_secondary)
        caption = "已暂停" if self._paused else self._caption
        if caption:
            caption_font = QFont("Microsoft YaHei UI")
            caption_font.setWeight(QFont.Weight.DemiBold)
            caption_font.setPixelSize(max(14, int(rect.height() * 0.058)))
            caption_font = self._fit_font(caption_font, rect.width() * 0.56, rect.height() * 0.1, caption)
            painter.setFont(caption_font)
            painter.setPen(QColor(self._theme.accent) if self._paused else secondary)
            caption_rect = QRectF(rect.left(), rect.center().y() + rect.height() * 0.17,
                                  rect.width(), rect.height() * 0.1)
            painter.drawText(caption_rect, Qt.AlignmentFlag.AlignCenter, caption)

        if self._stage_count > 1:
            first = self._level_stops()[0]
            dot = max(5.0, rect.width() * 0.02)
            gap = dot * 2.6
            total_width = (self._stage_count - 1) * gap
            y = rect.center().y() - rect.height() * 0.22
            painter.setPen(Qt.PenStyle.NoPen)
            for index in range(self._stage_count):
                x = rect.center().x() - total_width / 2 + index * gap
                if index == self._stage_index:
                    painter.setBrush(first)
                    painter.drawRoundedRect(QRectF(x - dot * 1.6, y - dot / 2, dot * 3.2, dot), dot / 2, dot / 2)
                else:
                    color = QColor(first if index < self._stage_index else secondary)
                    color.setAlpha(150 if index < self._stage_index else 80)
                    painter.setBrush(color)
                    painter.drawEllipse(QPointF(x, y), dot / 2, dot / 2)

    def _draw_completion_state(
        self,
        painter: QPainter,
        rect: QRectF,
        pen_width: float,
        color: QColor,
    ) -> None:
        full = QPen(color, pen_width)
        full.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(full)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(rect, 0, 360 * 16)

        diameter = rect.width()
        center = rect.center()
        title_color = QColor("#FF6B61") if self._theme.name == "dark" else QColor("#D92D20")
        title_font = QFont("Microsoft YaHei UI")
        title_font.setWeight(QFont.Weight.Bold)
        title_font.setPixelSize(max(28, int(diameter * 0.17)))
        painter.setFont(self._fit_font(title_font, diameter * 0.7, diameter * 0.24, "时间到"))
        painter.setPen(title_color)
        painter.drawText(QRectF(rect.left(), center.y() - diameter * 0.29, diameter, diameter * 0.26),
                         Qt.AlignmentFlag.AlignCenter, "时间到")

        if self._overtime is not None:
            overtime_font = QFont("Segoe UI")
            overtime_font.setWeight(QFont.Weight.DemiBold)
            overtime_font.setPixelSize(max(16, int(diameter * 0.085)))
            painter.setFont(overtime_font)
            secondary = QColor(self._theme.text_secondary)
            painter.setPen(secondary)
            painter.drawText(QRectF(rect.left(), center.y() - diameter * 0.03, diameter, diameter * 0.12),
                             Qt.AlignmentFlag.AlignCenter, f"超时 +{format_clock(self._overtime, True)}")

        if not self._completion_pixmap.isNull():
            size = diameter * 0.33
            bounce = math.sin(self._animation_phase * math.tau * 1.4) * diameter * 0.006
            target = QRectF(center.x() - size / 2, center.y() + diameter * 0.43 - size + bounce, size, size)
            painter.drawPixmap(target, self._completion_pixmap, QRectF(self._completion_pixmap.rect()))
