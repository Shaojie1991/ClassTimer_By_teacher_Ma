"""Render only our own widgets, with isolated preferences, for visual QA."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QApplication
from classtimer import config
from classtimer.app import _load_application_fonts
from classtimer.main_window import MainWindow
from classtimer.stage_editor import StageEditorDialog
from classtimer.theme import LIGHT_THEME, DARK_THEME, build_stylesheet

out = Path(__file__).resolve().parents[1] / "artifacts" / "ui"
out.mkdir(parents=True, exist_ok=True)
app = QApplication([])
app.setQuitOnLastWindowClosed(False)
_load_application_fonts(app)


def save_float(w, name):
    f = w._floating_timer
    app.processEvents()
    for bg, suffix in (("white", "light"), ("#101722", "dark")):
        pixmap = QPixmap(f.size())
        pixmap.fill(QColor(bg))
        painter = QPainter(pixmap)
        painter.drawPixmap(0, 0, f.grab())
        painter.end()
        pixmap.save(str(out / f"{name}-{suffix}.png"))


with tempfile.TemporaryDirectory() as temp, patch.object(config, "_config_dir", return_value=Path(temp)), patch("classtimer.main_window.registry_startup_enabled", return_value=False):
    w = MainWindow()
    w._show_setup_mode()
    w.task_input.setText("随堂练习 · 独立思考")
    w._preferences["recent_timers"] = [{"seconds": 480, "name": "小组讨论"}, {"seconds": 300, "name": "随堂练习"}]
    w._rebuild_recent()
    for theme in (LIGHT_THEME, DARK_THEME):
        w._theme = theme
        w._apply_theme()
        app.processEvents()
        w.grab().save(str(out / f"setup-{theme.name}.png"))
    w._theme = LIGHT_THEME
    w._apply_theme()
    for mode in ("stopwatch", "sequence"):
        w._set_timer_mode(mode)
        app.processEvents()
        w.grab().save(str(out / f"setup-{mode}.png"))
    w._set_timer_mode("countdown")

    # Ring: normal, warning, urgent.
    w._start()
    app.processEvents()
    w.grab().save(str(out / "ring.png"))
    for name, remaining in (("ring-warn", 45), ("ring-urgent", 7)):
        w._end_time = time.monotonic() + remaining
        w._tick()
        app.processEvents()
        w.grab().save(str(out / f"{name}.png"))
    w._pause()
    app.processEvents()
    w.grab().save(str(out / "ring-paused.png"))
    w._resume()
    w._end_time = time.monotonic() - 12
    w._tick()
    app.processEvents()
    w.grab().save(str(out / "ring-finished.png"))
    w._reset()

    # Stage flow in the ring.
    w._set_timer_mode("sequence")
    w._start()
    w._end_time = time.monotonic() - 0.1
    w._tick()
    app.processEvents()
    w.grab().save(str(out / "ring-sequence.png"))
    w._switch_to_floating()
    save_float(w, "float-sequence")
    w._reset()

    # Stopwatch.
    w._set_display_mode("ring")
    w._set_timer_mode("stopwatch")
    w._start()
    w._stopwatch_origin = time.monotonic() - 83
    w._tick()
    app.processEvents()
    w.grab().save(str(out / "ring-stopwatch.png"))
    w._reset()

    w._set_timer_mode("countdown")
    w._start()
    w._switch_to_floating()
    w._end_time = time.monotonic() + 285
    w._tick()
    save_float(w, "float")
    w._end_time = time.monotonic() + 40
    w._tick()
    save_float(w, "float-warn")
    w._end_time = time.monotonic() - 5
    w._tick()
    save_float(w, "float-finished")
    w._reset()

    w._open_settings = None
    w.settings_dialog.resize(620, 1180)
    w.settings_dialog.show()
    app.processEvents()
    w.settings_dialog.grab().save(str(out / "settings.png"))
    w.settings_dialog.hide()

    dialog = StageEditorDialog(w._stages, w)
    dialog.setStyleSheet(build_stylesheet(LIGHT_THEME))
    dialog.show()
    app.processEvents()
    dialog.grab().save(str(out / "stage-editor.png"))
    dialog.hide()

    w._floating_timer.hide()
    w._is_quitting = True
    w._sound_manager.shutdown()
    w.close()
print(out)
