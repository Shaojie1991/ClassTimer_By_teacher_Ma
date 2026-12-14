from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QBrush,
    QCursor,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QTransform,
)
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QMenu, QPushButton,
                               QSlider, QVBoxLayout, QWidget, QWidgetAction)

from .config import load_preferences, save_preferences
from .timer_widget import LEVEL_STOPS, fixed_text_path, fixed_text_width, format_clock, heartbeat


class ScaleGrip(QWidget):
    """Visible drag-to-resize affordance for our frameless transparent window."""
    def __init__(self, owner) -> None:
        super().__init__(owner)
        self.owner = owner
        self._origin = None
        self.setFixedSize(34, 34)
        self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        self.setToolTip("按住拖动，调整悬浮数字大小")

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(21, 32, 52, 220))
        painter.drawRoundedRect(QRectF(1, 1, 32, 32), 10, 10)
        painter.setPen(QPen(QColor(205, 225, 250), 2))
        for offset in (0, 6, 12):
            painter.drawLine(QPointF(10 + offset, 25), QPointF(25, 10 + offset))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.globalPosition()
            self._start_scale = self.owner._scale
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._origin is not None:
            delta = event.globalPosition() - self._origin
            change = delta.x() if abs(delta.x()) > abs(delta.y()) else delta.y()
            self.owner.set_scale(self._start_scale + round(change / 3), persist=False)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if self._origin is not None:
            self._origin = None
            self.owner.set_scale(self.owner._scale)
            event.accept()


