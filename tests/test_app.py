"""Isolated, offline regression tests; never touch the user's preferences or startup key."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu

from classtimer import config
from classtimer.app import _load_application_fonts
from classtimer.main_window import MainWindow


APP = QApplication.instance() or QApplication([])
APP.setQuitOnLastWindowClosed(False)
_load_application_fonts(APP)


class TimerTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.config_patch = patch.object(config, "_config_dir", return_value=Path(self.directory.name))
        self.config_patch.start()
        self.startup_patch = patch("classtimer.main_window.registry_startup_enabled", return_value=False)
        self.startup_patch.start()
        self.window = MainWindow()
        self.window._show_setup_mode()
        APP.processEvents()

    def tearDown(self):
        w = self.window
        w._tick_timer.stop()
        w._finish_generation += 1
        w._running = False
        w._finished = False
        w._floating_timer.hide()
        w._floating_timer.deleteLater()
        w._is_quitting = True
        w._sound_manager.shutdown()
        APP.removeEventFilter(w)
        w.close()
        w.deleteLater()
        APP.processEvents()
        self.startup_patch.stop()
        self.config_patch.stop()
        self.directory.cleanup()

    def start(self, mode="ring", seconds=300):
        w = self.window
        w._sync_inputs_from_seconds(seconds)
        w._set_display_mode(mode)
        w._start()
        APP.processEvents()
        return w

    def test_presets(self):
        self.assertEqual(list(self.window.quick_buttons), [3, 5, 8, 10])
        self.window.quick_buttons[8].click()
        self.assertEqual(self.window._remaining_seconds, 480)

    def test_deadline_not_tick_count(self):
        w = self.start()
        w._end_time = time.monotonic() + 71
        w._tick()
        self.assertAlmostEqual(w._remaining_seconds, 71, delta=.1)

    def test_pause_add_resume(self):
        w = self.start()
        w._pause()
        remaining = w._remaining_seconds
        w._add_time(60)
        self.assertTrue(w._paused)
        self.assertAlmostEqual(w._remaining_seconds, remaining + 60)
        w._tick()
        self.assertAlmostEqual(w._remaining_seconds, remaining + 60)
        w._resume()
        self.assertTrue(w._tick_timer.isActive())
        self.assertAlmostEqual(w._end_time - time.monotonic(), remaining + 60, delta=.1)

    def test_switch_preserves_deadline_and_pause(self):
        w = self.start()
        geo = w._normal_geometry
        w._pause()
        remaining = w._remaining_seconds
        w._switch_to_floating()
        self.assertTrue(w._floating_mode)
        self.assertTrue(w._floating_timer.isVisible())
        self.assertTrue(w._paused)
        w._restore_floating_to_ring()
        self.assertTrue(w._focus_mode)
        self.assertEqual(w._remaining_seconds, remaining)
        self.assertEqual(w._normal_geometry, geo)
        self.assertEqual(w._floating_timer.pause_button.text(), "继续")

    def test_running_switch_preserves_deadline(self):
        w = self.start("floating")
        deadline = w._end_time
        w._restore_floating_to_ring()
        w._switch_to_floating()
        self.assertEqual(w._end_time, deadline)

    def test_restart_uses_initial_duration(self):
        w = self.start(seconds=180)
        w._add_time(60)
        w._pause()
        w._restart()
        self.assertEqual(w._total_seconds, 180)
        self.assertFalse(w._paused)
        self.assertAlmostEqual(w._remaining_seconds, 180, delta=.1)

    def test_minimize_does_not_stop(self):
        w = self.start()
        deadline = w._end_time
        w.showMinimized()
        self.assertTrue(w._running)
        self.assertTrue(w._floating_mode)
        self.assertEqual(w._end_time, deadline)

    def test_reset_restores_setup(self):
        w = self.start("floating", 480)
        w._add_time(60)
        w._reset()
        self.assertFalse(w._running)
        self.assertTrue(w.task_input.isVisible())
        self.assertFalse(w._floating_timer.isVisible())
        self.assertEqual(w._remaining_seconds, 480)

    def test_stale_finish_callback_cannot_hide_new_timer(self):
        w = self.start()
        w._finish()
        generation = w._finish_generation
        w._reset()
        w._start()
        w._show_finished_pet_if_current(generation)
        self.assertTrue(w._running)
        self.assertFalse(w._launcher_mode)

    def test_finish_and_reopen(self):
        w = self.start()
        w._end_time = time.monotonic() - 1
        w._tick()
        self.assertTrue(w._finished)
        self.assertEqual(w._remaining_seconds, 0)
        w._show_finished_pet_if_current(w._finish_generation)
        self.assertTrue(w._launcher_mode)
        w._show_setup_mode()
        self.assertEqual(w._remaining_seconds, 300)
        self.assertFalse(w.timer_widget._completion_mode)

    def test_last_second_pause_finishes(self):
        w = self.start()
        w._end_time = time.monotonic() - 1
        w._pause()
        self.assertTrue(w._finished)
        self.assertFalse(w._paused)

    def test_zero_input_fallback(self):
        w = self.start(seconds=0)
        self.assertEqual(w._initial_seconds, 300)

    def test_seconds_normalization(self):
        w = self.window
        w._sync_inputs_from_seconds(60)
        w._commit_seconds(90)
        self.assertEqual(w._total_seconds, 150)
        self.assertEqual(w.minute_input.value(), 2)
        self.assertEqual(w.second_input.value(), 30)

    def test_add_time_limits(self):
        w = self.start(seconds=59999)
        w._pause()
        w._add_time(60)
        self.assertEqual(w._remaining_seconds, 59999)
        w._add_time(-100000)
        self.assertEqual(w._remaining_seconds, 1)

    def test_history_deduplicated_and_remembered(self):
        w = self.window
        w.task_input.setText("随堂练习")
        self.start("floating", 480)
        w._reset()
        w._start()
        prefs = config.load_preferences()
        self.assertEqual(len(prefs["recent_timers"]), 1)
        self.assertEqual(prefs["task_name"], "随堂练习")
        self.assertEqual(prefs["last_seconds"], 480)
        self.assertEqual(prefs["display_mode"], "floating")

    def test_hidden_animations_stop(self):
        w = self.start()
        self.assertTrue(w.timer_widget._animation_timer.isActive())
        w._switch_to_floating()
        self.assertFalse(w.timer_widget._animation_timer.isActive())
        self.assertTrue(w._floating_timer._gradient_timer.isActive())
        w._pause()
        self.assertFalse(w._floating_timer._gradient_timer.isActive())

    def test_reduced_motion(self):
        w = self.start()
        w._set_motion_enabled(False)
        self.assertFalse(w.timer_widget._animation_timer.isActive())
        w._switch_to_floating()
        self.assertFalse(w._floating_timer._gradient_timer.isActive())

    def test_float_scale_position_and_close(self):
        w = self.start("floating")
        f = w._floating_timer
        f.set_scale(70)
        self.assertEqual(f._scale, 70)
        self.assertEqual(w.scale_slider.value(), 70)
        f.move(50, 65)
        f.hide()
        self.assertEqual(config.load_preferences()["floating_position"], [50, 65])
        f.show_at_top_center()
        self.assertEqual((f.x(), f.y()), (50, 65))
        f.close()
        self.assertFalse(w._running)
        self.assertTrue(w._launcher_mode)

    def test_shortcuts_and_text_entry(self):
        w = self.window
        w.task_input.setFocus()
        QTest.keyClicks(w.task_input, "test task")
        self.assertEqual(w.task_input.text(), "test task")
        self.assertFalse(w._running)
        w.start_button.setFocus()
        QTest.keyClick(w.start_button, Qt.Key.Key_Space)
        self.assertTrue(w._running)
        QTest.keyClick(w, Qt.Key.Key_Space)
        self.assertTrue(w._paused)

    def test_invalid_settings_safe(self):
        config._config_path().write_text('{"floating_scale":null,"recent_timers":{},"last_seconds":"bad"}', encoding="utf-8")
        prefs = config.load_preferences()
        self.assertEqual(prefs["floating_scale"], 125)
        self.assertEqual(prefs["last_seconds"], 300)
        self.assertEqual(prefs["recent_timers"], [])

    def test_fullscreen_escape_preserves_time(self):
        w = self.start()
        deadline = w._end_time
        QTest.keyClick(w, Qt.Key.Key_F11)
        self.assertTrue(w.isFullScreen())
        QTest.keyClick(w, Qt.Key.Key_Escape)
        self.assertFalse(w.isFullScreen())
        self.assertEqual(w._end_time, deadline)
        self.assertTrue(w._running)

    def test_float_controls_emit_actions(self):
        w = self.start("floating")
        f = w._floating_timer
        f.pause_button.click()
        old = w._remaining_seconds
        f.add_button.click()
        self.assertEqual(w._remaining_seconds, old + 60)
        f.larger_button.click()
        self.assertEqual(f._scale, 135)
        f.restore_button.click()
        self.assertTrue(w._focus_mode)

    def test_recent_load_and_silent_preference(self):
        w = self.window
        w._load_recent(123, "练习")
        self.assertEqual(w._total_seconds, 123)
        self.assertEqual(w.task_input.text(), "练习")
        w.sound_mode_combo.setCurrentIndex(w.sound_mode_combo.findData("silent"))
        self.assertEqual(config.load_finish_sound_mode(), "silent")
        w._preview_sound()
        self.assertTrue(w._sound_manager._player.source().isEmpty())

    def test_position_recovers_when_monitor_disconnected(self):
        f = self.window._floating_timer
        f._saved_position = [99999, 99999]
        f.show_at_top_center()
        screen = APP.primaryScreen().availableGeometry()
        self.assertTrue(screen.contains(f.geometry()))

    def test_drag_fallback_moves_and_saves_position(self):
        w = self.start("floating")
        f = w._floating_timer
        f.set_scale(60)
        f.move(20, 20)
        handle = Mock()
        handle.startSystemMove.return_value = False
        with patch.object(f, "windowHandle", return_value=handle):
            event = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(30, 20), QPointF(50, 40),
                                Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
            f.mousePressEvent(event)
        move = QMouseEvent(QEvent.Type.MouseMove, QPointF(60, 50), QPointF(80, 70),
                           Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        f.mouseMoveEvent(move)
        release = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(60, 50), QPointF(80, 70),
                              Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        f.mouseReleaseEvent(release)
        self.assertEqual((f.x(), f.y()), (50, 50))
        self.assertEqual(config.load_preferences()["floating_position"], [50, 50])

    def test_double_click_floating_returns_to_ring(self):
        w = self.start("floating")
        QTest.mouseDClick(w._floating_timer, Qt.MouseButton.LeftButton)
        self.assertTrue(w._focus_mode)
        self.assertFalse(w._floating_mode)

    def test_maximize_is_true_fullscreen(self):
        w = self.start()
        w.showMaximized()
        APP.processEvents()
        self.assertTrue(w.isFullScreen())
        self.assertEqual(w.geometry(), w.screen().geometry())
        self.assertEqual(w.root.layout().contentsMargins().bottom(), 0)
        w._toggle_fullscreen()
        self.assertFalse(w.isFullScreen())

    def test_resize_grip_changes_scale(self):
        w = self.start("floating")
        grip = w._floating_timer.resize_grip
        press = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(10, 10), QPointF(100, 100),
                            Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        grip.mousePressEvent(press)
        move = QMouseEvent(QEvent.Type.MouseMove, QPointF(40, 40), QPointF(130, 130),
                           Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        grip.mouseMoveEvent(move)
        grip.mouseReleaseEvent(move)
        self.assertEqual(w._floating_timer._scale, 135)
        self.assertEqual(config.load_preferences()["floating_scale"], 135)

    def test_setup_caption_buttons_remain_visible(self):
        w = self.window
        for button in (w.window_minimize_button, w.window_size_button, w.window_close_button):
            self.assertTrue(button.isVisible())
        w.window_size_button.click()
        APP.processEvents()
        self.assertTrue(w.isFullScreen())
        self.assertEqual(w.window_size_button.text(), "窗口化")
        self.assertTrue(w.window_close_button.isVisible())
        w.window_size_button.click()
        APP.processEvents()
        self.assertFalse(w.isFullScreen())
        self.assertFalse(w.windowFlags() & Qt.WindowType.FramelessWindowHint)
        self.assertTrue(w.windowFlags() & Qt.WindowType.WindowCloseButtonHint)

    def test_setup_fullscreen_start_reset_restores_caption(self):
        w = self.window
        w.window_size_button.click()
        w._start()
        self.assertTrue(w.isFullScreen())
        w._reset()
        APP.processEvents()
        self.assertFalse(w.isFullScreen())
        self.assertTrue(w.window_size_button.isVisible())
        self.assertTrue(w.window_close_button.isVisible())
        self.assertFalse(w.windowFlags() & Qt.WindowType.FramelessWindowHint)

    def test_setup_escape_exits_fullscreen(self):
        w = self.window
        w.window_size_button.click()
        QTest.keyClick(w, Qt.Key.Key_Escape)
        self.assertFalse(w.isFullScreen())
        self.assertFalse(w._running)

    def test_caption_close_calls_close(self):
        w = self.window
        with patch.object(w, "quit_app_completely") as quit_app:
            w.window_close_button.click()
            quit_app.assert_called_once()

    # ----- V3 features -----------------------------------------------------

    def test_stopwatch_counts_up_and_pauses(self):
        w = self.window
        w._set_timer_mode("stopwatch")
        self.assertEqual(w.timer_widget._formatted_time(), "00:00")
        w._start()
        w._stopwatch_origin = time.monotonic() - 83
        w._tick()
        self.assertAlmostEqual(w._elapsed_seconds, 83, delta=.2)
        self.assertEqual(w.timer_widget._formatted_time(), "01:23")
        w._pause()
        frozen = w._elapsed_seconds
        w._tick()
        self.assertEqual(w._elapsed_seconds, frozen)
        w._resume()
        self.assertAlmostEqual(time.monotonic() - w._stopwatch_origin, frozen, delta=.1)
        self.assertFalse(w.focus_add_button.isVisible())
        w._add_time(60)
        self.assertAlmostEqual(w._elapsed_seconds, frozen, delta=.1)
        self.assertFalse(w._finished)

    def test_stopwatch_does_not_overwrite_countdown_setting(self):
        w = self.window
        w._sync_inputs_from_seconds(420)
        w._set_timer_mode("stopwatch")
        w._start()
        w._reset()
        w._set_timer_mode("countdown")
        self.assertEqual(w._total_seconds, 420)

    def test_sequence_advances_without_drift_and_finishes(self):
        w = self.window
        w._stages = [{"name": "思考", "seconds": 60}, {"name": "讨论", "seconds": 120}]
        w._set_timer_mode("sequence")
        self.assertEqual(w._total_seconds, 180)
        w._start()
        self.assertEqual(w._total_seconds, 60)
        first_deadline = time.monotonic() - 0.5
        w._end_time = first_deadline
        with patch.object(w._sound_manager, "play_chime") as chime:
            w._tick()
            chime.assert_called_once()
        self.assertEqual(w._stage_index, 1)
        self.assertEqual(w._total_seconds, 120)
        self.assertAlmostEqual(w._end_time, first_deadline + 120)
        self.assertIn("讨论", w.session_label.toolTip())
        w._end_time = time.monotonic() - 1
        w._tick()
        self.assertTrue(w._finished)

    def test_sequence_restart_returns_to_first_stage(self):
        w = self.window
        w._stages = [{"name": "A", "seconds": 30}, {"name": "B", "seconds": 40}]
        w._set_timer_mode("sequence")
        w._start()
        w._end_time = time.monotonic() - 0.1
        w._tick()
        self.assertEqual(w._stage_index, 1)
        w._restart()
        self.assertEqual(w._stage_index, 0)
        self.assertAlmostEqual(w._remaining_seconds, 30, delta=.1)

    def test_one_minute_warning_is_silent_and_colours_change(self):
        w = self.start(seconds=300)
        self.assertEqual(w._alert_level(), "normal")
        with patch.object(w._sound_manager, "play_chime") as chime:
            w._end_time = time.monotonic() + 50
            w._tick()
            chime.assert_not_called()
        self.assertIn("还剩 1 分钟", w.session_label.toolTip())
        self.assertEqual(w._alert_level(), "warn")
        self.assertEqual(w.timer_widget._level, "warn")
        w._end_time = time.monotonic() + 5
        w._tick()
        self.assertEqual(w._alert_level(), "urgent")
        w._set_color_alert(False)
        self.assertEqual(w._alert_level(), "normal")

    def use_overtime(self):
        w = self.window
        w.finish_action_combo.setCurrentIndex(w.finish_action_combo.findData("overtime"))

    def test_overtime_after_finish_and_one_more_minute(self):
        self.use_overtime()
        w = self.start()
        w._end_time = time.monotonic() - 3
        w._tick()
        self.assertTrue(w._finished)
        self.assertTrue(w._tick_timer.isActive())
        self.assertAlmostEqual(w._overtime_seconds, 3, delta=.2)
        self.assertTrue(w._focus_mode)
        self.assertEqual(w.focus_add_button.text(), "再给1分")
        w._add_time(60)
        self.assertFalse(w._finished)
        self.assertTrue(w._running)
        self.assertAlmostEqual(w._remaining_seconds, 60, delta=.1)
        self.assertFalse(w.timer_widget._completion_mode)

    def test_restart_from_time_up_screen(self):
        w = self.start(seconds=120)
        w._end_time = time.monotonic() - 1
        w._tick()
        w._restart()
        self.assertTrue(w._running)
        self.assertFalse(w._finished)
        self.assertAlmostEqual(w._remaining_seconds, 120, delta=.1)

    def test_floating_stays_on_finish_with_overtime(self):
        self.use_overtime()
        w = self.start("floating")
        w._end_time = time.monotonic() - 2
        w._tick()
        f = w._floating_timer
        self.assertTrue(f.isVisible())
        self.assertTrue(f._finished)
        self.assertTrue(f._formatted_time().startswith("+00:0"))
        self.assertFalse(f.pause_button.isVisible())

    def test_finish_returns_to_cat_by_default(self):
        self.assertEqual(config.load_preferences()["finish_action"], "pet")
        for mode in ("ring", "floating"):
            w = self.start(mode)
            w._end_time = time.monotonic() - 1
            w._tick()
            self.assertIsNone(w._overtime_seconds)
            self.assertFalse(w._tick_timer.isActive())
            self.assertFalse(w._floating_timer.isVisible())
            w._show_finished_pet_if_current(w._finish_generation)
            self.assertTrue(w._launcher_mode)
            w._show_setup_mode()

    def test_colon_stays_fixed_while_digits_change(self):
        from PySide6.QtGui import QFont
        from classtimer.timer_widget import _cells
        font = QFont("Segoe UI")
        font.setPixelSize(200)
        positions = {}
        for text in ("11:11", "10:00", "08:47", "01:19"):
            cells, total = _cells(font, text)
            positions[text] = (cells[2][1], total)
        self.assertEqual(len(set(positions.values())), 1)

    def test_floating_toolbar_hidden_until_hover(self):
        from PySide6.QtGui import QCursor
        w = self.start("floating")
        f = w._floating_timer
        self.assertFalse(f.controls_visible())
        with patch.object(QCursor, "pos", return_value=f.frameGeometry().center()):
            f._check_hover()
        self.assertTrue(f.controls_visible())
        outside = f.frameGeometry().bottomRight() + QPoint(500, 500)
        with patch.object(QCursor, "pos", return_value=outside):
            f._last_hover = time.monotonic() - 1
            f._check_hover()
        self.assertFalse(f.controls_visible())

    def test_custom_presets_rebuild_buttons(self):
        w = self.window
        w.preset_input.setText("1，2 15, 0, 2000")
        w._apply_preset_text()
        self.assertEqual(list(w.quick_buttons), [1, 2, 15])
        self.assertEqual(config.load_preferences()["presets"], [1, 2, 15])
        w.quick_buttons[15].click()
        self.assertEqual(w._total_seconds, 900)

    def test_quick_start_from_cat_menu(self):
        w = self.window
        w.reset_to_avatar_mode()
        self.assertTrue(w._launcher_mode)
        w._set_display_mode("ring")
        w._quick_start("countdown", 3)
        self.assertTrue(w._running)
        self.assertEqual(w._total_seconds, 180)
        self.assertTrue(w._focus_mode)

    def test_mode_locked_while_running(self):
        w = self.start()
        w._set_timer_mode("stopwatch")
        self.assertEqual(w._timer_mode, "countdown")

    def test_invalid_v3_preferences_are_safe(self):
        config._config_path().write_text(
            '{"timer_mode":"x","presets":"bad","sequence":[{"name":1,"seconds":-5},{"seconds":"a"}],'
            '"warn_minutes":true,"finish_action":7}', encoding="utf-8")
        prefs = config.load_preferences()
        self.assertEqual(prefs["timer_mode"], "countdown")
        self.assertEqual(prefs["presets"], config.DEFAULT_PRESETS)
        self.assertEqual(prefs["sequence"], config.DEFAULT_SEQUENCE)
        self.assertEqual(prefs["warn_minutes"], 1)
        self.assertEqual(prefs["finish_action"], "pet")

    def test_stage_editor_round_trip(self):
        from classtimer.stage_editor import StageEditorDialog
        dialog = StageEditorDialog([{"name": "读", "seconds": 90}])
        dialog._add_row("写", 200)
        self.assertEqual(dialog.stages(), [{"name": "读", "seconds": 90}, {"name": "写", "seconds": 200}])
        dialog._apply_template(1)
        self.assertEqual(len(dialog.stages()), 3)
        dialog.deleteLater()

    def test_keyboard_plus_and_restart(self):
        w = self.start(seconds=120)
        remaining = w._remaining_seconds
        QTest.keyClick(w, Qt.Key.Key_Plus)
        self.assertAlmostEqual(w._remaining_seconds, remaining + 60, delta=.2)
        QTest.keyClick(w, Qt.Key.Key_R)
        self.assertAlmostEqual(w._remaining_seconds, 120, delta=.2)

    # ----- V3.2: collapse to cat, time-up flash, ±10 s ---------------------

    def test_plus_minus_ten_seconds(self):
        w = self.start(seconds=120)
        w._pause()
        w.focus_plus10_button.click()
        self.assertAlmostEqual(w._remaining_seconds, 130, delta=.2)
        w.focus_minus10_button.click()
        w.focus_minus10_button.click()
        self.assertAlmostEqual(w._remaining_seconds, 110, delta=.2)
        w._switch_to_floating()
        w._floating_timer.plus10_button.click()
        self.assertAlmostEqual(w._remaining_seconds, 120, delta=.2)
        w._floating_timer.minus10_button.click()
        self.assertAlmostEqual(w._remaining_seconds, 110, delta=.2)

    def test_ten_second_buttons_hidden_for_stopwatch(self):
        w = self.window
        w._set_timer_mode("stopwatch")
        w._start()
        self.assertFalse(w.focus_plus10_button.isVisible())
        w._switch_to_floating()
        self.assertTrue(w._floating_timer.plus10_button.isHidden())
        self.assertTrue(w._floating_timer.minus10_button.isHidden())

    def test_collapse_to_cat_keeps_running_with_bubble(self):
        for mode in ("ring", "floating"):
            w = self.start(mode, seconds=200)
            deadline = w._end_time
            if mode == "ring":
                w.focus_cat_button.click()
            else:
                w._floating_timer.cat_button.click()
            self.assertTrue(w._collapsed)
            self.assertTrue(w._launcher_mode)
            self.assertTrue(w._running)
            self.assertEqual(w._end_time, deadline)
            self.assertFalse(w._floating_timer.isVisible())
            self.assertTrue(w.cat_bubble.isVisible())
            self.assertEqual(config.load_preferences()["display_mode"], "cat")
            self.assertEqual(w.height(), 135 + w.cat_bubble.height() + 4)
            self.assertGreaterEqual(w.width(), w.cat_bubble.width())
            w._end_time = time.monotonic() + 192.2
            w._tick()
            self.assertEqual(w.cat_bubble.text(), "03:13")
            anchor = w._cat_anchor()
            width = w.width()
            w._pause()
            self.assertTrue(w.cat_bubble.is_paused())
            self.assertGreater(w.width(), width)  # room for the pause mark
            self.assertLessEqual(abs(w._cat_anchor().x() - anchor.x()), 1)
            self.assertEqual(w._cat_anchor().y(), anchor.y())
            w._resume()
            w._on_cat_clicked()
            self.assertFalse(w._collapsed)
            if mode == "ring":
                self.assertTrue(w._focus_mode)
                self.assertTrue(w.card.isVisible())
            else:
                self.assertTrue(w._floating_mode)
                self.assertTrue(w._floating_timer.isVisible())
            self.assertTrue(w._running)
            w._reset()

    def test_collapsed_bubble_turns_red_in_last_seconds(self):
        w = self.start(seconds=120)
        w._collapse_to_cat()
        w._end_time = time.monotonic() + 5
        w._tick()
        self.assertEqual(w.cat_bubble.level(), "urgent")

    def test_finish_while_collapsed_flashes_then_plain_cat(self):
        w = self.start(seconds=60)
        w._collapse_to_cat()
        anchor = w._cat_anchor()
        w._end_time = time.monotonic() - 1
        w._tick()
        self.assertTrue(w._finished)
        self.assertTrue(w._time_up_overlay.is_flashing())
        w._time_up_overlay.stop(emit=True)
        self.assertFalse(w._time_up_overlay.is_flashing())
        self.assertFalse(w._collapsed)
        self.assertTrue(w._launcher_mode)
        self.assertFalse(w.cat_bubble.isVisible())
        self.assertEqual((w.width(), w.height()), (112, 135))
        self.assert_cat_in_top_right(w)
        del anchor

    def test_time_up_flash_then_cat_and_can_be_disabled(self):
        w = self.start("floating")
        w._end_time = time.monotonic() - 1
        w._tick()
        self.assertTrue(w._time_up_overlay.is_flashing())
        self.assertFalse(w._launcher_mode)
        w._time_up_overlay.mousePressEvent(QMouseEvent(
            QEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(5, 5), Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
        self.assertTrue(w._launcher_mode)
        w._show_setup_mode()
        w.flash_switch.setChecked(False)
        self.assertFalse(config.load_preferences()["finish_flash"])
        self.start()
        w._end_time = time.monotonic() - 1
        w._tick()
        self.assertFalse(w._time_up_overlay.is_flashing())

    def test_stale_flash_cannot_hide_new_timer(self):
        w = self.start()
        w._end_time = time.monotonic() - 1
        w._tick()
        w._reset()
        self.assertFalse(w._time_up_overlay.is_flashing())
        w._start()
        w._on_time_up_flash_done()
        self.assertTrue(w._running)
        self.assertFalse(w._launcher_mode)

    def test_reset_from_collapsed_menu_returns_to_setup(self):
        w = self.start()
        w._collapse_to_cat()
        w._reset()
        self.assertFalse(w._launcher_mode)
        self.assertTrue(w.task_input.isVisible())
        self.assertFalse(w._running)

    # ----- V3.3: three named forms, −1 分, big cat digits -------------------

    def test_headline_is_the_quote_without_filler(self):
        w = self.start()
        self.assertEqual(w._session_text(), "逝者如斯夫，不舍昼夜~")
        w._pause()
        self.assertEqual(w._session_text(), "逝者如斯夫，不舍昼夜~")
        w.task_input.setText("随堂练习")
        self.assertEqual(w._session_text(), "随堂练习")
        w._resume()
        w._end_time = time.monotonic() + 5
        w._tick()
        self.assertIn("还剩 1 分钟", w._session_text())
        w._notice_text = ""
        self.assertEqual(w._session_text(), "随堂练习   ·   最后 10 秒")

    def test_minus_one_minute_buttons(self):
        w = self.start(seconds=300)
        w._pause()
        w.focus_minus1_button.click()
        self.assertAlmostEqual(w._remaining_seconds, 240, delta=.2)
        w._switch_to_floating()
        w._floating_timer.minus1_button.click()
        self.assertAlmostEqual(w._remaining_seconds, 180, delta=.2)
        for _ in range(5):
            w._floating_timer.minus1_button.click()
        self.assertEqual(w._remaining_seconds, 1)

    def test_three_forms_are_named_consistently(self):
        w = self.window
        self.assertEqual([b.text() for b in w.display_mode_buttons.values()], ["专注", "悬浮", "小猫"])
        self.assertEqual(w._floating_timer.restore_button.text(), "专注")
        self.assertEqual(w._floating_timer.cat_button.text(), "小猫")
        self.assertEqual((w.focus_float_button.text(), w.focus_cat_button.text()), ("悬浮", "小猫"))

    def test_start_directly_in_cat_form_and_switch_forms(self):
        w = self.window
        w.display_mode_buttons["cat"].click()
        w._sync_inputs_from_seconds(240)
        w._start()
        self.assertTrue(w._running and w._collapsed and w._launcher_mode)
        self.assertEqual(w.cat_bubble.text(), "04:00")
        deadline = w._end_time
        w._expand_from_cat("floating")
        self.assertTrue(w._floating_mode)
        self.assertEqual(config.load_preferences()["display_mode"], "floating")
        w._floating_timer.cat_button.click()
        self.assertTrue(w._collapsed)
        w._expand_from_cat("ring")
        self.assertTrue(w._focus_mode)
        self.assertTrue(w.card.isVisible())
        self.assertEqual(w._end_time, deadline)

    def test_cat_digits_default_300_percent_and_adjustable(self):
        w = self.start(seconds=120)
        w._collapse_to_cat()
        self.assertEqual(w.cat_bubble.scale(), 300)
        self.assertEqual(w.cat_bubble._font().pixelSize(), 51)
        big = w.width()
        anchor = w._cat_anchor()
        w.cat_scale_slider.setValue(100)
        self.assertEqual(config.load_preferences()["cat_scale"], 100)
        self.assertEqual(w.cat_bubble._font().pixelSize(), 17)
        self.assertLess(w.width(), big)
        self.assertEqual(w._cat_anchor().y(), anchor.y())

    def test_cat_digits_do_not_resize_the_window_each_second(self):
        w = self.start(seconds=700)
        w._collapse_to_cat()
        sizes = set()
        for remaining in (671, 527, 70, 11):  # 11:11, 08:47, 01:10, 00:11
            w._end_time = time.monotonic() + remaining - .5
            w._tick()
            sizes.add((w.width(), w.height()))
        self.assertEqual(len(sizes), 1)

    def test_dragged_cat_position_is_remembered(self):
        w = self.window
        w.reset_to_avatar_mode()
        w.move(300, 200)
        press = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(10, 10), QPointF(310, 210),
                            Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        w.mousePressEvent(press)
        move = QMouseEvent(QEvent.Type.MouseMove, QPointF(10, 10), QPointF(350, 260),
                           Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        w.mouseMoveEvent(move)
        release = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(10, 10), QPointF(350, 260),
                              Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        w.mouseReleaseEvent(release)
        anchor = w._cat_anchor()
        self.assertEqual(config.load_preferences()["cat_anchor"], [anchor.x(), anchor.y()])
        w._show_setup_mode()
        w._set_display_mode("ring")
        w._start()
        w._collapse_to_cat()
        self.assertEqual(w._cat_anchor(), anchor)
        w.reset_to_avatar_mode()
        self.assert_cat_in_top_right(w)

    def test_floating_shows_paused_state(self):
        w = self.start("floating")
        w._pause()
        self.assertEqual(w._floating_timer._label, "已暂停")
        w._resume()
        self.assertNotEqual(w._floating_timer._label, "已暂停")

    def assert_cat_in_top_right(self, w):
        area = w.screen().availableGeometry()
        self.assertTrue(w._launcher_mode)
        self.assertEqual(w.x(), area.right() - w.width() - 28)
        self.assertEqual(w.y(), area.top() + 28)

    def test_end_button_turns_into_cat_in_top_right(self):
        for mode in ("ring", "floating"):
            w = self.start(mode)
            config.save_preferences(cat_anchor=[300, 400])
            w._preferences["cat_anchor"] = [300, 400]
            if mode == "ring":
                w.focus_restore_button.click()
            else:
                w._floating_timer.close_button.click()
            self.assertFalse(w._running)
            self.assertFalse(w.card.isVisible())
            self.assert_cat_in_top_right(w)
            w._show_setup_mode()

    def test_time_up_turns_into_cat_in_top_right(self):
        w = self.start()
        w._preferences["cat_anchor"] = [300, 400]
        w._end_time = time.monotonic() - 1
        w._tick()
        w._time_up_overlay.stop(emit=True)
        self.assertFalse(w.card.isVisible())
        self.assert_cat_in_top_right(w)

    def test_menu_end_turns_into_cat(self):
        w = self.start()
        menu = QMenu()
        w._populate_quick_menu(menu)
        end = [a for a in menu.actions() if a.text() == "结束计时"]
        self.assertEqual(len(end), 1)
        end[0].trigger()
        self.assert_cat_in_top_right(w)
        menu.deleteLater()

    def test_atomic_preferences_preserve_unrelated(self):
        config.save_preferences(custom="kept")
        config.save_volume_percent(35)
        self.assertEqual(config._load_config()["custom"], "kept")
        self.assertEqual(config.load_volume_percent(), 35)
        self.assertEqual(list(Path(self.directory.name).glob("*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
