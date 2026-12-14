"""Explicit --diagnose PATH smoke test for the *packaged* Qt runtime.

Uses temporary preferences and never changes the user's startup registration.
No desktop input injection and no audible playback.
"""
import json
import tempfile
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from . import config, main_window
from .app import _load_application_fonts


def _decodes_silently(app, path: str, timeout: float = 5.0) -> bool:
    """Load a clip with the bundled media backend at zero volume; never audible."""
    from PySide6.QtCore import QUrl
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

    output = QAudioOutput()
    output.setVolume(0.0)
    output.setMuted(True)
    player = QMediaPlayer()
    player.setAudioOutput(output)
    player.setSource(QUrl.fromLocalFile(path))
    deadline = time.monotonic() + timeout
    loaded = (QMediaPlayer.MediaStatus.LoadedMedia, QMediaPlayer.MediaStatus.BufferedMedia)
    while time.monotonic() < deadline and player.mediaStatus() not in loaded             and player.error() == QMediaPlayer.Error.NoError:
        app.processEvents()
        time.sleep(0.02)
    ok = player.mediaStatus() in loaded and player.duration() > 0         and player.error() == QMediaPlayer.Error.NoError
    player.setSource(QUrl())
    player.deleteLater()
    output.deleteLater()
    return ok


def run_diagnostics(output: Path) -> int:
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    _load_application_fonts(app)
    temp = tempfile.TemporaryDirectory()
    config._config_dir = lambda: Path(temp.name)
    main_window.registry_startup_enabled = lambda: False
    report = {"passed": False, "checks": [], "error": None}
    window = None

    def check(condition: bool, label: str) -> None:
        if not condition:
            raise AssertionError(label)
        report["checks"].append(label)

    def execute() -> None:
        nonlocal window
        try:
            window = main_window.MainWindow()
            window._show_setup_mode()
            app.processEvents()
            check(window.isVisible(), "native Qt setup visible")
            check(window.window_size_button.isVisible() and window.window_close_button.isVisible(),
                  "setup caption controls visible")
            window.window_size_button.click()
            app.processEvents()
            check(window.isFullScreen() and window.window_close_button.isVisible(),
                  "setup fullscreen retains close and restore controls")
            window.window_size_button.click()
            app.processEvents()
            check(not window.isFullScreen(), "setup restores windowed mode")
            check(not window.avatar_label._frames["idle"].isNull(), "packaged cat asset loads")
            check(window._sound_manager._player is not None, "QtMultimedia backend initializes")
            check(window._sound_manager._chime is not None, "reminder chime loads")
            for label, path in (("teacher voice", config.DEFAULT_FINISH_VOICE_PATH),
                                ("cat sound", config.DEFAULT_CAT_SOUND_PATH),
                                ("bell", config.DEFAULT_BELL_SOUND_PATH)):
                check(Path(config.resource_path(path)).exists(), f"packaged {label} file present")
                check(_decodes_silently(app, config.resource_path(path)), f"packaged {label} decodes")
            check(all(not frame.isNull() for frame in window.avatar_label._frames.values()),
                  "all cat animation frames load")
            output.parent.mkdir(parents=True, exist_ok=True)
            window.grab().save(str(output.with_name("packaged-setup.png")))
            window._start()
            window._end_time = time.monotonic() + 61
            window._tick()
            check(60 < window._remaining_seconds <= 61, "monotonic deadline advances")
            window._pause()
            window._add_time(60)
            remaining = window._remaining_seconds
            window._switch_to_floating()
            app.processEvents()
            check(window._floating_timer.isVisible() and window._paused, "floating mode preserves pause")
            window._floating_timer.set_scale(70)
            window._floating_timer.move(60, 60)
            check(window._floating_timer._scale == 70, "floating scale updates")
            window._floating_timer.grab().save(str(output.with_name("packaged-floating.png")))
            window._restore_floating_to_ring()
            check(window._remaining_seconds == remaining and window._paused, "ring switch preserves remaining time")
            window._toggle_fullscreen()
            app.processEvents()
            check(window.isFullScreen(), "native full screen state")
            check(window.geometry() == window.screen().geometry(), "full screen includes taskbar area")
            check(window._shell_fullscreen_marked, "Windows shell acknowledges full-screen window")
            window.grab().save(str(output.with_name("packaged-fullscreen.png")))
            window._toggle_fullscreen()
            window._collapse_to_cat()
            app.processEvents()
            check(window._collapsed and window.cat_bubble.isVisible() and window._running,
                  "cat form keeps the timer running with a bubble")
            window.grab().save(str(output.with_name("packaged-cat.png")))
            window._expand_from_cat("ring")
            app.processEvents()
            check(window._focus_mode and window.card.isVisible(), "cat form expands back to focus form")
            window._reset()
            check(window.task_input.isVisible() and not window._running, "reset returns to setup")
            report["passed"] = True
        except Exception:
            report["error"] = traceback.format_exc()
        finally:
            if window is not None:
                window._is_quitting = True
                window._tick_timer.stop()
                window._floating_timer.hide()
                window._sound_manager.shutdown()
                window.close()
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            app.exit(0 if report["passed"] else 1)

    QTimer.singleShot(0, execute)
    result = app.exec()
    temp.cleanup()
    return result
