from __future__ import annotations

import sys
from pathlib import Path

from .config import (
    load_startup_enabled as load_startup_enabled_config,
    save_startup_enabled,
)

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "ClassTimer_By_teacher_Ma"


def _quote(path: str) -> str:
    escaped = path.replace('"', r'\"')
    return f'"{escaped}"'


def startup_command() -> str:
    if getattr(sys, "frozen", False):
        return _quote(sys.executable)

    project_root = Path(__file__).resolve().parents[1]
    main_path = project_root / "main.py"
    return f"{_quote(sys.executable)} {_quote(str(main_path))}"


def _open_run_key(access: int):
    import winreg

    return winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER,
        RUN_KEY_PATH,
        0,
        access,
    )


def registry_startup_enabled() -> bool:
    if not sys.platform.startswith("win"):
        return load_startup_enabled_config()

    try:
        import winreg

        with _open_run_key(winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, RUN_VALUE_NAME)
        return True
    except FileNotFoundError:
        return False
    except OSError:
        return load_startup_enabled_config()


def set_registry_startup_enabled(enabled: bool) -> None:
    if not sys.platform.startswith("win"):
        save_startup_enabled(False)
        return

    import winreg

    with _open_run_key(winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(
                key,
                RUN_VALUE_NAME,
                0,
                winreg.REG_SZ,
                startup_command(),
            )
        else:
            try:
                winreg.DeleteValue(key, RUN_VALUE_NAME)
            except FileNotFoundError:
                pass

    save_startup_enabled(enabled)