class FloatingTimerWindow(QWidget):
    """A compact, transparent, always-on-top countdown display."""

    restoreRequested = Signal()
    pauseRequested = Signal()
    closeRequested = Signal()
    addTimeRequested = Signal(int)
    collapseRequested = Signal()
    scaleChanged = Signal(int)

    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowTitle("ClassTimer 悬浮倒计时")
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAutoFillBackground(False)
        prefs = load_preferences()
        self._scale = prefs["floating_scale"]
        self._saved_position = prefs["floating_position"]
        self._motion_enabled = prefs["motion_enabled"]
        self._paused = False
        self._initializing_position = True
        self._task_name = ""
        self._label = ""
        self._count_up = False
        self._level = "normal"
        self._progress: float | None = None
        self._overtime: float | None = None
        self._finished = False
        self.setFixedSize(900, 350)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip("拖动可调整位置，双击切换到专注形态")

        self._control_bar = QWidget(self)
        self._control_bar.setObjectName("floatToolbar")
        self._control_bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        control_layout = QHBoxLayout(self._control_bar)
        control_layout.setContentsMargins(8, 4, 8, 4)
        control_layout.setSpacing(4)

        self.drag_handle = QLabel("拖动")
        self.drag_handle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.drag_handle.setFixedWidth(40)
        self.drag_handle.setCursor(Qt.CursorShape.SizeAllCursor)
        self.drag_handle.setToolTip("按住这里拖动悬浮窗")
        self.drag_handle.installEventFilter(self)
        control_layout.addWidget(self.drag_handle)

        self.restore_button = QPushButton("专注")
        self.pause_button = QPushButton("暂停")
        self.close_button = QPushButton("关闭")
        self.close_button.setObjectName("floatingCloseButton")
        self.add_button = QPushButton("+1分")
        self.minus1_button = QPushButton("−1分")
        self.minus1_button.setToolTip("减 1 分钟")
        self.minus10_button = QPushButton("−10秒")
        self.plus10_button = QPushButton("+10秒")
        self.cat_button = QPushButton("小猫")
        self.minus10_button.setToolTip("减 10 秒")
        self.plus10_button.setToolTip("加 10 秒")
        self.cat_button.setToolTip("切换到小猫形态，计时继续")
        self.smaller_button = QPushButton("−")
        self.larger_button = QPushButton("+")
        self.scale_button = QPushButton(f"{self._scale}%")
        self.scale_button.setToolTip("点击打开大小滑块；也可拖动右下角")
        self.smaller_button.setToolTip("缩小数字（也可 Ctrl + 滚轮）")
        self.larger_button.setToolTip("放大数字（也可 Ctrl + 滚轮）")
        for button in (self.restore_button, self.pause_button, self.minus1_button,
                       self.minus10_button, self.plus10_button,
                       self.add_button, self.smaller_button, self.scale_button, self.larger_button,
                       self.cat_button, self.close_button):
            narrow = button in (self.smaller_button, self.larger_button)
            wide = button in (self.minus10_button, self.plus10_button)
            button.setFixedSize(32 if narrow else 64 if wide else 56, 38)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            control_layout.addWidget(button)

        self._control_bar.setStyleSheet(
            """
            QWidget#floatToolbar {
                background: rgba(21, 32, 52, 232);
                border: 1px solid rgba(225, 238, 255, 95);
                border-radius: 16px;
            }
            QLabel { color: #B6C7E2; font-size: 12px; background: transparent; }
            QPushButton {
                color: white;
                background: transparent;
                border: 0;
                border-radius: 10px;
                font-family: "Microsoft YaHei UI", "Segoe UI";
                font-size: 15px;
                font-weight: 600;
            }
            QPushButton:hover {
                background: rgba(10, 132, 255, 225);
                border-color: rgba(255, 255, 255, 190);
            }
            QPushButton:pressed {
                background: rgba(0, 94, 204, 235);
            }
            QPushButton#floatingCloseButton:hover {
                background: rgba(255, 69, 58, 225);
            }
            """
        )
        self.restore_button.setToolTip("切换到专注形态，计时继续")
        self.pause_button.setToolTip("暂停或继续倒计时")
        self.close_button.setToolTip("结束计时，变回小猫")
        self.restore_button.clicked.connect(self.restoreRequested.emit)
        self.pause_button.clicked.connect(self.pauseRequested.emit)
        self.close_button.clicked.connect(self.closeRequested.emit)
        self.add_button.clicked.connect(lambda: self.addTimeRequested.emit(60))
        self.minus1_button.clicked.connect(lambda: self.addTimeRequested.emit(-60))
        self.minus10_button.clicked.connect(lambda: self.addTimeRequested.emit(-10))
        self.plus10_button.clicked.connect(lambda: self.addTimeRequested.emit(10))
        self.cat_button.clicked.connect(self.collapseRequested.emit)
        self.smaller_button.clicked.connect(lambda: self.set_scale(self._scale - 10))
        self.larger_button.clicked.connect(lambda: self.set_scale(self._scale + 10))
        self.scale_button.clicked.connect(self._show_scale_menu)
        self.resize_grip = ScaleGrip(self)
        # The toolbar only appears while the mouse is over the floating digits,
        # so it never covers the slides. Cursor polling is used instead of
        # enter/leave events: on a per-pixel transparent window the mouse falls
        # through the gaps between digits, which would make the bar flicker.
        self._menu_open = False
        self._last_hover = 0.0
        self._hover_timer = QTimer(self)
        self._hover_timer.setInterval(120)
        self._hover_timer.timeout.connect(self._check_hover)
        self._set_controls_visible(False)

        self._remaining_seconds = 5 * 60.0
        self._layout_key = None
        self._stamp = time.monotonic()
        self._digit_font = QFont("Segoe UI")
        self._digit_box = QRectF()
        self._label_slot = QRectF()
        self._gradient_phase = 0.0
        self._drag_start_position: QPoint | None = None
        self._drag_window_position: QPoint | None = None

        self._gradient_timer = QTimer(self)
        self._gradient_timer.setInterval(33)
        self._gradient_timer.timeout.connect(self._advance_gradient)
        self._position_timer = QTimer(self)
        self._position_timer.setSingleShot(True)
        self._position_timer.setInterval(500)
        self._position_timer.timeout.connect(self._save_position)
        self.set_scale(self._scale, persist=False)

    def set_task_name(self, name: str) -> None:
        self._task_name = name
        self.setWindowTitle(f"{name or 'ClassTimer'} · 悬浮倒计时")

    def set_label(self, text: str) -> None:
        """Small caption above the digits: task name or current classroom stage."""
        if text != self._label:
            self._label = text
            self.update()

    def set_count_up(self, enabled: bool) -> None:
        self._count_up = bool(enabled)
        self._sync_time_buttons()
        self._relayout()
        self.update()

    def set_level(self, level: str) -> None:
        level = level if level in LEVEL_STOPS else "normal"
        if level != self._level:
            self._level = level
            self.update()

    def set_progress(self, fraction: float | None) -> None:
        self._progress = None if fraction is None else max(0.0, min(1.0, fraction))
        self.update()

    def set_finished(self, finished: bool, overtime: float | None = None) -> None:
        changed = finished != self._finished
        self._finished = finished
        self._overtime = overtime if finished else None
        if changed:
            self.pause_button.setVisible(not finished)
            self.cat_button.setVisible(not finished)
            self._sync_time_buttons()
            self.add_button.setToolTip("再给 1 分钟，继续倒计时" if finished else "加 1 分钟")
            self._relayout()
        self._relayout_if_text_shape_changed()
        self.update()

    def _sync_time_buttons(self) -> None:
        countdown = not self._count_up
        self.add_button.setVisible(countdown)
        self.minus1_button.setVisible(countdown and not self._finished)
        self.minus10_button.setVisible(countdown and not self._finished)
        self.plus10_button.setVisible(countdown and not self._finished)

    def _text_shape(self) -> str:
        # Fixed digit cells: only the pattern of digits vs other characters
        # changes the width, e.g. "05:00" → "100:00" or "+00:05".
        return "".join("d" if char.isdigit() else char for char in self._formatted_time())

    def _relayout_if_text_shape_changed(self) -> None:
        if self._layout_key != (self._scale, self._text_shape()):
            self._relayout()

    def _relayout(self) -> None:
        """Size the window around the digits; toolbar and grip hug the digit box."""
        scale = self._scale / 100
        text = self._formatted_time()
        self._layout_key = (self._scale, self._text_shape())
        toolbar_width = max(220, self._control_bar.sizeHint().width())
        grip_room = 14 + self.resize_grip.width() + 12  # gap + grip + glow margin
        font = QFont("Segoe UI")
        font.setWeight(QFont.Weight.DemiBold)
        font.setPixelSize(max(12, int(190 * scale)))
        text_width = fixed_text_width(font, text)
        screen = QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
        max_width = screen.availableGeometry().width() - 16 if screen else 10000
        if text_width + grip_room * 2 > max_width:
            font.setPixelSize(max(12, int(font.pixelSize() * (max_width - grip_room * 2) / text_width)))
            text_width = fixed_text_width(font, text)
        cap = QFontMetricsF(font).capHeight()

        label_font = self._label_font()
        slot_height = max(48.0, QFontMetricsF(label_font).height() + 12 * scale)
        width = int(max(toolbar_width + 12, text_width + grip_room * 2))
        box_top = 6 + slot_height + 20 + 8 * scale
        box = QRectF((width - text_width) / 2, box_top, text_width, cap)
        bar_height = max(5.0, 8 * scale)
        height = int(box.bottom() + 14 * scale + bar_height + max(14.0, 10 * scale))

        old = self.geometry()
        self.setFixedSize(width, height)
        if self.isVisible() and old.width() != width:
            # Keep the digits where they were when the text gets wider/narrower.
            self.move(old.center().x() - width // 2, old.y())
        self._digit_font = font
        self._digit_box = box
        self._label_slot = QRectF(0, 6, width, slot_height)
        self._control_bar.setGeometry(int(box.center().x() - toolbar_width / 2),
                                      int(6 + slot_height - 48), toolbar_width, 48)
        self.resize_grip.move(int(box.right() + 14), int(box.bottom() - self.resize_grip.height()))
        self.update()

    def _label_font(self) -> QFont:
        font = QFont("Microsoft YaHei UI")
        font.setWeight(QFont.Weight.Bold)
        font.setPixelSize(max(13, int(20 * self._scale / 100)))
        return font

    def set_scale(self, scale: int, persist: bool = True) -> None:
        self._scale = max(60, min(250, int(scale)))
        self.scale_button.setText(f"{self._scale}%")
        self._relayout()
        self.smaller_button.setEnabled(self._scale > 60)
        self.larger_button.setEnabled(self._scale < 250)
        if self.isVisible():
            self._clamp_to_screen()
        if persist:
            save_preferences(floating_scale=self._scale)
            self.scaleChanged.emit(self._scale)
        self.update()

    def _set_controls_visible(self, visible: bool) -> None:
        self._control_bar.setVisible(visible)
        self.resize_grip.setVisible(visible)
        # The caption shares the toolbar's slot, so repaint to show / hide it.
        self.update()

    def controls_visible(self) -> bool:
        return self._control_bar.isVisible()

    def _check_hover(self) -> None:
        now = time.monotonic()
        dragging = self._drag_start_position is not None or self.resize_grip._origin is not None
        if self._menu_open or dragging or self.frameGeometry().contains(QCursor.pos()):
            self._last_hover = now
            if not self.controls_visible():
                self._set_controls_visible(True)
        elif self.controls_visible() and now - self._last_hover > 0.6:
            self._set_controls_visible(False)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._last_hover = time.monotonic()
        self._set_controls_visible(True)
        super().enterEvent(event)

    def _show_scale_menu(self) -> None:
        menu = QMenu(self)
        content = QWidget(menu)
        layout = QVBoxLayout(content)
        label = QLabel(f"悬浮大小  {self._scale}%")
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(60, 250)
        slider.setValue(self._scale)
        slider.setMinimumWidth(240)
        slider.valueChanged.connect(lambda value: (self.set_scale(value), label.setText(f"悬浮大小  {value}%")))
        layout.addWidget(label)
        layout.addWidget(slider)
        layout.addWidget(QLabel("也可拖动右下角调整大小"))
        action = QWidgetAction(menu)
        action.setDefaultWidget(content)
        menu.addAction(action)
        menu.setStyleSheet("QMenu { background: #F3F6FC; border: 1px solid #CBD8EA; padding: 12px; } QLabel { color: #233653; font-size: 14px; }")
        self._menu_open = True
        try:
            menu.exec(self.scale_button.mapToGlobal(self.scale_button.rect().bottomLeft()))
        finally:
            self._menu_open = False
            self._last_hover = time.monotonic()

    def _clamp_to_screen(self) -> None:
        screen = QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
        if screen:
            area = screen.availableGeometry()
            self.move(max(area.left(), min(self.x(), area.right() - self.width() + 1)),
                      max(area.top(), min(self.y(), area.bottom() - self.height() + 1)))

    def _save_position(self) -> None:
        if not self._initializing_position:
            self._saved_position = [self.x(), self.y()]
            save_preferences(floating_position=self._saved_position)

    def moveEvent(self, event) -> None:
        if hasattr(self, "_position_timer") and not self._initializing_position:
            self._position_timer.start()
        super().moveEvent(event)

    def set_time(self, remaining_seconds: float) -> None:
        self._remaining_seconds = max(0.0, float(remaining_seconds))
        self._stamp = time.monotonic()
        self._relayout_if_text_shape_changed()
        self.update()

    def set_theme_name(self, theme_name: str) -> None:
        del theme_name
        # The animated gradient keeps a fixed dark outline for contrast across
        # both light and dark application content.
        self.update()

    def set_paused(self, paused: bool) -> None:
        self._paused = paused
        self.pause_button.setText("继续" if paused else "暂停")
        self._sync_animation()
        self.update()

    def set_motion_enabled(self, enabled: bool) -> None:
        self._motion_enabled = enabled
        self._sync_animation()

    def _sync_animation(self) -> None:
        if self.isVisible() and self._motion_enabled and not self._paused:
            self._gradient_timer.start()
        else:
            self._gradient_timer.stop()

    def _advance_gradient(self) -> None:
        self._gradient_phase = (self._gradient_phase + 0.0033) % 1.0
        self.update()

    def show_at_top_center(self) -> None:
        screen = QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
        self._initializing_position = True
        if self._saved_position:
            self.move(*self._saved_position)
        elif screen is not None:
            available = screen.availableGeometry()
            self.move(
                available.center().x() - self.width() // 2,
                available.top() + 34,
            )
        self._clamp_to_screen()
        self._initializing_position = False
        self.show()
        self.raise_()

    def _formatted_time(self) -> str:
        if self._finished:
            return "时间到" if self._overtime is None else f"+{format_clock(self._overtime, True)}"
        return format_clock(self._remaining_seconds, self._count_up)

    def _level_colors(self) -> tuple[QColor, ...] | None:
        if self._finished:
            return tuple(QColor(value) for value in LEVEL_STOPS["urgent"])
        stops = LEVEL_STOPS.get(self._level)
        return None if stops is None else tuple(QColor(value) for value in stops)

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        scale = self._scale / 100
        label = "时间到" if self._finished and self._overtime is not None else self._label
        if label and not self.controls_visible():
            label_font = self._label_font()
            label_metrics = QFontMetricsF(label_font)
            label_width = min(self.width() - 40, label_metrics.horizontalAdvance(label) + 32 * scale)
            slot = self._label_slot
            pill_height = label_metrics.height() + 12 * scale
            pill = QRectF(self._digit_box.center().x() - label_width / 2,
                          slot.bottom() - pill_height, label_width, pill_height)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(200, 40, 40, 225) if self._finished else QColor(21, 32, 52, 205))
            painter.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
            painter.setFont(label_font)
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(pill, Qt.AlignmentFlag.AlignCenter,
                             label_metrics.elidedText(label, Qt.TextElideMode.ElideRight, pill.width() - 20 * scale))

        # Glyphs sit in a stable box (fixed digit cells + cap height), never
        # centred on ink bounds, so the digits and colon never shift.
        self._relayout_if_text_shape_changed()
        font = self._digit_font
        box = QRectF(self._digit_box)
        glyphs = fixed_text_path(font, self._formatted_time())
        glyphs.translate(box.left(), box.bottom())
        if (self._motion_enabled and self._level == "urgent" and not self._paused
                and not self._finished and not self._count_up):
            # Heartbeat in the final ten seconds: digits swell at every second.
            live = max(0.0, self._remaining_seconds - (time.monotonic() - self._stamp))
            beat = heartbeat(live)
            if beat > 0.01:
                factor = 1.0 + 0.05 * beat
                center = box.center()
                glyphs = (QTransform().translate(center.x(), center.y()).scale(factor, factor)
                          .translate(-center.x(), -center.y())).map(glyphs)

        if self._paused and not self._finished:
            # Paused digits are dimmed so the class can tell at a glance.
            painter.setOpacity(0.5)
        shadow_path = QPainterPath(glyphs)
        shadow_path.translate(3, 5)
        shadow_pen = QPen(QColor(3, 12, 27, 72), 11)
        shadow_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(shadow_pen)
        painter.setBrush(QColor(3, 12, 27, 34))
        painter.drawPath(shadow_path)

        level_colors = self._level_colors()
        glow_color = QColor.fromHsvF(
            (self._gradient_phase + 0.52) % 1.0, 0.62, 1.0
        ) if level_colors is None else QColor(level_colors[1])
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for glow_width, glow_alpha in ((17, 22), (13, 34), (9, 48)):
            animated_glow = QColor(glow_color)
            animated_glow.setAlpha(glow_alpha)
            glow_pen = QPen(animated_glow, glow_width)
            glow_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(glow_pen)
            painter.drawPath(glyphs)

        number_gradient = QLinearGradient(
            box.topLeft(), box.bottomRight()
        )
        if level_colors is None:
            for position, hue_offset in (
                (0.00, 0.00),
                (0.20, 0.16),
                (0.40, 0.32),
                (0.60, 0.50),
                (0.80, 0.68),
                (1.00, 0.84),
            ):
                number_gradient.setColorAt(
                    position,
                    QColor.fromHsvF(
                        (self._gradient_phase + hue_offset) % 1.0,
                        0.74,
                        1.0,
                    ),
                )
        else:
            # Amber / red alert colours replace the rainbow when time runs low.
            number_gradient.setColorAt(0.0, level_colors[1])
            number_gradient.setColorAt(0.5, level_colors[0])
            number_gradient.setColorAt(1.0, level_colors[2])

        outline_pen = QPen(QColor(16, 42, 86, 232), 5.5)
        outline_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(outline_pen)
        painter.setBrush(QBrush(number_gradient))
        painter.drawPath(glyphs)

        if self._progress is not None and not self._finished and not self._count_up:
            bounds = box
            bar_height = max(5.0, 8 * scale)
            bar = QRectF(bounds.left() + 6, bounds.bottom() + 14 * scale, bounds.width() - 12, bar_height)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(21, 32, 52, 150))
            painter.drawRoundedRect(bar, bar_height / 2, bar_height / 2)
            fill_color = QColor("#0A84FF") if level_colors is None else QColor(level_colors[0])
            fill = QRectF(bar.left(), bar.top(), max(bar_height, bar.width() * self._progress), bar_height)
            painter.setBrush(fill_color)
            painter.drawRoundedRect(fill, bar_height / 2, bar_height / 2)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._set_controls_visible(False)
        self._hover_timer.start()
        self._sync_animation()

    def hideEvent(self, event) -> None:  # noqa: N802
        self._hover_timer.stop()
        self._gradient_timer.stop()
        self._position_timer.stop()
        self._save_position()
        super().hideEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start_position = event.globalPosition().toPoint()
            self._drag_window_position = self.frameGeometry().topLeft()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            window_handle = self.windowHandle()
            if window_handle is not None and window_handle.startSystemMove():
                event.accept()
                return
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if (
            event.buttons() & Qt.MouseButton.LeftButton
            and self._drag_start_position is not None
            and self._drag_window_position is not None
        ):
            delta = event.globalPosition().toPoint() - self._drag_start_position
            self.move(self._drag_window_position + delta)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start_position = None
            self._drag_window_position = None
            self._clamp_to_screen()
            self._save_position()
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.restoreRequested.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def eventFilter(self, watched, event) -> bool:
        if watched is self.drag_handle:
            handlers = {QEvent.Type.MouseButtonPress: self.mousePressEvent,
                        QEvent.Type.MouseMove: self.mouseMoveEvent,
                        QEvent.Type.MouseButtonRelease: self.mouseReleaseEvent}
            handler = handlers.get(event.type())
            if handler:
                handler(event)
                return True
        return super().eventFilter(watched, event)

    def wheelEvent(self, event) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.set_scale(self._scale + (10 if event.angleDelta().y() > 0 else -10))
            event.accept()
        else:
            super().wheelEvent(event)

    def closeEvent(self, event) -> None:
        # Alt+F4 on this separate top-level window must not leave a hidden timer.
        self.closeRequested.emit()
        event.accept()
