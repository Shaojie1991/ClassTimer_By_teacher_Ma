"""Interactive QA instance with throwaway settings and no single-instance conflict."""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from classtimer import config
from classtimer.app import _load_application_fonts
from classtimer.main_window import MainWindow
app = QApplication([])
app.setQuitOnLastWindowClosed(False)
_load_application_fonts(app)
with tempfile.TemporaryDirectory() as directory, patch.object(config, "_config_dir", return_value=Path(directory)), patch("classtimer.main_window.registry_startup_enabled", return_value=False):
    window = MainWindow()
    window.setWindowTitle("ClassTimer V2 · UI Test")
    window._show_setup_mode()
    window.task_input.setText("界面测试")
    sys.exit(app.exec())
