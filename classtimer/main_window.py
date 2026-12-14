from __future__ import annotations

import time
from math import cos, radians, sin, sqrt

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSystemTrayIcon,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QGridLayout,
)

from .config import (
    configured_resource_path,
    load_finish_image_path,
    load_finish_sound_mode,
    load_theme_name,
    load_preferences,
    load_volume_percent,
    parse_presets,
    resource_path,
    save_preferences,
    save_volume_percent,
    save_finish_sound_mode,
    save_theme_name,
)
from . import __version__
from .cat_bubble import CatBubble
from .cat_pet import CatPetWidget
from .floating_timer import FloatingTimerWindow
from .sound import SoundManager
from .stage_editor import StageEditorDialog, format_stage_time
from .startup import registry_startup_enabled, set_registry_startup_enabled
from .theme import DARK_THEME, LIGHT_THEME, Theme, build_stylesheet, theme_by_name
from .time_up_overlay import TimeUpOverlay
from .timer_widget import TimerWidget, format_clock
from .toggle_switch import ToggleSwitch
from .wheel_time_input import WheelTimeInput
from .window_integration import mark_fullscreen, set_title_bar_colors

DEFAULT_SECONDS = 5 * 60
FALLBACK_SECONDS = 5 * 60
LAUNCHER_WIDTH = 112
LAUNCHER_HEIGHT = 135
BUBBLE_GAP = 4
DISPLAY_MODE_LABELS = {"ring": "专注", "floating": "悬浮", "cat": "小猫"}
DEFAULT_HEADLINE = "逝者如斯夫，不舍昼夜~"
TIMER_MODE_LABELS = {"countdown": "倒计时", "stopwatch": "正计时", "sequence": "分段流程"}
START_LABELS = {"countdown": "开始倒计时", "stopwatch": "开始正计时", "sequence": "开始分段流程"}
SOUND_LABELS = {"teacher": "马老师语音", "cat": "猫咪叫声", "bell": "提示铃", "silent": "静音"}
MAX_STOPWATCH_SECONDS = 59999
MAX_OVERTIME_SECONDS = 99 * 60
# Native title bar colours, picked to blend with the window's glass background.
TITLE_BAR_COLORS = {"light": ("#E8EFFB", "#1B2A44"), "dark": ("#172131", "#E2E8F0")}


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("ClassTimer By teacher Ma")
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(740, 680)
        self.resize(840, 780)
        self.setMouseTracking(True)

        self._theme = theme_by_name(load_theme_name())
        self._preferences = load_preferences()
        self._volume_percent = load_volume_percent()
        self._startup_enabled = registry_startup_enabled()
        self._finish_sound_mode = load_finish_sound_mode()
        self._total_seconds = self._preferences["last_seconds"]
        self._initial_seconds = self._total_seconds
        self._remaining_seconds = float(self._total_seconds)
        self._timer_mode = self._preferences["timer_mode"]
        self._stages: list[dict] = self._preferences["sequence"]
        self._stage_index = 0
        # Seconds the current run started with, used by "重来" (restart).
        self._run_seconds = self._total_seconds
        self._elapsed_seconds = 0.0
        self._stopwatch_origin = 0.0
        self._started_wall = ""
        self._warned = False
        self._overtime_seconds: float | None = None
        self._notice_text = ""
        self._notice_until = 0.0
        self._last_tray_tip = ""
        # "Collapsed": the timer keeps running while only the cat (with a
        # remaining-time bubble) is shown; clicking the cat expands again.
        self._collapsed = False
        self._collapse_return = "ring"
        self._flash_generation = 0
        self._running = False
        self._paused = False
        self._finished = False
        self._focus_mode = False
        self._floating_mode = False
        self._display_mode = self._preferences["display_mode"]
        self._launcher_mode = False
        self._is_quitting = False
        self._finish_generation = 0
        self._normal_geometry = None
        self._fullscreen_geometry = None
        self._fullscreen_flags = None
        self._fullscreen_transition = False
        self._shell_fullscreen_marked = False
        self._drag_start_position: QPoint | None = None
        self._drag_window_position: QPoint | None = None
        self._end_time = 0.0

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(100)
        self._tick_timer.timeout.connect(self._tick)

        self._hide_focus_timer = QTimer(self)
        self._hide_focus_timer.setSingleShot(True)
        self._hide_focus_timer.setInterval(3200)
        self._hide_focus_timer.timeout.connect(self._hide_focus_controls_if_allowed)

        self._hint_timer = QTimer(self)
        self._hint_timer.setSingleShot(True)
        self._hint_timer.setInterval(1300)
        self._hint_timer.timeout.connect(lambda: self.hint_label.hide())

        # Wall clock / expected end time in the focus header, also while paused.
        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(1000)
        self._clock_timer.timeout.connect(self._on_clock_tick)

        self._sound_manager = SoundManager(self)
        self._sound_manager.set_volume_percent(self._volume_percent)

        self._build_ui()
        self._floating_timer = FloatingTimerWindow()
        self._floating_timer.restoreRequested.connect(self._restore_floating_to_ring)
        self._floating_timer.pauseRequested.connect(self._toggle_pause)
        self._floating_timer.closeRequested.connect(self._close_floating)
        self._floating_timer.collapseRequested.connect(self._collapse_to_cat)
        self._time_up_overlay = TimeUpOverlay(self)
        self._time_up_overlay.done.connect(self._on_time_up_flash_done)
        self._floating_timer.addTimeRequested.connect(self._add_time)
        self._floating_timer.scaleChanged.connect(self._sync_scale_slider)
        self._floating_timer.set_motion_enabled(self._preferences["motion_enabled"])
        self.timer_widget.set_motion_enabled(self._preferences["motion_enabled"])
        self._apply_theme()
        self._load_completion_image()
        self._sync_inputs_from_seconds(self._total_seconds)
        self._update_shortcut_selection()
        self._set_timer_mode(self._timer_mode, persist=False)
        self._update_buttons()
        self._setup_tray()
        self._enter_launcher_mode(initial=True)

        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def center_on_screen(self) -> None:
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        geometry = screen.availableGeometry()
        if self._launcher_mode:
            anchor = self._preferences.get("cat_anchor") if self._collapsed else None
            if anchor and QApplication.screenAt(QPoint(anchor[0], anchor[1] - 20)) is not None:
                # Where the teacher last dragged the timer cat (bottom-centre).
                self._apply_launcher_size(QPoint(*anchor))
                return
            # Idle / finished cat: always back to the top-right corner of the desktop.
            margin = 28
            self.move(geometry.right() - self.width() - margin, geometry.top() + margin)
            return
        frame = self.frameGeometry()
        frame.moveCenter(geometry.center())
        self.move(frame.topLeft())

    def _build_ui(self) -> None:
        self.root = QWidget()
        self.root.setObjectName("root")
        self.root.setMouseTracking(True)
        self.setCentralWidget(self.root)

        root_layout = QVBoxLayout(self.root)
        root_layout.setContentsMargins(10, 10, 10, 10)
        root_layout.setSpacing(0)

        self.launcher_frame = QFrame()
        self.launcher_frame.setObjectName("launcherFrame")
        self.launcher_frame.setFixedSize(LAUNCHER_WIDTH, LAUNCHER_HEIGHT)
        self.launcher_frame.setCursor(Qt.CursorShape.PointingHandCursor)
        self.launcher_frame.setMouseTracking(True)
        self.launcher_frame.installEventFilter(self)
        launcher_layout = QVBoxLayout(self.launcher_frame)
        launcher_layout.setContentsMargins(0, 0, 0, 0)
        launcher_layout.setSpacing(BUBBLE_GAP)
        self.cat_bubble = CatBubble()
        self.cat_bubble.set_scale(self._preferences["cat_scale"])
        self.cat_bubble.setToolTip("计时进行中 · 点击回到上一个形态，右键可切换专注 / 悬浮")
        self.cat_bubble.installEventFilter(self)
        self.cat_bubble.hide()
        launcher_layout.addWidget(self.cat_bubble, 0, Qt.AlignmentFlag.AlignHCenter)
        self.launcher_avatar_label = CatPetWidget(compact=True)
        self.launcher_avatar_label.setObjectName("launcherAvatar")
        self.launcher_avatar_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.launcher_avatar_label.installEventFilter(self)
        # The cat keeps its size; a wide bubble only widens the window around it.
        self.launcher_avatar_label.setFixedSize(LAUNCHER_WIDTH, LAUNCHER_HEIGHT)
        launcher_layout.addWidget(self.launcher_avatar_label, 0, Qt.AlignmentFlag.AlignHCenter)
        root_layout.addWidget(self.launcher_frame, 0, Qt.AlignmentFlag.AlignCenter)
        self.launcher_frame.hide()

        self.card = QFrame()
        self.card.setObjectName("contentCard")
        self.card.setMouseTracking(True)
        self.card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        root_layout.addWidget(self.card, 1)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(30, 22, 30, 20)
        card_layout.setSpacing(10)

        self.header = QWidget()
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(12)

        title_stack = QVBoxLayout()
        title_stack.setContentsMargins(0, 0, 0, 0)
        title_stack.setSpacing(4)

        self.title_label = QLabel("做题倒计时")
        self.title_label.setObjectName("titleLabel")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.subtitle_label = QLabel("CLASS TIMER   /   把时间留给思考")
        self.subtitle_label.setObjectName("subtitleLabel")
        self.subtitle_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        title_stack.addWidget(self.title_label)
        title_stack.addWidget(self.subtitle_label)

        self.theme_button = QToolButton()
        self.theme_button.setObjectName("themeButton")
        self.theme_button.setIconSize(QSize(24, 24))
        self.theme_button.setToolTip("切换主题")
        self.theme_button.setFixedSize(46, 46)
        self.theme_button.clicked.connect(self._toggle_theme)

        self.header_restore_button = QToolButton()
        self.header_restore_button.setObjectName("globalRestoreButton")
        self.header_restore_button.setText("小猫")
        self.header_restore_button.setToolTip("变回小猫")
        self.header_restore_button.setFixedSize(64, 40)
        self.header_restore_button.clicked.connect(self.reset_to_avatar_mode)

        self.settings_button = QToolButton()
        self.settings_button.setObjectName("settingsButton")
        self.settings_button.setIconSize(QSize(24, 24))
        self.settings_button.setToolTip("设置")
        self.settings_button.setFixedSize(46, 46)
        self.settings_button.clicked.connect(self._open_settings)

        # Kept for compatibility; "−" already collapses the setup page to the cat.
        self.header_restore_button.hide()
        header_layout.addLayout(title_stack, 1)
        header_layout.addWidget(self.settings_button)
        header_layout.addWidget(self.theme_button)
        # Keep explicit controls inside our custom glass header. Native caption
        # buttons are not reliable on Windows translucent / frameless transitions.
        self.window_minimize_button = QToolButton()
        self.window_minimize_button.setObjectName("windowControl")
        self.window_minimize_button.setText("−")
        self.window_minimize_button.setToolTip("收起为小猫（计时中转为悬浮数字）")
        self.window_minimize_button.setAccessibleName("收起窗口")
        self.window_minimize_button.setFixedSize(34, 36)
        self.window_minimize_button.clicked.connect(self.showMinimized)
        self.window_size_button = QToolButton()
        self.window_size_button.setObjectName("windowSizeButton")
        self.window_size_button.setText("全屏")
        self.window_size_button.setToolTip("全屏 / 窗口化（F11）")
        self.window_size_button.setAccessibleName("全屏或窗口化")
        self.window_size_button.setFixedSize(66, 36)
        self.window_size_button.clicked.connect(self._toggle_fullscreen)
        self.window_close_button = QToolButton()
        self.window_close_button.setObjectName("windowCloseButton")
        self.window_close_button.setText("×")
        self.window_close_button.setToolTip("关闭程序")
        self.window_close_button.setAccessibleName("关闭程序")
        self.window_close_button.setFixedSize(34, 36)
        self.window_close_button.clicked.connect(self.close)
        header_layout.addWidget(self.window_minimize_button)
        header_layout.addWidget(self.window_size_button)
        header_layout.addWidget(self.window_close_button)
        card_layout.addWidget(self.header)

        self.mode_segment = QFrame()
        self.mode_segment.setObjectName("segment")
        segment_layout = QHBoxLayout(self.mode_segment)
        segment_layout.setContentsMargins(4, 4, 4, 4)
        segment_layout.setSpacing(4)
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.mode_buttons: dict[str, QPushButton] = {}
        mode_tips = {
            "countdown": "设定时长，倒数到 0",
            "stopwatch": "从 00:00 开始正向计时，适合演讲、实验、朗读",
            "sequence": "多个环节按顺序自动衔接，如 思考 → 讨论 → 分享",
        }
        for mode, label in TIMER_MODE_LABELS.items():
            button = QPushButton(label)
            button.setObjectName("segmentButton")
            button.setCheckable(True)
            button.setFixedHeight(36)
            button.setToolTip(mode_tips[mode])
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda checked=False, m=mode: self._set_timer_mode(m))
            self.mode_group.addButton(button)
            self.mode_buttons[mode] = button
            segment_layout.addWidget(button, 1)
        card_layout.addWidget(self.mode_segment)

        self.hint_label = QLabel("")
        self.hint_label.setObjectName("hintLabel")
        self.hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint_label.hide()
        card_layout.addWidget(self.hint_label)

        self.focus_controls = QFrame()
        self.focus_controls.setObjectName("focusControls")
        self.focus_controls.setMouseTracking(True)
        focus_layout = QHBoxLayout(self.focus_controls)
        focus_layout.setContentsMargins(10, 8, 10, 8)
        focus_layout.setSpacing(6)
        self.focus_pause_button = QPushButton("暂停")
        self.focus_pause_button.setObjectName("focusButton")
        self.focus_reset_button = QPushButton("重来")
        self.focus_reset_button.setObjectName("focusButton")
        self.focus_restore_button = QPushButton("结束")
        self.focus_restore_button.setObjectName("focusButton")
        self.focus_restore_button.setToolTip("结束计时，变回小猫")
        self.focus_pause_button.clicked.connect(self._toggle_pause)
        self.focus_reset_button.clicked.connect(self._restart)
        self.focus_restore_button.clicked.connect(self.reset_to_avatar_mode)
        self.focus_add_button = QPushButton("+1分")
        self.focus_add_button.setToolTip("加 1 分钟（Ctrl + ↑ 或 +）")
        self.focus_add_button.clicked.connect(lambda: self._add_time(60))
        self.focus_pause_button.setToolTip("暂停 / 继续（空格）")
        self.focus_reset_button.setToolTip("从头再来一轮（R）")
        self.focus_minus1_button = QPushButton("−1分")
        self.focus_minus1_button.setToolTip("减 1 分钟")
        self.focus_minus1_button.clicked.connect(lambda: self._add_time(-60))
        self.focus_minus10_button = QPushButton("−10秒")
        self.focus_minus10_button.setToolTip("减 10 秒")
        self.focus_minus10_button.clicked.connect(lambda: self._add_time(-10))
        self.focus_plus10_button = QPushButton("+10秒")
        self.focus_plus10_button.setToolTip("加 10 秒")
        self.focus_plus10_button.clicked.connect(lambda: self._add_time(10))
        self.focus_cat_button = QPushButton("小猫")
        self.focus_cat_button.setToolTip("切换到小猫形态，计时继续")
        self.focus_cat_button.clicked.connect(self._collapse_to_cat)
        self.focus_float_button = QPushButton("悬浮")
        self.focus_float_button.clicked.connect(self._switch_to_floating)
        self.focus_fullscreen_button = QPushButton("全屏")
        self.focus_fullscreen_button.clicked.connect(self._toggle_fullscreen)
        focus_layout.addWidget(self.focus_pause_button)
        focus_layout.addWidget(self.focus_minus1_button)
        focus_layout.addWidget(self.focus_minus10_button)
        focus_layout.addWidget(self.focus_plus10_button)
        focus_layout.addWidget(self.focus_add_button)
        focus_layout.addWidget(self.focus_reset_button)
        focus_layout.addWidget(self.focus_float_button)
        focus_layout.addWidget(self.focus_cat_button)
        focus_layout.addWidget(self.focus_fullscreen_button)
        focus_layout.addWidget(self.focus_restore_button)
        self.focus_controls.hide()

        self.focus_header = QWidget()
        focus_header_layout = QVBoxLayout(self.focus_header)
        focus_header_layout.setContentsMargins(0, 0, 0, 0)
        focus_header_layout.setSpacing(0)
        side_row = QHBoxLayout()
        side_row.setContentsMargins(4, 0, 4, 0)
        self.clock_label = QLabel()
        self.clock_label.setObjectName("focusSide")
        self.clock_label.setToolTip("现在时间")
        self.end_label = QLabel()
        self.end_label.setObjectName("focusSide")
        self.end_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        side_row.addWidget(self.clock_label)
        side_row.addStretch(1)
        side_row.addWidget(self.end_label)
        self.session_label = QLabel()
        self.session_label.setObjectName("sessionLabel")
        self.session_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # Long task names are elided instead of widening the window.
        self.session_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._session_full_text = ""
        focus_header_layout.addLayout(side_row)
        focus_header_layout.addWidget(self.session_label)
        self.focus_header.hide()
        card_layout.addWidget(self.focus_header)

        self.timer_row = QWidget()
        self.timer_row.setMouseTracking(True)
        timer_row_layout = QHBoxLayout(self.timer_row)
        timer_row_layout.setContentsMargins(0, 0, 0, 0)
        timer_row_layout.setSpacing(8)

        self.avatar_frame = QFrame()
        self.avatar_frame.setObjectName("avatarFrame")
        self.avatar_frame.setFixedSize(106, 128)
        self.avatar_frame.setMouseTracking(True)
        avatar_layout = QVBoxLayout(self.avatar_frame)
        avatar_layout.setContentsMargins(0, 0, 0, 0)
        self.avatar_label = CatPetWidget(compact=True)
        avatar_layout.addWidget(self.avatar_label)

        self.timer_widget = TimerWidget()
        self.timer_widget.setMouseTracking(True)
        self.timer_widget.setMinimumSize(180, 140)
        self.timer_widget.setMaximumSize(16777215, 160)

        self.right_balance = QWidget()
        self.right_balance.setFixedWidth(106)
        timer_row_layout.addWidget(self.avatar_frame, 0, Qt.AlignmentFlag.AlignVCenter)
        timer_row_layout.addWidget(self.timer_widget, 1)
        timer_row_layout.addWidget(self.right_balance)
        self.timer_row.setMinimumHeight(140)
        self.timer_row.setMaximumHeight(160)
        card_layout.addWidget(self.timer_row)

        self.task_input = QLineEdit(self._preferences["task_name"])
        self.task_input.setObjectName("taskInput")
        self.task_input.setPlaceholderText("这一轮做什么？  例如：随堂练习 · 第 3 题（选填）")
        self.task_input.setMaxLength(24)
        self.task_input.setFixedHeight(42)
        self.task_input.setClearButtonEnabled(True)
        self.task_input.editingFinished.connect(lambda: save_preferences(task_name=self.task_input.text().strip()))
        self.task_input.returnPressed.connect(self._start)
        card_layout.addWidget(self.task_input)

        self.shortcut_widget = QWidget()
        shortcut_layout = QVBoxLayout(self.shortcut_widget)
        shortcut_layout.setContentsMargins(0, 2, 0, 0)
        shortcut_layout.setSpacing(12)
        self.shortcut_group = QButtonGroup(self)
        self.shortcut_group.setExclusive(True)

        self.preset_row = QHBoxLayout()
        self.preset_row.setContentsMargins(0, 0, 0, 0)
        self.preset_row.setSpacing(10)
        self.quick_buttons: dict[int, QPushButton] = {}
        self._rebuild_presets()

        shortcut_layout.addLayout(self.preset_row)
        card_layout.addWidget(self.shortcut_widget)

        self.custom_widget = QWidget()
        custom_layout = QHBoxLayout(self.custom_widget)
        custom_layout.setContentsMargins(0, 0, 0, 0)
        custom_layout.setSpacing(12)

        self.section_label = QLabel("自定义")
        self.section_label.setObjectName("sectionLabel")
        self.section_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        custom_layout.addWidget(self.section_label, 1)

        input_row = QHBoxLayout()
        input_row.setContentsMargins(0, 0, 0, 0)
        input_row.setSpacing(10)
        self.minute_input = WheelTimeInput("分", 0, 999)
        self.second_input = WheelTimeInput("秒", 0, 59, edit_maximum=999)
        self.minute_input.stepped.connect(self._step_minutes)
        self.second_input.stepped.connect(self._step_seconds)
        self.minute_input.valueCommitted.connect(self._commit_minutes)
        self.second_input.valueCommitted.connect(self._commit_seconds)
        input_row.addWidget(self.minute_input)
        input_row.addWidget(self.second_input)
        custom_layout.addLayout(input_row)
        card_layout.addWidget(self.custom_widget)

        self.stopwatch_hint = QLabel(
            "从 00:00 开始正向计时，可随时暂停、继续。\n适合演讲展示、实验操作、朗读背诵等需要记录用时的环节。"
        )
        self.stopwatch_hint.setObjectName("modeHint")
        self.stopwatch_hint.setWordWrap(True)
        self.stopwatch_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(self.stopwatch_hint)

        self.stage_panel = QFrame()
        self.stage_panel.setObjectName("stagePanel")
        stage_layout = QVBoxLayout(self.stage_panel)
        stage_layout.setContentsMargins(14, 12, 14, 12)
        stage_layout.setSpacing(10)
        self.stage_chip_row = QHBoxLayout()
        self.stage_chip_row.setContentsMargins(0, 0, 0, 0)
        self.stage_chip_row.setSpacing(6)
        stage_layout.addLayout(self.stage_chip_row)
        stage_footer = QHBoxLayout()
        stage_footer.setContentsMargins(0, 0, 0, 0)
        self.stage_summary_label = QLabel()
        self.stage_summary_label.setObjectName("sectionLabel")
        self.stage_edit_button = QPushButton("编辑环节")
        self.stage_edit_button.setObjectName("linkButton")
        self.stage_edit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stage_edit_button.clicked.connect(self._edit_stages)
        stage_footer.addWidget(self.stage_summary_label, 1)
        stage_footer.addWidget(self.stage_edit_button)
        stage_layout.addLayout(stage_footer)
        card_layout.addWidget(self.stage_panel)
        self._rebuild_stage_chips()

        self.display_mode_widget = QWidget()
        display_mode_layout = QHBoxLayout(self.display_mode_widget)
        display_mode_layout.setContentsMargins(0, 0, 0, 0)
        display_mode_layout.setSpacing(8)

        self.display_mode_label = QLabel("显示形态")
        self.display_mode_label.setObjectName("sectionLabel")
        self.display_mode_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        display_mode_layout.addWidget(self.display_mode_label, 1)

        display_mode_row = QHBoxLayout()
        display_mode_row.setContentsMargins(0, 0, 0, 0)
        display_mode_row.setSpacing(10)
        self.display_mode_group = QButtonGroup(self)
        self.display_mode_group.setExclusive(True)
        self.display_mode_buttons: dict[str, QPushButton] = {}
        mode_tips = {
            "ring": "专注：大圆环倒计时，可全屏",
            "floating": "悬浮：透明大数字浮在屏幕上，不挡其他内容",
            "cat": "小猫：只留小猫和头顶的剩余时间，最不占地方",
        }
        for mode, label in DISPLAY_MODE_LABELS.items():
            button = QPushButton(label)
            button.setObjectName("displayModeButton")
            button.setCheckable(True)
            button.setFixedSize(140, 48)
            button.setToolTip(mode_tips[mode])
            button.clicked.connect(
                lambda checked=False, selected_mode=mode: self._set_display_mode(selected_mode)
            )
            self.display_mode_group.addButton(button)
            self.display_mode_buttons[mode] = button
            display_mode_row.addWidget(button, 1)
        self.display_mode_buttons[self._display_mode].setChecked(True)
        display_mode_layout.addLayout(display_mode_row)
        card_layout.addWidget(self.display_mode_widget)

        self.controls_widget = QWidget()
        controls_layout = QVBoxLayout(self.controls_widget)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        controls_layout.setSpacing(14)

        self.start_button = QPushButton("开始倒计时")
        self.start_button.setObjectName("primaryButton")
        self.start_button.setFixedHeight(54)
        self.start_button.clicked.connect(self._start)
        controls_layout.addWidget(self.start_button)

        self.pause_button = QPushButton("暂停", self.controls_widget)
        self.pause_button.setObjectName("secondaryButton")
        self.pause_button.setFixedHeight(54)
        self.reset_button = QPushButton("重置", self.controls_widget)
        self.reset_button.setObjectName("secondaryButton")
        self.reset_button.setFixedHeight(54)
        self.pause_button.clicked.connect(self._toggle_pause)
        self.reset_button.clicked.connect(self._reset)
        # Retain shared state controls without cluttering the setup screen.
        self.pause_button.hide()
        self.reset_button.hide()
        card_layout.addWidget(self.controls_widget)

        self.recent_widget = QWidget()
        self.recent_layout = QHBoxLayout(self.recent_widget)
        self.recent_layout.setContentsMargins(0, 0, 0, 0)
        self.recent_layout.setSpacing(6)
        card_layout.addWidget(self.recent_widget)
        self._rebuild_recent()

        card_layout.addWidget(self.focus_controls)

        self.settings_dialog = QDialog(self)
        self.settings_dialog.setObjectName("settingsDialog")
        self.settings_dialog.setWindowTitle("设置")
        self.settings_dialog.setModal(True)
        self.settings_dialog.setMinimumWidth(600)
        self.settings_dialog.setWindowFlag(
            Qt.WindowType.WindowContextHelpButtonHint, False
        )
        dialog_layout = QVBoxLayout(self.settings_dialog)
        dialog_layout.setContentsMargins(24, 22, 24, 20)
        dialog_layout.setSpacing(10)

        self.settings_title_label = QLabel("应用设置")
        self.settings_title_label.setObjectName("settingsTitle")
        self.settings_subtitle_label = QLabel("设置自动保存，下次打开仍是你熟悉的样子。")
        self.settings_subtitle_label.setObjectName("settingsSubtitle")
        dialog_layout.addWidget(self.settings_title_label)
        dialog_layout.addWidget(self.settings_subtitle_label)

        self.settings_scroll = QScrollArea()
        self.settings_scroll.setObjectName("settingsScroll")
        self.settings_scroll.setWidgetResizable(True)
        self.settings_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.settings_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        settings_body = QWidget()
        settings_body.setObjectName("settingsBody")
        settings_layout = QVBoxLayout(settings_body)
        settings_layout.setContentsMargins(0, 0, 6, 0)
        settings_layout.setSpacing(8)
        self.settings_scroll.setWidget(settings_body)
        dialog_layout.addWidget(self.settings_scroll, 1)

        # ---- 计时与提醒 ----
        reminder_group = self._settings_group(settings_layout, "计时与提醒")
        self.warn_combo = QComboBox()
        for minutes in (0, 1, 2, 3, 5):
            self.warn_combo.addItem("不提醒" if minutes == 0 else f"剩 {minutes} 分钟时", minutes)
        self.warn_combo.setCurrentIndex(max(0, self.warn_combo.findData(self._preferences["warn_minutes"])))
        self.warn_combo.currentIndexChanged.connect(self._set_warn_minutes)
        self._settings_row(reminder_group, "提前提醒", "在屏幕上静默提示剩余时间，不响铃", self.warn_combo)
        self.color_alert_switch = self._switch(self._preferences["color_alert"], self._set_color_alert)
        self._settings_row(reminder_group, "剩余时间变色", "时间不多时数字变橙，最后 10 秒变红", self.color_alert_switch)
        self.finish_action_combo = QComboBox()
        self.finish_action_combo.addItem("自动回到小猫", "pet")
        self.finish_action_combo.addItem("停留并显示超时", "overtime")
        self.finish_action_combo.setCurrentIndex(
            max(0, self.finish_action_combo.findData(self._preferences["finish_action"])))
        self.finish_action_combo.currentIndexChanged.connect(self._set_finish_action)
        self.flash_switch = self._switch(self._preferences["finish_flash"], self._set_finish_flash)
        self._settings_row(reminder_group, "时间到全屏提示", "变回小猫前全屏闪烁大字“时间到”约 2.5 秒，点击可提前关闭",
                           self.flash_switch)
        self._settings_row(reminder_group, "时间到以后", "专注和悬浮结束后都变回小猫；也可停留显示超时", self.finish_action_combo,
                           last=True)

        # ---- 声音 ----
        sound_group = self._settings_group(settings_layout, "声音")
        self.sound_mode_combo = QComboBox()
        self.sound_mode_combo.setObjectName("soundModeCombo")
        for mode, label in SOUND_LABELS.items():
            self.sound_mode_combo.addItem(label, mode)
        current_index = self.sound_mode_combo.findData(self._finish_sound_mode)
        self.sound_mode_combo.setCurrentIndex(max(0, current_index))
        self.sound_mode_combo.currentIndexChanged.connect(self._set_finish_sound_mode)
        self._settings_row(sound_group, "结束提示音", "倒计时结束后播放；静音时也不响提示铃", self.sound_mode_combo)
        volume_widget = QWidget()
        volume_row = QHBoxLayout(volume_widget)
        volume_row.setContentsMargins(0, 0, 0, 0)
        volume_row.setSpacing(10)
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setObjectName("volumeSlider")
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(self._volume_percent)
        self.volume_slider.setMinimumWidth(170)
        self.volume_value = QLabel(f"{self._volume_percent}%")
        self.volume_value.setObjectName("volumeValue")
        self.volume_value.setFixedWidth(44)
        self.volume_slider.valueChanged.connect(self._set_volume)
        self.preview_button = QPushButton("试听")
        self.preview_button.setFixedSize(72, 36)
        self.preview_button.clicked.connect(self._preview_sound)
        volume_row.addWidget(self.volume_slider, 1)
        volume_row.addWidget(self.volume_value)
        volume_row.addWidget(self.preview_button)
        self._settings_row(sound_group, "音量", "", volume_widget, last=True)

        # ---- 显示 ----
        display_group = self._settings_group(settings_layout, "显示")
        self.clock_switch = self._switch(self._preferences["show_clock"], self._set_show_clock)
        self._settings_row(display_group, "显示当前时间", "专注页左上角显示时钟，右上角显示预计结束时间",
                           self.clock_switch)
        self.motion_switch = self._switch(self._preferences["motion_enabled"], self._set_motion_enabled)
        self._settings_row(display_group, "动态效果", "专注圆环呼吸与悬浮数字流光；关闭可减少干扰和耗电", self.motion_switch)
        scale_widget = QWidget()
        scale_row = QHBoxLayout(scale_widget)
        scale_row.setContentsMargins(0, 0, 0, 0)
        scale_row.setSpacing(10)
        self.scale_slider = QSlider(Qt.Orientation.Horizontal)
        self.scale_slider.setObjectName("volumeSlider")
        self.scale_slider.setRange(60, 250)
        self.scale_slider.setSingleStep(10)
        self.scale_slider.setValue(self._preferences["floating_scale"])
        self.scale_slider.setMinimumWidth(170)
        self.scale_value = QLabel(f"{self.scale_slider.value()}%")
        self.scale_value.setObjectName("volumeValue")
        self.scale_value.setFixedWidth(44)
        self.scale_slider.valueChanged.connect(self._set_float_scale)
        scale_row.addWidget(self.scale_slider, 1)
        scale_row.addWidget(self.scale_value)
        self._settings_row(display_group, "悬浮数字大小", "", scale_widget)
        cat_scale_widget = QWidget()
        cat_scale_row = QHBoxLayout(cat_scale_widget)
        cat_scale_row.setContentsMargins(0, 0, 0, 0)
        cat_scale_row.setSpacing(10)
        self.cat_scale_slider = QSlider(Qt.Orientation.Horizontal)
        self.cat_scale_slider.setObjectName("volumeSlider")
        self.cat_scale_slider.setRange(100, 500)
        self.cat_scale_slider.setSingleStep(10)
        self.cat_scale_slider.setPageStep(50)
        self.cat_scale_slider.setValue(self._preferences["cat_scale"])
        self.cat_scale_slider.setMinimumWidth(170)
        self.cat_scale_value = QLabel(f"{self.cat_scale_slider.value()}%")
        self.cat_scale_value.setObjectName("volumeValue")
        self.cat_scale_value.setFixedWidth(44)
        self.cat_scale_slider.valueChanged.connect(self._set_cat_scale)
        cat_scale_row.addWidget(self.cat_scale_slider, 1)
        cat_scale_row.addWidget(self.cat_scale_value)
        self._settings_row(display_group, "小猫数字大小", "小猫头顶的剩余时间，100%–500%", cat_scale_widget)
        self.preset_input = QLineEdit(", ".join(str(m) for m in self._preferences["presets"]))
        self.preset_input.setObjectName("presetInput")
        self.preset_input.setPlaceholderText("例如 3, 5, 8, 10")
        self.preset_input.setFixedWidth(200)
        self.preset_input.editingFinished.connect(self._apply_preset_text)
        self._settings_row(display_group, "常用时长", "设置页的快捷按钮，单位分钟，最多 6 个", self.preset_input,
                           last=True)

        # ---- 通用 ----
        general_group = self._settings_group(settings_layout, "通用")
        self.startup_switch = ToggleSwitch()
        self.startup_switch.setObjectName("startupSwitch")
        self.startup_switch.setToolTip("开机启动")
        self.startup_switch.setChecked(self._startup_enabled)
        self.startup_switch.toggled.connect(self._set_startup_enabled)
        self._settings_row(general_group, "开机启动", "登录 Windows 后自动显示小猫", self.startup_switch, last=True)

        # ---- 快捷键 ----
        shortcut_group = self._settings_group(settings_layout, "快捷键（仅在本程序窗口内生效）")
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        shortcuts = (
            ("空格", "开始 / 暂停 / 继续"),
            ("F11", "全屏 / 退出全屏"),
            ("Esc", "退出全屏；计时中暂停"),
            ("R", "从头再来一轮"),
            ("Ctrl+↑ / +", "加 1 分钟"),
            ("Ctrl+↓ / −", "减 30 秒"),
            ("Ctrl + 滚轮", "缩放悬浮数字"),
            ("右键小猫", "快速开始 / 退出"),
        )
        for index, (key, text) in enumerate(shortcuts):
            key_label = QLabel(key)
            key_label.setObjectName("shortcutKey")
            text_label = QLabel(text)
            text_label.setObjectName("shortcutText")
            row, column = divmod(index, 2)
            grid.addWidget(key_label, row, column * 2, Qt.AlignmentFlag.AlignLeft)
            grid.addWidget(text_label, row, column * 2 + 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        shortcut_group.addLayout(grid)
        version_label = QLabel(f"ClassTimer By teacher Ma · 版本 {__version__}")
        version_label.setObjectName("versionLabel")
        version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        settings_layout.addWidget(version_label)
        settings_layout.addStretch(1)

        self.settings_close_button = QPushButton("完成")
        self.settings_close_button.setObjectName("settingsCloseButton")
        self.settings_close_button.setFixedHeight(42)
        self.settings_close_button.clicked.connect(self.settings_dialog.accept)
        self.settings_dialog.finished.connect(lambda _: self._sound_manager.stop())
        dialog_layout.addWidget(self.settings_close_button)

        self.footer_label = QLabel("proudly presented by 马老师")
        self.footer_label.setObjectName("footerLabel")
        self.footer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(self.footer_label)

    def _load_completion_image(self) -> None:
        configured_path = load_finish_image_path()
        if configured_path in {"assets/avatar.png", "assets/tabby_cat_pet.png", ""}:
            configured_path = "assets/pet_anim/idle.png"
        image_path = configured_resource_path(configured_path)
        self.timer_widget.set_completion_image_path(image_path)

    def _apply_theme(self) -> None:
        self.setStyleSheet(build_stylesheet(self._theme))
        self.timer_widget.set_theme(self._theme)
        self._floating_timer.set_theme_name(self._theme.name)
        self.settings_button.setIcon(self._wrench_icon())
        self.theme_button.setIcon(self._theme_icon())
        for switch in self.findChildren(ToggleSwitch):
            switch.set_theme(self._theme)
        if self.isVisible():
            self._tint_title_bar(self)
            if self.settings_dialog.isVisible():
                self._tint_title_bar(self.settings_dialog)
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(34)
        shadow.setOffset(0, 14)
        card_shadow_color = QColor(self._theme.shadow)
        card_shadow_color.setAlpha(92 if self._theme.name == "light" else 138)
        shadow.setColor(card_shadow_color)
        self.card.setGraphicsEffect(shadow)
        # Keep the launcher as a true transparent cutout, never a framed badge.
        self.launcher_frame.setGraphicsEffect(None)

    def _wrench_icon(self) -> QIcon:
        pixmap = QPixmap(24, 24)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor(self._theme.text_secondary), 3.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawLine(QPointF(5.7, 18.3), QPointF(16.2, 7.8))
        painter.drawEllipse(QPointF(4.7, 19.3), 2.2, 2.2)
        painter.drawLine(QPointF(13.2, 3.4), QPointF(13.8, 7.0))
        painter.drawLine(QPointF(13.8, 7.0), QPointF(17.1, 9.1))
        painter.drawLine(QPointF(17.1, 9.1), QPointF(20.4, 7.8))
        painter.drawLine(QPointF(20.4, 7.8), QPointF(21.6, 4.3))
        painter.end()
        return QIcon(pixmap)

    def _theme_icon(self) -> QIcon:
        pixmap = QPixmap(24, 24)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = QColor(self._theme.text_secondary)

        if self._theme.name == LIGHT_THEME.name:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(QRectF(3.5, 3.0, 17.0, 17.0))
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            painter.drawEllipse(QRectF(9.0, 0.5, 15.0, 15.0))
        else:
            pen = QPen(color, 2.0)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(12, 12), 4.5, 4.5)
            for angle in range(0, 360, 45):
                rad = radians(angle)
                painter.drawLine(
                    QPointF(12 + cos(rad) * 7.3, 12 + sin(rad) * 7.3),
                    QPointF(12 + cos(rad) * 10.0, 12 + sin(rad) * 10.0),
                )
        painter.end()
        return QIcon(pixmap)

    def _open_settings(self) -> None:
        screen = self.screen() or QApplication.primaryScreen()
        height = 760
        if screen is not None:
            height = min(height, screen.availableGeometry().height() - 60)
        self.settings_dialog.resize(620, max(420, height))
        self._tint_title_bar(self.settings_dialog)
        self.settings_dialog.exec()

    # ----- settings helpers -------------------------------------------------

    @staticmethod
    def _settings_group(parent_layout: QVBoxLayout, title: str) -> QVBoxLayout:
        title_label = QLabel(title)
        title_label.setObjectName("groupTitle")
        parent_layout.addWidget(title_label)
        frame = QFrame()
        frame.setObjectName("settingsGroup")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(18, 10, 18, 10)
        layout.setSpacing(8)
        parent_layout.addWidget(frame)
        return layout

    @staticmethod
    def _settings_row(group: QVBoxLayout, title: str, subtitle: str, control: QWidget,
                      last: bool = False) -> None:
        row = QHBoxLayout()
        row.setContentsMargins(0, 2, 0, 2)
        row.setSpacing(14)
        text = QVBoxLayout()
        text.setContentsMargins(0, 0, 0, 0)
        text.setSpacing(1)
        title_label = QLabel(title)
        title_label.setObjectName("rowTitle")
        text.addWidget(title_label)
        if subtitle:
            subtitle_label = QLabel(subtitle)
            subtitle_label.setObjectName("rowSubtitle")
            subtitle_label.setWordWrap(True)
            text.addWidget(subtitle_label)
        row.addLayout(text, 1)
        row.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        group.addLayout(row)
        if not last:
            divider = QFrame()
            divider.setObjectName("settingsDivider")
            group.addWidget(divider)

    @staticmethod
    def _switch(checked: bool, handler) -> QCheckBox:
        switch = ToggleSwitch()
        switch.setObjectName("switch")
        switch.setChecked(checked)
        switch.toggled.connect(handler)
        return switch

    def _set_warn_minutes(self, *_args) -> None:
        minutes = self.warn_combo.currentData()
        self._preferences["warn_minutes"] = minutes
        save_preferences(warn_minutes=minutes)
        self._update_timer_display()

    def _set_color_alert(self, enabled: bool) -> None:
        self._preferences["color_alert"] = bool(enabled)
        save_preferences(color_alert=bool(enabled))
        self._update_timer_display()

    def _set_finish_action(self, *_args) -> None:
        action = self.finish_action_combo.currentData()
        self._preferences["finish_action"] = action
        save_preferences(finish_action=action)

    def _set_finish_flash(self, enabled: bool) -> None:
        self._preferences["finish_flash"] = bool(enabled)
        save_preferences(finish_flash=bool(enabled))

    def _set_cat_scale(self, value: int) -> None:
        self.cat_scale_value.setText(f"{value}%")
        self._preferences["cat_scale"] = value
        save_preferences(cat_scale=value)
        if self.cat_bubble.set_scale(value) and self._collapsed:
            self._apply_launcher_size(self._cat_anchor())

    def _set_show_clock(self, enabled: bool) -> None:
        self._preferences["show_clock"] = bool(enabled)
        save_preferences(show_clock=bool(enabled))
        self._update_focus_side()

    def _apply_preset_text(self) -> None:
        presets = parse_presets(self.preset_input.text())
        if not presets:
            presets = self._preferences["presets"]
        self.preset_input.setText(", ".join(str(m) for m in presets))
        if presets == self._preferences["presets"]:
            return
        self._preferences["presets"] = presets
        save_preferences(presets=presets)
        self._rebuild_presets()
        self._update_shortcut_selection()

    def _rebuild_presets(self) -> None:
        for button in list(self.quick_buttons.values()):
            self.shortcut_group.removeButton(button)
            self.preset_row.removeWidget(button)
            button.hide()
            button.deleteLater()
        self.quick_buttons = {}
        for minutes in self._preferences["presets"]:
            button = QPushButton(f"{minutes}分钟")
            button.setCheckable(True)
            button.setFixedHeight(44)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda checked=False, m=minutes: self._set_quick_minutes(m))
            self.shortcut_group.addButton(button)
            self.quick_buttons[minutes] = button
            self.preset_row.addWidget(button, 1)

    # ----- timer modes & stage flow ----------------------------------------

    def _set_timer_mode(self, mode: str, persist: bool = True) -> None:
        if mode not in TIMER_MODE_LABELS:
            mode = "countdown"
        if self._running or self._finished:
            mode = self._timer_mode
        self._timer_mode = mode
        if persist:
            save_preferences(timer_mode=mode)
        for key, button in self.mode_buttons.items():
            button.setChecked(key == mode)
        self._apply_setup_visibility()
        self.timer_widget.set_stopwatch(mode == "stopwatch")
        self.start_button.setText(START_LABELS[mode])
        self._refresh_setup_preview()

    def _apply_setup_visibility(self) -> None:
        if self._focus_mode:
            return
        mode = self._timer_mode
        self.shortcut_widget.setVisible(mode == "countdown")
        self.custom_widget.setVisible(mode == "countdown")
        self.stopwatch_hint.setVisible(mode == "stopwatch")
        self.stage_panel.setVisible(mode == "sequence")

    def _refresh_setup_preview(self) -> None:
        """Show what "开始" will run: the custom time, 00:00, or the flow total."""
        if self._running or self._finished:
            return
        if self._timer_mode == "stopwatch":
            self._total_seconds = 0
            self._remaining_seconds = 0.0
            self._elapsed_seconds = 0.0
        elif self._timer_mode == "sequence":
            self._total_seconds = sum(stage["seconds"] for stage in self._stages)
            self._remaining_seconds = float(self._total_seconds)
        else:
            self._total_seconds = self._seconds_from_inputs()
            self._remaining_seconds = float(self._total_seconds)
        self._update_timer_display()

    def _rebuild_stage_chips(self) -> None:
        while self.stage_chip_row.count():
            item = self.stage_chip_row.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        shown = self._stages[:4]
        for index, stage in enumerate(shown):
            if index:
                arrow = QLabel("→")
                arrow.setObjectName("stageArrow")
                self.stage_chip_row.addWidget(arrow)
            chip = QLabel(f"{stage['name']}  {format_stage_time(stage['seconds'])}")
            chip.setObjectName("stageChip")
            chip.setToolTip(f"第 {index + 1} 环节：{stage['name']}")
            self.stage_chip_row.addWidget(chip)
        if len(self._stages) > len(shown):
            more = QLabel(f"… 等 {len(self._stages)} 个")
            more.setObjectName("stageArrow")
            self.stage_chip_row.addWidget(more)
        self.stage_chip_row.addStretch(1)
        total = sum(stage["seconds"] for stage in self._stages)
        self.stage_summary_label.setText(f"共 {len(self._stages)} 个环节 · 合计 {format_stage_time(total)}")

    def _edit_stages(self) -> None:
        if self._running:
            return
        dialog = StageEditorDialog(self._stages, self)
        dialog.setStyleSheet(build_stylesheet(self._theme))
        self._tint_title_bar(dialog)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._stages = dialog.stages()
            self._preferences["sequence"] = self._stages
            save_preferences(sequence=self._stages)
            self._rebuild_stage_chips()
            self._refresh_setup_preview()
            self._show_hint("分段流程已保存")

    def _has_next_stage(self) -> bool:
        return self._timer_mode == "sequence" and self._stage_index < len(self._stages) - 1

    def _advance_stage(self) -> None:
        """Move to the next stage without drifting: its deadline chains off the previous one."""
        self._stage_index += 1
        stage = self._stages[self._stage_index]
        self._total_seconds = stage["seconds"]
        self._end_time += stage["seconds"]
        self._remaining_seconds = max(0.0, self._end_time - time.monotonic())
        self._warned = False
        self._sound_manager.play_chime()
        self._flash_notice(f"进入第 {self._stage_index + 1} 环节：{stage['name']}")

    def _flash_notice(self, text: str, seconds: float = 5.0) -> None:
        self._notice_text = text
        self._notice_until = time.monotonic() + seconds
        self._update_timer_display()

    def _current_notice(self) -> str:
        if self._notice_text and time.monotonic() < self._notice_until:
            return self._notice_text
        self._notice_text = ""
        return ""

    def _check_warning(self) -> None:
        minutes = self._preferences["warn_minutes"]
        if self._warned or not minutes or self._timer_mode == "stopwatch":
            return
        threshold = minutes * 60
        if self._total_seconds > threshold + 5 and 0 < self._remaining_seconds <= threshold:
            self._warned = True
            # Silent by request: only the on-screen notice, no reminder chime.
            self._flash_notice(f"还剩 {minutes} 分钟")

    def _alert_level(self) -> str:
        if self._finished:
            return "done"
        if (not self._preferences["color_alert"] or self._timer_mode == "stopwatch"
                or not (self._running or self._paused)):
            return "normal"
        remaining = self._remaining_seconds
        if remaining <= 10:
            return "urgent"
        minutes = self._preferences["warn_minutes"]
        threshold = minutes * 60 if minutes else min(60.0, self._total_seconds * 0.2)
        if self._total_seconds > threshold and remaining <= threshold:
            return "warn"
        return "normal"

    # ----- tray & quick start ----------------------------------------------

    def _setup_tray(self) -> None:
        self._tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self._tray = QSystemTrayIcon(QIcon(resource_path("assets/app_icon.ico")), self)
        self._tray.setToolTip("ClassTimer · 做题倒计时")
        self._tray_menu = QMenu()
        self._tray_menu.aboutToShow.connect(lambda: self._populate_quick_menu(self._tray_menu))
        self._tray.setContextMenu(self._tray_menu)
        self._tray.activated.connect(self._tray_activated)
        self._tray.show()

    def _tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            if self._collapsed:
                self._expand_from_cat()
                return
            if self._launcher_mode:
                self._show_setup_mode()
            self.activate_from_secondary_instance()

    def _populate_quick_menu(self, menu: QMenu) -> None:
        menu.clear()
        if self._collapsed:
            menu.addAction("切换到专注", lambda: self._expand_from_cat("ring"))
            menu.addAction("切换到悬浮", lambda: self._expand_from_cat("floating"))
            menu.addSeparator()
        if (self._running or self._finished) and (self._collapsed or not self._launcher_mode):
            if not self._finished:
                menu.addAction("继续" if self._paused else "暂停", self._toggle_pause)
            if self._timer_mode != "stopwatch":
                if not self._finished:
                    menu.addAction("减 1 分钟", lambda: self._add_time(-60))
                    menu.addAction("减 10 秒", lambda: self._add_time(-10))
                    menu.addAction("加 10 秒", lambda: self._add_time(10))
                menu.addAction("再给 1 分钟" if self._finished else "加 1 分钟", lambda: self._add_time(60))
            if not self._finished and not self._collapsed:
                menu.addAction("切换到小猫", self._collapse_to_cat)
            menu.addAction("从头再来", self._restart)
            menu.addAction("结束计时", self.reset_to_avatar_mode)
        else:
            menu.addAction("打开设置页", self._show_setup_mode)
            quick = menu.addMenu("快速开始")
            for minutes in self._preferences["presets"]:
                quick.addAction(f"倒计时 {minutes} 分钟", lambda m=minutes: self._quick_start("countdown", m))
            quick.addSeparator()
            quick.addAction("正计时", lambda: self._quick_start("stopwatch"))
            quick.addAction(f"分段流程（{len(self._stages)} 个环节）", lambda: self._quick_start("sequence"))
        menu.addSeparator()
        menu.addAction("退出程序", self.quit_app_completely)

    def _quick_start(self, mode: str, minutes: int | None = None) -> None:
        if self._running:
            return
        if self._launcher_mode:
            self._show_setup_mode()
        if self._finished:
            return
        self._set_timer_mode(mode)
        if minutes:
            self._sync_inputs_from_seconds(minutes * 60)
            self._sync_total_from_inputs()
        self._start()

    def _set_volume(self, value: int) -> None:
        self._volume_percent = value
        self.volume_value.setText(f"{value}%")
        self._sound_manager.set_volume_percent(value)
        save_volume_percent(value)

    def _preview_sound(self) -> None:
        self._sound_manager.play_finish_sound()

    def _set_float_scale(self, value: int) -> None:
        self.scale_value.setText(f"{value}%")
        self._floating_timer.set_scale(value)

    def _sync_scale_slider(self, value: int) -> None:
        self.scale_slider.blockSignals(True)
        self.scale_slider.setValue(value)
        self.scale_slider.blockSignals(False)
        self.scale_value.setText(f"{value}%")

    def _set_motion_enabled(self, enabled: bool) -> None:
        self.timer_widget.set_motion_enabled(enabled)
        self._floating_timer.set_motion_enabled(enabled)
        save_preferences(motion_enabled=enabled)

    def _rebuild_recent(self) -> None:
        while self.recent_layout.count():
            item = self.recent_layout.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        recent = self._preferences["recent_timers"]
        label = QLabel("最近使用" if recent else "空格开始  ·  倒计时中随时加时  ·  F11 全屏")
        label.setObjectName("recentLabel")
        self.recent_layout.addWidget(label)
        for item in recent[:3]:
            seconds, name = item["seconds"], item["name"]
            label = f"{seconds // 60:02d}:{seconds % 60:02d}"
            button = QPushButton(label + (f" · {name[:5]}" if name else ""))
            button.setObjectName("recentButton")
            button.setToolTip(f"{name or '倒计时'} · 点击载入 {label}")
            button.clicked.connect(lambda checked=False, s=seconds, n=name: self._load_recent(s, n))
            self.recent_layout.addWidget(button)
        self.recent_layout.addStretch(1)

    def _load_recent(self, seconds: int, name: str) -> None:
        if self._running:
            return
        self.task_input.setText(name)
        self._sync_inputs_from_seconds(seconds)
        self._sync_total_from_inputs()

    def _remember_session(self) -> None:
        name = self.task_input.text().strip()
        item = {"seconds": self._initial_seconds, "name": name}
        recent = [item] + [old for old in self._preferences["recent_timers"] if old != item]
        self._preferences["recent_timers"] = recent[:4]
        if not save_preferences(last_seconds=self._initial_seconds, task_name=name,
                                display_mode=self._display_mode, recent_timers=recent[:4]):
            self._show_hint("设置暂时无法保存，本次倒计时仍可正常使用")
        self._rebuild_recent()

    def _add_time(self, seconds: int) -> None:
        if self._timer_mode == "stopwatch":
            return
        if self._finished:
            if seconds > 0:
                self._continue_after_finish(seconds)
            return
        if not self._running:
            return
        now = time.monotonic()
        remaining = self._remaining_seconds if self._paused else max(0.0, self._end_time - now)
        if remaining <= 0:
            self._finish()
            return
        updated = max(1.0, min(59999.0, remaining + seconds))
        delta = updated - remaining
        self._total_seconds = max(1, self._total_seconds + delta)
        self._remaining_seconds = updated
        self._end_time = now + updated
        self._update_timer_display()

    def _continue_after_finish(self, seconds: int) -> None:
        """"再给 1 分钟": leave the time-up screen and keep counting down."""
        self._finish_generation += 1
        self._sound_manager.stop()
        self._leave_finished_state()
        self._total_seconds = seconds
        self._remaining_seconds = float(seconds)
        self._warned = True
        self._begin_running()

    def _leave_finished_state(self) -> None:
        self._finished = False
        self._overtime_seconds = None
        self.timer_widget.set_completion_mode(False)
        self._floating_timer.set_finished(False)

    def _restart(self) -> None:
        if not (self._running or self._finished):
            return
        self._finish_generation += 1
        self._sound_manager.stop()
        self._leave_finished_state()
        if self._timer_mode == "sequence":
            self._stage_index = 0
            self._run_seconds = self._stages[0]["seconds"]
        self._total_seconds = self._run_seconds
        self._remaining_seconds = float(self._run_seconds)
        self._elapsed_seconds = 0.0
        self._warned = False
        self._started_wall = time.strftime("%H:%M")
        self.timer_widget.play_intro()
        self._begin_running()

    def _switch_to_floating(self) -> None:
        if not (self._running or self._finished) or self._floating_mode:
            return
        self._set_display_mode("floating")
        if self.isFullScreen():
            self._set_fullscreen(False)
        self._enter_floating_mode()
        self._update_buttons()

    def _close_floating(self) -> None:
        if not self._is_quitting:
            self.reset_to_avatar_mode()

    def _toggle_fullscreen(self) -> None:
        if self._launcher_mode:
            return
        self._set_fullscreen(not self.isFullScreen())

    def _set_fullscreen(self, enabled: bool) -> None:
        if self._fullscreen_transition:
            return
        self._fullscreen_transition = True
        try:
            if enabled:
                self._fullscreen_geometry = self.normalGeometry() if self.isMaximized() else self.geometry()
                self._fullscreen_flags = self.windowFlags()
                self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
                self.root.setProperty("fullscreen", True)
                self.card.setProperty("fullscreen", True)
                self.root.layout().setContentsMargins(0, 0, 0, 0)
                screen = self.screen() or QApplication.primaryScreen()
                if screen:
                    # availableGeometry excludes the taskbar; geometry does not.
                    self.setGeometry(screen.geometry())
                self.showFullScreen()
                self.raise_()
                self.activateWindow()
                if QApplication.platformName() == "windows":
                    self._shell_fullscreen_marked = mark_fullscreen(int(self.winId()), True)
                self.focus_fullscreen_button.setText("退出全屏")
            else:
                if QApplication.platformName() == "windows":
                    mark_fullscreen(int(self.winId()), False)
                self._shell_fullscreen_marked = False
                self.root.setProperty("fullscreen", False)
                self.card.setProperty("fullscreen", False)
                self.root.layout().setContentsMargins(10, 10, 10, 10)
                # Restore explicitly, not a saved flag set that might already
                # contain FramelessWindowHint from a previous transition.
                self.setWindowFlags(self._normal_window_flags())
                self.showNormal()
                if self._fullscreen_geometry is not None:
                    self.setGeometry(self._fullscreen_geometry)
                self.focus_fullscreen_button.setText("全屏")
            self._refresh_widget_style(self.root)
            self._refresh_widget_style(self.card)
            self.window_size_button.setText("窗口化" if enabled else "全屏")
            if self.card.graphicsEffect():
                self.card.graphicsEffect().setEnabled(not enabled)
        finally:
            self._fullscreen_transition = False

    def _maximize_as_fullscreen(self) -> None:
        if self._focus_mode and self.isMaximized() and not self.isFullScreen():
            self._set_fullscreen(True)

    def _toggle_theme(self) -> None:
        self._theme = DARK_THEME if self._theme.name == LIGHT_THEME.name else LIGHT_THEME
        save_theme_name(self._theme.name)
        self._apply_theme()

    def _refresh_widget_style(self, widget: QWidget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()

    def _set_startup_enabled(self, enabled: bool) -> None:
        try:
            set_registry_startup_enabled(enabled)
        except OSError as exc:
            self.startup_switch.blockSignals(True)
            self.startup_switch.setChecked(self._startup_enabled)
            self.startup_switch.blockSignals(False)
            self._show_hint(f"开机启动设置失败：{exc}")
            return

        self._startup_enabled = bool(enabled)
        self._show_hint("已开启开机启动" if enabled else "已关闭开机启动")

    def _set_finish_sound_mode(self, *_args) -> None:
        mode = self.sound_mode_combo.currentData()
        if mode not in SOUND_LABELS:
            mode = "teacher"
        self._finish_sound_mode = mode
        save_finish_sound_mode(mode)
        self._sound_manager.stop()
        self._show_hint(f"结束提示音已切换为：{SOUND_LABELS[mode]}")

    def _set_launcher_chrome(self, enabled: bool) -> None:
        if enabled and self.isMinimized():
            self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        flags = self._normal_window_flags()
        if enabled:
            flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                     | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowFlags(flags)
        if enabled:
            self.showNormal()
        else:
            self.show()

    @staticmethod
    def _normal_window_flags():
        return (Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint
                | Qt.WindowType.WindowTitleHint | Qt.WindowType.WindowSystemMenuHint
                | Qt.WindowType.WindowMinMaxButtonsHint | Qt.WindowType.WindowCloseButtonHint)

    def show_avatar_mode(self, initial: bool = False) -> None:
        self._enter_launcher_mode(initial=initial)

    def _enter_launcher_mode(self, initial: bool = False) -> None:
        if self.isFullScreen():
            self._set_fullscreen(False)
        self._floating_timer.hide()
        self._floating_mode = False
        self._tick_timer.stop()
        self._clock_timer.stop()
        self._hide_focus_timer.stop()
        self._hint_timer.stop()
        self._sound_manager.stop()
        self.timer_widget.set_flash_enabled(False)
        self._leave_finished_state()
        self.timer_widget.set_countdown_mode(False)
        self._running = False
        self._paused = False
        self._focus_mode = False
        del initial
        self._collapsed = False
        self._time_up_overlay.stop()
        self._show_launcher_ui()

    # ----- cat launcher, collapsed timer & time-up flash -----------------------

    def _launcher_size(self) -> tuple[int, int]:
        if not self._collapsed:
            return LAUNCHER_WIDTH, LAUNCHER_HEIGHT
        bubble = self.cat_bubble.sizeHint()
        return max(LAUNCHER_WIDTH, bubble.width()), LAUNCHER_HEIGHT + bubble.height() + BUBBLE_GAP

    def _cat_anchor(self) -> QPoint:
        """Bottom-centre of the cat: stays put while the bubble above it changes size."""
        # pos() is what move() sets, so anchor → move → anchor round-trips exactly.
        return QPoint(self.x() + self.width() // 2, self.y() + self.height())

    def _apply_launcher_size(self, anchor: QPoint | None = None) -> None:
        width, height = self._launcher_size()
        self.launcher_frame.setFixedSize(width, height)
        self.setMinimumSize(width, height)
        self.setMaximumSize(width, height)
        self.resize(width, height)
        if anchor is None:
            return
        x, y = anchor.x() - width // 2, anchor.y() - height
        screen = QApplication.screenAt(QPoint(anchor.x(), anchor.y() - 20)) or self.screen() \
            or QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            x = max(area.left(), min(x, area.right() - width + 1))
            y = max(area.top(), min(y, area.bottom() - height + 1))
        self.move(x, y)

    def _show_launcher_ui(self, anchor: QPoint | None = None) -> None:
        """Show the cat. With an anchor the cat stays exactly where it was."""
        self.cat_bubble.setVisible(self._collapsed)
        self._launcher_mode = True
        self.root.setProperty("launcherMode", True)
        self._refresh_widget_style(self.root)
        self.focus_controls.hide()
        self.card.hide()
        self.launcher_frame.show()
        self.root.layout().setContentsMargins(0, 0, 0, 0)
        self._apply_launcher_size(anchor)
        self._set_launcher_chrome(True)
        if anchor is None:
            self.center_on_screen()

    def _leave_launcher_ui(self, show: bool = True) -> None:
        """Back from the cat to the card window (setup / ring)."""
        self._collapsed = False
        self.cat_bubble.hide()
        self._launcher_mode = False
        self.root.setProperty("launcherMode", False)
        self._refresh_widget_style(self.root)
        self.launcher_frame.hide()
        self.card.show()
        self.root.layout().setContentsMargins(10, 10, 10, 10)
        self.setMinimumSize(740, 680)
        self.setMaximumSize(16777215, 16777215)
        if show:
            self._set_launcher_chrome(False)
        else:
            self.setWindowFlags(self._normal_window_flags())

    def _collapse_to_cat(self) -> None:
        if not self._running or self._finished or self._collapsed:
            return
        self._collapse_return = "floating" if self._floating_mode else "ring"
        self._set_display_mode("cat")
        if self.isFullScreen():
            self._set_fullscreen(False)
        self._floating_timer.hide()
        self._floating_mode = False
        if self._focus_mode:
            self._exit_focus_mode()
        self._collapsed = True
        # Size the bubble for the current time before the cat appears.
        self._update_cat_bubble(self._display_seconds(), refit=False)
        self._show_launcher_ui()
        self._update_timer_display()

    def _expand_from_cat(self, target: str | None = None) -> None:
        """Leave 小猫 for 专注 ("ring") or 悬浮 ("floating"); default: the previous form."""
        if not self._collapsed:
            return
        target = target if target in ("ring", "floating") else self._collapse_return
        self._set_display_mode(target)
        if target == "floating":
            self._leave_launcher_ui(show=False)
            self._enter_floating_mode()
        else:
            self._leave_launcher_ui()
            self._enter_focus_mode()
            self.raise_()
            self.activateWindow()
        self._update_timer_display()
        self._update_buttons()

    def _on_cat_clicked(self) -> None:
        if self._collapsed:
            self._expand_from_cat()
        else:
            self._show_setup_mode()

    def _update_cat_bubble(self, value: float, refit: bool = True) -> None:
        if not self._collapsed:
            return
        text = format_clock(value, self._timer_mode == "stopwatch")
        live = value if self._preferences["motion_enabled"] and self._timer_mode != "stopwatch" else None
        resized = self.cat_bubble.set_state(text, self._alert_level(), self._paused, live)
        if resized and refit and self._launcher_mode:
            # e.g. the pause mark appeared: refit the window around the same cat position.
            self._apply_launcher_size(self._cat_anchor())

    def _flash_screen(self):
        if self._floating_mode and self._floating_timer.isVisible():
            return self._floating_timer.screen()
        return self.screen() or QApplication.primaryScreen()

    def _on_time_up_flash_done(self) -> None:
        self._show_finished_pet_if_current(self._flash_generation)

    def _restore_setup_geometry(self) -> None:
        if self._normal_geometry is not None:
            self.setGeometry(self._normal_geometry)
        else:
            self.resize(840, 780)
            self.center_on_screen()
        screen = self.screen() or QApplication.primaryScreen()
        if screen:
            available = screen.availableGeometry()
            self.resize(min(self.width(), available.width() - 24),
                        min(self.height(), available.height() - 48))
            self.move(max(available.left(), min(self.x(), available.right() - self.width())),
                      max(available.top() + 30, min(self.y(), available.bottom() - self.height())))

    def _show_setup_mode(self) -> None:
        if self._collapsed:
            self._expand_from_cat()
            return
        self._time_up_overlay.stop()
        self._sound_manager.stop()
        if self._finished:
            self._tick_timer.stop()
        self.timer_widget.set_completion_mode(False)
        self._floating_timer.set_finished(False)
        self._floating_timer.hide()
        self._floating_mode = False
        self._launcher_mode = False
        self.root.setProperty("launcherMode", False)
        self._refresh_widget_style(self.root)
        self.launcher_frame.hide()
        self.card.show()
        self.root.layout().setContentsMargins(10, 10, 10, 10)
        self.setMinimumSize(740, 680)
        self.setMaximumSize(16777215, 16777215)
        self._set_launcher_chrome(False)
        self._restore_setup_geometry()
        self._exit_focus_mode()
        if self._finished:
            self._finished = False
            self._overtime_seconds = None
            if self._timer_mode == "countdown":
                self._sync_inputs_from_seconds(self._initial_seconds)
        self.timer_widget.set_countdown_mode(False)
        self._refresh_setup_preview()
        self._update_shortcut_selection()
        self._update_buttons()

    def reset_to_avatar_mode(self) -> None:
        self._finish_generation += 1
        self._tick_timer.stop()
        self._hide_focus_timer.stop()
        self._hint_timer.stop()
        self._sound_manager.stop()
        self.timer_widget.set_flash_enabled(False)
        self.timer_widget.set_completion_mode(False)
        self._floating_timer.hide()
        self._floating_mode = False
        self._running = False
        self._paused = False
        self._finished = False
        if self._focus_mode:
            self._exit_focus_mode()
        self._overtime_seconds = None
        self._floating_timer.set_finished(False)
        if self._timer_mode == "countdown":
            seconds = self._initial_seconds if self._initial_seconds > 0 else DEFAULT_SECONDS
            self._sync_inputs_from_seconds(seconds)
        self._stage_index = 0
        self._refresh_setup_preview()
        self._update_buttons()
        self.show_avatar_mode(initial=True)

    def _restore_to_launcher(self) -> None:
        self.reset_to_avatar_mode()

    def _set_quick_minutes(self, minutes: int) -> None:
        if self._running:
            return
        seconds = minutes * 60
        self._total_seconds = seconds
        self._remaining_seconds = float(seconds)
        self._sync_inputs_from_seconds(seconds)
        self._update_shortcut_selection()
        self._update_timer_display()

    def _set_display_mode(self, mode: str) -> None:
        if mode not in DISPLAY_MODE_LABELS:
            mode = "ring"
        self._display_mode = mode
        save_preferences(display_mode=mode)
        for key, button in self.display_mode_buttons.items():
            button.setChecked(key == mode)

    def _sync_inputs_from_seconds(self, seconds: int) -> None:
        minutes, seconds = divmod(max(0, int(seconds)), 60)
        self.minute_input.set_value(min(minutes, 999))
        self.second_input.set_value(seconds)

    def _seconds_from_inputs(self) -> int:
        return self.minute_input.value() * 60 + self.second_input.value()

    def _commit_time_inputs(self) -> None:
        if self._running:
            return
        total = self.minute_input.raw_value() * 60 + self.second_input.raw_value()
        total = max(0, min(999 * 60 + 59, total))
        self._sync_inputs_from_seconds(total)
        self._sync_total_from_inputs()

    def _commit_minutes(self, raw_minutes: int) -> None:
        if self._running:
            return
        minutes = max(0, min(999, int(raw_minutes)))
        total = minutes * 60 + max(0, min(59, self.second_input.value()))
        self._sync_inputs_from_seconds(total)
        self._sync_total_from_inputs()

    def _commit_seconds(self, raw_seconds: int) -> None:
        if self._running:
            return
        total = self.minute_input.value() * 60 + max(0, int(raw_seconds))
        total = max(0, min(999 * 60 + 59, total))
        self._sync_inputs_from_seconds(total)
        self._sync_total_from_inputs()

    def _step_minutes(self, steps: int) -> None:
        if self._running:
            return
        total_minutes = max(0, min(999, self.minute_input.value() + steps))
        self.minute_input.set_value(total_minutes)
        self._sync_total_from_inputs()

    def _step_seconds(self, steps: int) -> None:
        if self._running:
            return
        total = self._seconds_from_inputs() + steps
        total = max(0, min(999 * 60 + 59, total))
        self._sync_inputs_from_seconds(total)
        self._sync_total_from_inputs()

    def _sync_total_from_inputs(self) -> None:
        self._total_seconds = self._seconds_from_inputs()
        self._remaining_seconds = float(self._total_seconds)
        self._update_shortcut_selection()
        self._update_timer_display()

    def _clear_shortcut_selection(self) -> None:
        self.shortcut_group.setExclusive(False)
        for button in self.shortcut_group.buttons():
            button.setChecked(False)
        self.shortcut_group.setExclusive(True)

    def _update_shortcut_selection(self) -> None:
        total = int(self._total_seconds)
        minutes, seconds = divmod(total, 60)
        matched_button = self.quick_buttons.get(minutes) if seconds == 0 else None
        self.shortcut_group.setExclusive(False)
        for button in self.shortcut_group.buttons():
            button.setChecked(button is matched_button)
        self.shortcut_group.setExclusive(True)

    def _start(self) -> None:
        if self._running and self._paused:
            self._resume()
            return
        if self._running:
            return

        setup_was_fullscreen = self.isFullScreen()
        if setup_was_fullscreen:
            self._set_fullscreen(False)

        self._sound_manager.stop()
        self._finish_generation += 1
        self._tick_timer.stop()
        self._leave_finished_state()
        mode = self._timer_mode
        if mode == "sequence":
            self._stage_index = 0
            total = self._stages[0]["seconds"]
        elif mode == "stopwatch":
            total = 0
        else:
            self._commit_time_inputs()
            total = self._seconds_from_inputs()
            if total <= 0:
                total = FALLBACK_SECONDS
                self._show_hint("时间不能为 0，已自动设置为 5 分钟")
                self._sync_inputs_from_seconds(total)
            self._initial_seconds = total

        self._total_seconds = total
        self._run_seconds = total
        self._remaining_seconds = float(total)
        self._elapsed_seconds = 0.0
        self._warned = False
        self._notice_text = ""
        self._started_wall = time.strftime("%H:%M")
        self.timer_widget.play_intro()
        self.timer_widget.set_flash_enabled(False)
        if mode == "countdown":
            self._remember_session()
        else:
            save_preferences(timer_mode=mode, display_mode=self._display_mode,
                             task_name=self.task_input.text().strip())
        if not self.isFullScreen() and not self._focus_mode and not self._launcher_mode:
            self._normal_geometry = self.geometry()
        self.start_countdown_mode()
        if setup_was_fullscreen and self._focus_mode:
            self._set_fullscreen(True)

    def start_countdown_mode(self) -> None:
        if self._display_mode == "cat":
            # Straight into 小猫 form: only the cat and its remaining-time bubble.
            self._begin_running()
            self._collapse_to_cat()
            return
        if self._display_mode == "floating":
            self._enter_floating_mode()
        else:
            self._enter_focus_mode()
        self._begin_running()

    def _enter_floating_mode(self) -> None:
        self._focus_mode = False
        self._floating_mode = True
        self._launcher_mode = False
        self.timer_widget.set_countdown_mode(False)
        self._clock_timer.stop()
        self._floating_timer.set_theme_name(self._theme.name)
        self._floating_timer.set_task_name(self.task_input.text().strip())
        self._floating_timer.set_paused(self._paused)
        self._sync_floating()
        self.hide()
        self._floating_timer.show_at_top_center()

    def _restore_floating_to_ring(self) -> None:
        if not self._floating_mode:
            return
        self._set_display_mode("ring")
        self._floating_timer.hide()
        self._floating_mode = False
        self.showNormal()
        self._enter_focus_mode()
        self._update_timer_display()
        self.raise_()
        self.activateWindow()

    def _begin_running(self) -> None:
        self._running = True
        self._paused = False
        now = time.monotonic()
        if self._timer_mode == "stopwatch":
            self._stopwatch_origin = now - self._elapsed_seconds
        else:
            self._end_time = now + self._remaining_seconds
        self._tick_timer.start()
        self._update_buttons()
        self._update_timer_display()

    def _toggle_pause(self) -> None:
        if self._finished:
            return
        if not self._running and self._paused:
            self._resume()
            return
        if not self._running:
            return
        if self._paused:
            self._resume()
        else:
            self._pause()

    def _pause(self) -> None:
        now = time.monotonic()
        if self._timer_mode == "stopwatch":
            self._elapsed_seconds = min(MAX_STOPWATCH_SECONDS, now - self._stopwatch_origin)
        else:
            self._remaining_seconds = max(0.0, self._end_time - now)
            if self._remaining_seconds <= 0:
                if not self._has_next_stage():
                    self._finish()
                    return
                self._advance_stage()
        self._paused = True
        self._tick_timer.stop()
        self._show_focus_controls()
        self._update_buttons()
        self._update_timer_display()

    def _resume(self) -> None:
        if self._timer_mode != "stopwatch" and self._remaining_seconds <= 0:
            return
        self._running = True
        self._paused = False
        now = time.monotonic()
        if self._timer_mode == "stopwatch":
            self._stopwatch_origin = now - self._elapsed_seconds
        else:
            self._end_time = now + self._remaining_seconds
        self._tick_timer.start()
        self._hide_focus_controls_if_allowed()
        self._update_buttons()
        self._update_timer_display()

    def _reset(self) -> None:
        self._finish_generation += 1
        self._time_up_overlay.stop()
        if self._collapsed or self._launcher_mode:
            self._leave_launcher_ui()
        if self.isFullScreen():
            self._set_fullscreen(False)
        if self._floating_mode:
            self._floating_timer.hide()
            self._floating_mode = False
            self.showNormal()
        self._tick_timer.stop()
        self._sound_manager.stop()
        self.timer_widget.set_flash_enabled(False)
        self._leave_finished_state()
        self._running = False
        self._paused = False
        self._stage_index = 0
        if self._timer_mode == "countdown":
            self._sync_inputs_from_seconds(self._initial_seconds or FALLBACK_SECONDS)
        self._exit_focus_mode()
        self._restore_setup_geometry()
        self._refresh_setup_preview()
        self._update_shortcut_selection()
        self._update_buttons()

    def _tick(self) -> None:
        now = time.monotonic()
        if self._finished:
            if self._overtime_seconds is not None:
                self._overtime_seconds = min(MAX_OVERTIME_SECONDS, now - self._end_time)
                if self._overtime_seconds >= MAX_OVERTIME_SECONDS:
                    self._tick_timer.stop()
                self._update_timer_display()
            return
        if not self._running or self._paused:
            return
        if self._timer_mode == "stopwatch":
            self._elapsed_seconds = min(MAX_STOPWATCH_SECONDS, now - self._stopwatch_origin)
            self._update_timer_display()
            if self._elapsed_seconds >= MAX_STOPWATCH_SECONDS:
                self._pause()
            return
        self._remaining_seconds = max(0.0, self._end_time - now)
        if self._remaining_seconds <= 0 and self._has_next_stage():
            self._advance_stage()
            return
        self._check_warning()
        self._update_timer_display()
        if self._remaining_seconds <= 0:
            self._finish()

    def _finish(self) -> None:
        if self._finished:
            return
        self._tick_timer.stop()
        self._running = False
        self._paused = False
        self._finished = True
        self._sound_manager.stop()
        self._remaining_seconds = 0.0
        stay = self._preferences["finish_action"] == "overtime" and not self._collapsed
        # Overtime counts from the real deadline, so a late tick does not lose seconds.
        self._overtime_seconds = max(0.0, time.monotonic() - self._end_time) if stay else None
        self.timer_widget.set_completion_mode(True)
        self.timer_widget.set_overtime(self._overtime_seconds)
        self._notice_text = ""
        if self._floating_mode and not stay:
            self._floating_timer.hide()
        self._update_timer_display()
        self._update_buttons()
        self._show_focus_controls(keep_visible=True)
        self.timer_widget.set_flash_enabled(False)
        self._finish_generation += 1
        finish_generation = self._finish_generation
        QTimer.singleShot(300, lambda: self._play_finish_voice_if_current(finish_generation))
        if stay:
            self._tick_timer.start()
        elif self._preferences["finish_flash"]:
            self._flash_generation = finish_generation
            self._time_up_overlay.flash(self._flash_screen(), self._preferences["motion_enabled"])
        else:
            QTimer.singleShot(950, lambda: self._show_finished_pet_if_current(finish_generation))

    def _show_finished_pet_if_current(self, finish_generation: int) -> None:
        if not self._finished or finish_generation != self._finish_generation:
            return
        self._tick_timer.stop()
        self._clock_timer.stop()
        self._time_up_overlay.stop()
        if self.isFullScreen():
            self._set_fullscreen(False)
        self._floating_timer.hide()
        self._focus_mode = False
        self._floating_mode = False
        # Time is up: the cat goes back to the top-right corner.
        self._collapsed = False
        self._show_launcher_ui()

    def _play_finish_voice_if_current(self, finish_generation: int) -> None:
        if (
            self._finished
            and (self._focus_mode or self._floating_mode or self._collapsed)
            and finish_generation == self._finish_generation
        ):
            self._sound_manager.play_finish_sound()

    def _display_seconds(self) -> float:
        return self._elapsed_seconds if self._timer_mode == "stopwatch" else self._remaining_seconds

    def _stage_label(self) -> str:
        if self._timer_mode != "sequence" or not self._stages:
            return ""
        index = min(self._stage_index, len(self._stages) - 1)
        return f"{index + 1}/{len(self._stages)} · {self._stages[index]['name']}"

    def _session_text(self) -> str:
        task = self.task_input.text().strip()
        notice = self._current_notice()
        mode = self._timer_mode
        if self._finished:
            state = "时间到"
            if self._overtime_seconds is not None:
                state += f" · 超时 +{format_clock(self._overtime_seconds, True)}"
        elif notice:
            state = notice
        elif self._has_next_stage():
            upcoming = self._stages[self._stage_index + 1]
            state = f"下一环节：{upcoming['name']}"
        elif mode == "sequence":
            state = "最后一个环节"
        elif self._running and self._remaining_seconds <= 10:
            state = "最后 10 秒"
        else:
            # Nothing special to report: the ring itself shows "已暂停" / "正计时".
            state = ""
        if mode == "sequence":
            name = f"{task} · {self._stage_label()}" if task else f"环节 {self._stage_label()}"
        else:
            name = task or DEFAULT_HEADLINE
        return f"{name}   ·   {state}" if state else name

    def _update_timer_display(self) -> None:
        value = self._display_seconds()
        self.timer_widget.set_time(value, self._total_seconds)
        level = self._alert_level()
        self.timer_widget.set_level("normal" if level == "done" else level)
        if self._timer_mode == "sequence" and self._stages:
            self.timer_widget.set_caption(self._stages[min(self._stage_index, len(self._stages) - 1)]["name"])
            self.timer_widget.set_stages(len(self._stages), self._stage_index)
        else:
            self.timer_widget.set_caption("正计时" if self._timer_mode == "stopwatch" else "")
            self.timer_widget.set_stages(0, 0)
        if self._finished:
            self.timer_widget.set_overtime(self._overtime_seconds)
        self._set_session_text(self._session_text())
        if self.session_label.property("level") != level:
            self.session_label.setProperty("level", level)
            self._refresh_widget_style(self.session_label)
        if self._floating_mode:
            self._sync_floating()
        self._update_cat_bubble(value)
        self._update_tray_tip(value)

    def _set_session_text(self, text: str) -> None:
        self._session_full_text = text
        width = self.session_label.width() - 24
        if width > 40:
            text = self.session_label.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, width)
        self.session_label.setText(text)
        self.session_label.setToolTip(self._session_full_text)

    def _sync_floating(self) -> None:
        floating = self._floating_timer
        stopwatch = self._timer_mode == "stopwatch"
        floating.set_count_up(stopwatch)
        floating.set_time(self._display_seconds())
        floating.set_level(self._alert_level())
        total = max(1, self._total_seconds)
        floating.set_progress(None if stopwatch else self._remaining_seconds / total)
        notice = self._current_notice()
        paused = "已暂停" if self._paused and not self._finished else ""
        floating.set_label(notice or paused or self._stage_label() or self.task_input.text().strip())
        floating.set_finished(self._finished, self._overtime_seconds)

    def _update_tray_tip(self, value: float) -> None:
        tray = getattr(self, "_tray", None)
        if tray is None:
            return
        if self._finished:
            tip = "ClassTimer · 时间到"
        elif self._running:
            prefix = "已用" if self._timer_mode == "stopwatch" else "剩余"
            state = "（已暂停）" if self._paused else ""
            tip = f"ClassTimer · {prefix} {format_clock(value, self._timer_mode == 'stopwatch')}{state}"
        else:
            tip = "ClassTimer · 做题倒计时"
        if tip != self._last_tray_tip:
            self._last_tray_tip = tip
            tray.setToolTip(tip)

    def _on_clock_tick(self) -> None:
        if self._notice_text and not self._current_notice():
            self._update_timer_display()
        self._update_focus_side()

    def _update_focus_side(self) -> None:
        if not self._focus_mode:
            return
        show = self._preferences["show_clock"]
        self.clock_label.setText(f"现在 {time.strftime('%H:%M')}" if show else "")
        text = ""
        if show and self._running and not self._paused and self._timer_mode != "stopwatch":
            later = sum(stage["seconds"] for stage in self._stages[self._stage_index + 1:]) \
                if self._timer_mode == "sequence" else 0
            end = time.localtime(time.time() + self._remaining_seconds + later)
            text = f"预计 {time.strftime('%H:%M', end)} 结束"
        elif show and self._timer_mode == "stopwatch" and self._started_wall and not self._finished:
            text = f"开始于 {self._started_wall}"
        self.end_label.setText(text)

    def _update_buttons(self) -> None:
        pause_text = "继续" if self._paused else "暂停"
        self.pause_button.setText(pause_text)
        self.focus_pause_button.setText(pause_text)
        self._floating_timer.set_paused(self._paused)
        self.timer_widget.set_paused(self._paused)
        pause_enabled = self._running or self._paused
        self.pause_button.setEnabled(pause_enabled and not self._finished)
        self.focus_pause_button.setEnabled(pause_enabled and not self._finished)
        self.start_button.setEnabled(not self._running)
        self.focus_pause_button.setVisible(not self._finished)
        countdown = self._timer_mode != "stopwatch"
        self.focus_add_button.setVisible(countdown)
        self.focus_minus1_button.setVisible(countdown and not self._finished)
        self.focus_minus10_button.setVisible(countdown and not self._finished)
        self.focus_plus10_button.setVisible(countdown and not self._finished)
        self.focus_cat_button.setVisible(not self._finished)
        self.focus_add_button.setText("再给1分" if self._finished else "+1分")
        self.focus_reset_button.setText("再来一轮" if self._finished else "重来")
        self.focus_reset_button.setVisible(True)
        self.focus_restore_button.setVisible(True)
        self.header_restore_button.setVisible(False)
        self.mode_segment.setEnabled(not self._running)
        self._update_focus_side()

    def _resize_for_focus_mode(self) -> None:
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            self.resize(720, 720)
            return

        available = screen.availableGeometry()
        target_side = int(sqrt(available.width() * available.height() / 3.6))
        max_side = max(560, min(840, available.width() - 100, available.height() - 100))
        min_side = min(660, max_side)
        target_side = max(min_side, min(max_side, target_side))
        self.setMinimumSize(620, 620)
        self.setMaximumSize(16777215, 16777215)
        self.resize(max(660, target_side), max(720, target_side))
        self.center_on_screen()

    def _fit_focus_footer_label(self) -> None:
        if not self._focus_mode:
            return

        available_width = max(120, self.footer_label.contentsRect().width() - 8)
        fitted_font = QFont(self.footer_label.font())
        fitted_font.setWeight(QFont.Weight.DemiBold)

        for point_size in range(16, 12, -1):
            fitted_font.setPointSize(point_size)
            if QFontMetrics(fitted_font).horizontalAdvance(self.footer_label.text()) <= available_width:
                break

        metrics = QFontMetrics(fitted_font)
        self.footer_label.setFont(fitted_font)
        self.footer_label.setMinimumHeight(max(44, metrics.height() + 12))
        self.footer_label.updateGeometry()

    def _enter_focus_mode(self) -> None:
        self._floating_timer.hide()
        self._floating_mode = False
        self._focus_mode = True
        self._launcher_mode = False
        self.timer_widget.set_countdown_mode(True)
        if self.launcher_frame.isVisible():
            self.launcher_frame.hide()
            self.card.show()
            self.root.layout().setContentsMargins(10, 10, 10, 10)
            self.setMinimumSize(740, 680)
            self.setMaximumSize(16777215, 16777215)
            self._set_launcher_chrome(False)
        for widget in (
            self.header,
            self.hint_label,
            self.mode_segment,
            self.avatar_frame,
            self.right_balance,
            self.shortcut_widget,
            self.custom_widget,
            self.stopwatch_hint,
            self.stage_panel,
            self.display_mode_widget,
            self.controls_widget,
            self.task_input,
            self.recent_widget,
        ):
            widget.hide()
        self.footer_label.setProperty("focusMode", True)
        self._refresh_widget_style(self.footer_label)
        self.footer_label.setMinimumHeight(24)
        self.footer_label.show()
        self.timer_widget.setMinimumSize(360, 360)
        self.timer_widget.setMaximumSize(16777215, 16777215)
        self.timer_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.timer_row.setMinimumHeight(380)
        self.timer_row.setMaximumHeight(16777215)
        self.card.layout().setStretchFactor(self.timer_row, 1)
        self.focus_controls.show()
        self.focus_header.show()
        self._clock_timer.start()
        self._update_focus_side()
        self._resize_for_focus_mode()
        self._fit_focus_footer_label()

    def _exit_focus_mode(self) -> None:
        self._focus_mode = False
        self.timer_widget.set_countdown_mode(False)
        self.footer_label.setMinimumHeight(0)
        self.footer_label.setFont(QApplication.font())
        self.footer_label.setProperty("focusMode", False)
        self._refresh_widget_style(self.footer_label)
        for widget in (
            self.header,
            self.mode_segment,
            self.avatar_frame,
            self.right_balance,
            self.display_mode_widget,
            self.controls_widget,
            self.footer_label,
            self.task_input,
            self.recent_widget,
        ):
            widget.show()
        self._apply_setup_visibility()
        self._clock_timer.stop()
        self.setMinimumSize(740, 680)
        self.timer_widget.setMinimumSize(180, 140)
        self.timer_widget.setMaximumSize(16777215, 160)
        self.timer_row.setMinimumHeight(140)
        self.timer_row.setMaximumHeight(160)
        self.card.layout().setStretchFactor(self.timer_row, 0)
        self.focus_controls.hide()
        self.focus_header.hide()
        self.focus_fullscreen_button.setText("全屏")

    def _show_focus_controls(self, keep_visible: bool = False) -> None:
        if not self._focus_mode:
            return
        self.focus_controls.show()
        self._hide_focus_timer.stop()

    def _hide_focus_controls_if_allowed(self) -> None:
        if self._focus_mode:
            self.focus_controls.show()

    def activate_from_secondary_instance(self) -> None:
        if self._floating_mode:
            self._floating_timer.show()
            self._floating_timer.raise_()
            return
        if self._launcher_mode:
            self.show()
            self.raise_()
            self.activateWindow()
            return

        if self.isMinimized():
            self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def quit_app_completely(self) -> None:
        if self._is_quitting:
            return
        if self.isFullScreen():
            self._set_fullscreen(False)

        self._is_quitting = True
        self._finish_generation += 1
        self._tick_timer.stop()
        self._clock_timer.stop()
        self._hide_focus_timer.stop()
        self._hint_timer.stop()
        self.timer_widget.set_flash_enabled(False)
        self.timer_widget.set_completion_mode(False)
        self._floating_timer.hide()
        self._floating_mode = False
        self._time_up_overlay.stop()
        self._sound_manager.shutdown()
        if getattr(self, "_tray", None) is not None:
            self._tray.hide()
        self._running = False
        self._paused = False
        self._finished = False

        app = QApplication.instance()
        self.hide()
        if app is not None:
            app.removeEventFilter(self)
            app.closeAllWindows()
            QTimer.singleShot(0, app.quit)

    def _show_hint(self, text: str) -> None:
        if self._focus_mode:
            return
        self.hint_label.setText(text)
        self.hint_label.show()
        self._hint_timer.start()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.KeyPress and isinstance(watched, QWidget):
            # Local shortcuts only: never intercept typing in a lesson title or other apps.
            in_our_window = watched.window() in (self, self._floating_timer)
            if in_our_window and QApplication.activeModalWidget() is None and not isinstance(watched, QLineEdit):
                key, modifiers = event.key(), event.modifiers()
                if key == Qt.Key.Key_Space and not self._launcher_mode:
                    if not event.isAutoRepeat():
                        self._toggle_pause() if self._running else self._start()
                    return True
                if key == Qt.Key.Key_F11 and not self._launcher_mode:
                    if not event.isAutoRepeat():
                        self._toggle_fullscreen()
                    return True
                if key == Qt.Key.Key_Escape and (self.isFullScreen() or self._running):
                    if self.isFullScreen():
                        self._toggle_fullscreen()
                    elif not self._paused:
                        self._pause()
                    return True
                if modifiers & Qt.KeyboardModifier.ControlModifier and key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                    self._add_time(60 if key == Qt.Key.Key_Up else -30)
                    return True
                if (self._running or self._finished) and not self._launcher_mode:
                    if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
                        self._add_time(60)
                        return True
                    if key in (Qt.Key.Key_Minus, Qt.Key.Key_Underscore):
                        self._add_time(-30)
                        return True
                    if key == Qt.Key.Key_R and not event.isAutoRepeat():
                        self._restart()
                        return True
        if self._launcher_mode and watched in (self.launcher_frame, self.launcher_avatar_label, self.cat_bubble):
            if event.type() == QEvent.Type.MouseButtonPress:
                self.mousePressEvent(event)
                return True
            if event.type() == QEvent.Type.MouseMove:
                self.mouseMoveEvent(event)
                return True
            if event.type() == QEvent.Type.MouseButtonRelease:
                self.mouseReleaseEvent(event)
                return True
        if self._focus_mode and isinstance(watched, QWidget) and watched.window() is self:
            if event.type() == QEvent.Type.MouseMove:
                global_position = event.globalPosition().toPoint()
                local_position = self.mapFromGlobal(global_position)
                if self.rect().contains(local_position) and local_position.y() < 92:
                    self._show_focus_controls()
            elif event.type() == QEvent.Type.MouseButtonDblClick:
                global_position = event.globalPosition().toPoint()
                local_position = self.mapFromGlobal(global_position)
                if self.rect().contains(local_position):
                    self._show_focus_controls(keep_visible=self._paused or self._finished)
        return super().eventFilter(watched, event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._launcher_mode and event.button() == Qt.MouseButton.RightButton:
            menu = QMenu(self)
            self._populate_quick_menu(menu)
            menu.exec(event.globalPosition().toPoint())
            event.accept()
            return
        if self._launcher_mode and event.button() == Qt.MouseButton.LeftButton:
            self._drag_start_position = event.globalPosition().toPoint()
            self._drag_window_position = self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if (
            self._launcher_mode
            and event.buttons() & Qt.MouseButton.LeftButton
            and self._drag_start_position is not None
            and self._drag_window_position is not None
        ):
            delta = event.globalPosition().toPoint() - self._drag_start_position
            self.move(self._drag_window_position + delta)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._launcher_mode and event.button() == Qt.MouseButton.LeftButton:
            released_position = event.globalPosition().toPoint()
            moved = 0
            if self._drag_start_position is not None:
                moved = (released_position - self._drag_start_position).manhattanLength()
            self._drag_start_position = None
            self._drag_window_position = None
            if moved < 6:
                self._on_cat_clicked()
            else:
                anchor = self._cat_anchor()
                self._preferences["cat_anchor"] = [anchor.x(), anchor.y()]
                save_preferences(cat_anchor=self._preferences["cat_anchor"])
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if self._focus_mode:
            self._show_focus_controls(keep_visible=self._paused or self._finished)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def _tint_title_bar(self, window: QWidget) -> None:
        """Match the white native Windows title bar to the light / dark theme."""
        if QApplication.platformName() != "windows":
            return
        caption, text = TITLE_BAR_COLORS.get(self._theme.name, TITLE_BAR_COLORS["light"])
        set_title_bar_colors(int(window.winId()), self._theme.name == "dark", caption, text)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        # Changing window flags recreates the native window, so re-tint on every show.
        if not self._launcher_mode:
            self._tint_title_bar(self)

    def changeEvent(self, event) -> None:  # noqa: N802
        if (event.type() == QEvent.Type.WindowStateChange
                and getattr(self, "_focus_mode", False)
                and not self._fullscreen_transition and self.isMaximized()
                and not self.isFullScreen()):
            QTimer.singleShot(0, self._maximize_as_fullscreen)
        if (
            event.type() == QEvent.Type.WindowStateChange
            and self.isMinimized()
            and not self._launcher_mode
            and not self._is_quitting
        ):
            QTimer.singleShot(0, self._handle_minimize)
            event.accept()
            return
        super().changeEvent(event)

    def showMinimized(self) -> None:  # noqa: N802
        if self._is_quitting:
            super().showMinimized()
            return
        self._handle_minimize()

    def _handle_minimize(self) -> None:
        if self._is_quitting:
            return
        if self._running:
            self._switch_to_floating()
        else:
            self.reset_to_avatar_mode()

    def closeEvent(self, event) -> None:  # noqa: N802
        event.accept()
        if not self._is_quitting:
            self.quit_app_completely()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if getattr(self, "_focus_mode", False) and hasattr(self, "footer_label"):
            QTimer.singleShot(0, self._fit_focus_footer_label)
            QTimer.singleShot(0, lambda: self._set_session_text(self._session_full_text))
