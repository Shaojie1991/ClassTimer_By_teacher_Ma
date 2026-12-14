from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QFont, QFontDatabase, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from .config import resource_path
from .main_window import MainWindow

SINGLE_INSTANCE_SERVER_NAME = "ClassTimer_By_teacher_Ma_SingleInstance_v2"
SINGLE_INSTANCE_MUTEX_NAME = "Local\\ClassTimer_By_teacher_Ma_Mutex_v1"


def _load_application_fonts(app: QApplication) -> None:
    font_paths = [
        Path("C:/Windows/Fonts/msyh.ttc"),
        Path("C:/Windows/Fonts/msyhbd.ttc"),
        Path("C:/Windows/Fonts/segoeui.ttf"),
        Path("C:/Windows/Fonts/segoeuib.ttf"),
    ]
    preferred_family = "Microsoft YaHei UI"
    for font_path in font_paths:
        if font_path.exists():
            QFontDatabase.addApplicationFont(str(font_path))
    app.setFont(QFont(preferred_family, 10))


def _notify_existing_instance() -> bool:
    socket = QLocalSocket()
    socket.connectToServer(SINGLE_INSTANCE_SERVER_NAME)
    if not socket.waitForConnected(250):
        return False

    socket.write(QByteArray(b"activate"))
    socket.flush()
    socket.waitForBytesWritten(250)
    socket.disconnectFromServer()
    return True


def _create_single_instance_server(window: MainWindow) -> QLocalServer | None:
    server = QLocalServer(window)
    if not server.listen(SINGLE_INSTANCE_SERVER_NAME):
        QLocalServer.removeServer(SINGLE_INSTANCE_SERVER_NAME)
        if not server.listen(SINGLE_INSTANCE_SERVER_NAME):
            return None

    def handle_new_connection() -> None:
        while server.hasPendingConnections():
            connection = server.nextPendingConnection()
            if connection is not None:
                connection.disconnectFromServer()
        window.activate_from_secondary_instance()

    server.newConnection.connect(handle_new_connection)
    return server


def _acquire_single_instance_mutex():
    if not sys.platform.startswith("win"):
        return object()

    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = (
        wintypes.LPVOID,
        wintypes.BOOL,
        wintypes.LPCWSTR,
    )
    kernel32.CreateMutexW.restype = wintypes.HANDLE

    handle = kernel32.CreateMutexW(None, False, SINGLE_INSTANCE_MUTEX_NAME)
    if not handle:
        return None

    error_already_exists = 183
    if ctypes.get_last_error() == error_already_exists:
        kernel32.CloseHandle(handle)
        return None

    return handle


def run() -> int:
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "1")

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    if len(sys.argv) == 3 and sys.argv[1] == "--diagnose":
        from .diagnostics import run_diagnostics
        return run_diagnostics(Path(sys.argv[2]))

    mutex_handle = _acquire_single_instance_mutex()
    if mutex_handle is None:
        _notify_existing_instance()
        return 0

    app = QApplication(sys.argv)
    app.setApplicationName("ClassTimer")
    app.setOrganizationName("teacher-ma")
    app._classtimer_single_instance_mutex = mutex_handle
    app.setWindowIcon(QIcon(resource_path("assets/app_icon.ico")))
    _load_application_fonts(app)

    window = MainWindow()
    window.setWindowIcon(app.windowIcon())
    app._classtimer_single_instance_server = _create_single_instance_server(window)
    window.show()
    window.center_on_screen()
    if "--show" in sys.argv:
        window._show_setup_mode()
    return app.exec()
