from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QStandardPaths

APP_NAME = "ClassTimer"
CONFIG_FILE = "settings.json"
DEFAULT_THEME = "light"
DEFAULT_VOLUME_PERCENT = 100
DEFAULT_STARTUP_ENABLED = False
DEFAULT_FINISH_IMAGE_PATH = "assets/pet_anim/idle.png"
DEFAULT_FINISH_VOICE_PATH = "assets/teacher_ma_voice.m4a"
DEFAULT_CAT_SOUND_PATH = "assets/cat.mp3"
DEFAULT_BELL_SOUND_PATH = "assets/chime.wav"
DEFAULT_FINISH_SOUND_MODE = "teacher"
FINISH_SOUND_MODES = {"teacher", "cat", "bell", "silent"}
TIMER_MODES = ("countdown", "stopwatch", "sequence")
# The three display forms, shown to the user as 专注 / 悬浮 / 小猫.
DISPLAY_MODES = ("ring", "floating", "cat")
FINISH_ACTIONS = ("pet", "overtime")
WARN_MINUTE_CHOICES = (0, 1, 2, 3, 5)
DEFAULT_PRESETS = [3, 5, 8, 10]
DEFAULT_SEQUENCE = [
    {"name": "独立思考", "seconds": 180},
    {"name": "小组讨论", "seconds": 300},
    {"name": "展示分享", "seconds": 120},
]
MAX_PRESETS = 6
MAX_STAGES = 8


def resource_path(relative_path: str) -> str:
    base_path = getattr(sys, "_MEIPASS", None)
    if base_path:
        return os.path.join(str(base_path), relative_path)
    base_dir = Path(__file__).resolve().parents[1]
    return str(base_dir / relative_path)


def configured_resource_path(path_value: str) -> str:
    if not path_value:
        return ""
    path = Path(path_value).expanduser()
    if path.is_absolute():
        return str(path)
    return resource_path(path_value)


def _config_dir() -> Path:
    location = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppConfigLocation
    )
    if location:
        return Path(location)
    return Path.home() / "AppData" / "Local" / APP_NAME


def _config_path() -> Path:
    return _config_dir() / CONFIG_FILE


def _load_config() -> dict:
    path = _config_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_config(data: dict) -> bool:
    path = _config_path()
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # A power loss must not truncate the user's only settings file.
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix="settings-", suffix=".tmp", delete=False) as stream:
            temporary = stream.name
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        return True
    except OSError:
        return False
    finally:
        if temporary and os.path.exists(temporary):
            try:
                os.unlink(temporary)
            except OSError:
                pass


def _bounded_int(value, default: int, low: int, high: int) -> int:
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError, OverflowError):
        return default


def load_preferences() -> dict:
    data = _load_config()
    recent = data.get("recent_timers", [])
    if not isinstance(recent, list):
        recent = []
    recent = [{"seconds": _bounded_int(item.get("seconds"), 300, 1, 59999),
               "name": str(item.get("name", ""))[:24]} for item in recent[:4] if isinstance(item, dict)]
    position = data.get("floating_position")
    if not (isinstance(position, list) and len(position) == 2
            and all(type(v) is int and abs(v) < 100000 for v in position)):
        position = None
    presets = data.get("presets")
    presets = (sorted({_bounded_int(v, 0, 0, 999) for v in presets} - {0})[:MAX_PRESETS]
               if isinstance(presets, list) else [])
    if not presets:
        presets = list(DEFAULT_PRESETS)
    cat_anchor = data.get("cat_anchor")
    if not (isinstance(cat_anchor, list) and len(cat_anchor) == 2
            and all(type(v) is int and abs(v) < 100000 for v in cat_anchor)):
        cat_anchor = None
    return {
        "last_seconds": _bounded_int(data.get("last_seconds"), 300, 1, 59999),
        "timer_mode": data.get("timer_mode") if data.get("timer_mode") in TIMER_MODES else "countdown",
        "presets": presets,
        "sequence": parse_sequence(data.get("sequence")),
        "warn_minutes": data.get("warn_minutes") if type(data.get("warn_minutes")) is int and data.get("warn_minutes") in WARN_MINUTE_CHOICES else 1,
        "color_alert": data.get("color_alert", True) is not False,
        "finish_action": data.get("finish_action") if data.get("finish_action") in FINISH_ACTIONS else "pet",
        "show_clock": data.get("show_clock", True) is not False,
        "finish_flash": data.get("finish_flash", True) is not False,
        "task_name": str(data.get("task_name", ""))[:24],
        "display_mode": data.get("display_mode") if data.get("display_mode") in DISPLAY_MODES else "ring",
        "cat_scale": _bounded_int(data.get("cat_scale"), 300, 100, 500),
        "cat_anchor": cat_anchor,
        "floating_scale": _bounded_int(data.get("floating_scale"), 125, 60, 250),
        "floating_position": position,
        "motion_enabled": data.get("motion_enabled", True) is not False,
        "recent_timers": recent,
    }


def parse_sequence(value) -> list[dict]:
    """Return a safe list of classroom stages, falling back to the default flow."""
    stages = []
    if isinstance(value, list):
        for item in value[:MAX_STAGES]:
            if not isinstance(item, dict):
                continue
            seconds = _bounded_int(item.get("seconds"), 0, 0, 59999)
            if seconds <= 0:
                continue
            name = str(item.get("name", "")).strip()[:12] or f"环节 {len(stages) + 1}"
            stages.append({"name": name, "seconds": seconds})
    return stages or [dict(stage) for stage in DEFAULT_SEQUENCE]


def parse_presets(text: str) -> list[int]:
    """Parse "3, 5, 8" / "3 5 8" / "3，5，8" into sorted unique minute presets."""
    values = set()
    for part in text.replace("，", ",").replace("、", ",").replace(" ", ",").split(","):
        part = part.strip()
        if part.isdigit() and 0 < int(part) <= 999:
            values.add(int(part))
    return sorted(values)[:MAX_PRESETS]


def save_preferences(**values) -> bool:
    data = _load_config()
    data.update(values)
    return _save_config(data)


def load_theme_name() -> str:
    data = _load_config()
    theme = data.get("theme")
    return theme if theme in ("light", "dark") else DEFAULT_THEME


def save_theme_name(theme_name: str) -> None:
    if theme_name not in {"light", "dark"}:
        theme_name = DEFAULT_THEME
    data = _load_config()
    data["theme"] = theme_name
    _save_config(data)


def load_volume_percent() -> int:
    data = _load_config()
    try:
        value = int(data.get("volume_percent", DEFAULT_VOLUME_PERCENT))
    except (TypeError, ValueError, OverflowError):
        return DEFAULT_VOLUME_PERCENT
    return max(0, min(100, value))


def save_volume_percent(volume_percent: int) -> None:
    data = _load_config()
    data["volume_percent"] = max(0, min(100, int(volume_percent)))
    _save_config(data)


def load_startup_enabled() -> bool:
    data = _load_config()
    value = data.get("startup_enabled", DEFAULT_STARTUP_ENABLED)
    return bool(value)


def save_startup_enabled(enabled: bool) -> None:
    data = _load_config()
    data["startup_enabled"] = bool(enabled)
    _save_config(data)


def load_finish_image_path() -> str:
    data = _load_config()
    value = data.get("finish_image_path", DEFAULT_FINISH_IMAGE_PATH)
    return value if isinstance(value, str) and value.strip() else DEFAULT_FINISH_IMAGE_PATH


def save_finish_image_path(path_value: str) -> None:
    data = _load_config()
    data["finish_image_path"] = path_value
    _save_config(data)


def load_finish_voice_path() -> str:
    data = _load_config()
    value = data.get("finish_voice_path", DEFAULT_FINISH_VOICE_PATH)
    return value if isinstance(value, str) and value.strip() else DEFAULT_FINISH_VOICE_PATH


def save_finish_voice_path(path_value: str) -> None:
    data = _load_config()
    data["finish_voice_path"] = path_value
    _save_config(data)


def load_cat_sound_path() -> str:
    data = _load_config()
    value = data.get("cat_sound_path", DEFAULT_CAT_SOUND_PATH)
    return value if isinstance(value, str) and value.strip() else DEFAULT_CAT_SOUND_PATH


def save_cat_sound_path(path_value: str) -> None:
    data = _load_config()
    data["cat_sound_path"] = path_value
    _save_config(data)


def load_bell_sound_path() -> str:
    return DEFAULT_BELL_SOUND_PATH


def load_finish_sound_mode() -> str:
    data = _load_config()
    value = data.get("finish_sound_mode", DEFAULT_FINISH_SOUND_MODE)
    return value if isinstance(value, str) and value in FINISH_SOUND_MODES else DEFAULT_FINISH_SOUND_MODE


def save_finish_sound_mode(mode: str) -> None:
    if mode not in FINISH_SOUND_MODES:
        mode = DEFAULT_FINISH_SOUND_MODE
    data = _load_config()
    data["finish_sound_mode"] = mode
    _save_config(data)
