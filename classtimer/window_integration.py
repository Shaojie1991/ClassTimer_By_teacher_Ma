"""Windows shell integration limited to our own application window."""
import sys


def mark_fullscreen(hwnd: int, enabled: bool) -> bool:
    """Tell Explorer this is a full-screen window; never hide/change the taskbar itself.

    https://learn.microsoft.com/windows/win32/api/shobjidl_core/nf-shobjidl_core-itaskbarlist2-markfullscreenwindow
    """
    if not sys.platform.startswith("win"):
        return True
    import ctypes
    from ctypes import wintypes
    from uuid import UUID

    class GUID(ctypes.Structure):
        _fields_ = [("data1", wintypes.DWORD), ("data2", wintypes.WORD),
                    ("data3", wintypes.WORD), ("data4", ctypes.c_ubyte * 8)]

    ole = ctypes.OleDLL("ole32")
    ole.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    ole.CoInitializeEx.restype = ctypes.c_long
    ole.CoCreateInstance.argtypes = [ctypes.POINTER(GUID), ctypes.c_void_p, wintypes.DWORD,
                                    ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)]
    ole.CoCreateInstance.restype = ctypes.c_long
    interface = ctypes.c_void_p()
    initialized = False
    try:
        try:
            initialized = ole.CoInitializeEx(None, 2) >= 0
        except OSError:
            # Qt may already have initialized this thread in a different COM mode.
            pass
        clsid = GUID.from_buffer_copy(UUID("56FDF344-FD6D-11D0-958A-006097C9A090").bytes_le)
        iid = GUID.from_buffer_copy(UUID("602D4995-B13A-429B-A66E-1935E44F4317").bytes_le)
        ole.CoCreateInstance(ctypes.byref(clsid), None, 1, ctypes.byref(iid), ctypes.byref(interface))
        if not interface:
            return False
        vtable = ctypes.cast(interface, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        hr_init = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(vtable[3])
        if hr_init(interface) < 0:
            return False
        mark = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wintypes.HWND, wintypes.BOOL)(vtable[8])
        return mark(interface, hwnd, enabled) >= 0
    except (OSError, ValueError):
        return False
    finally:
        if interface:
            vtable = ctypes.cast(interface, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(vtable[2])(interface)
        if initialized:
            ole.CoUninitialize()


def _colorref(hex_color: str) -> int:
    value = hex_color.lstrip("#")
    red, green, blue = int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
    return red | (green << 8) | (blue << 16)


def set_title_bar_colors(hwnd: int, dark: bool, caption: str, text: str) -> bool:
    """Colour our own window's native title bar to match the app theme.

    Dark mode works on Windows 10 20H1+; the exact caption / text / border
    colours need Windows 11. Unsupported attributes are simply ignored.
    https://learn.microsoft.com/windows/win32/api/dwmapi/ne-dwmapi-dwmwindowattribute
    """
    if not sys.platform.startswith("win") or not hwnd:
        return False
    import ctypes
    from ctypes import wintypes

    try:
        dwm = ctypes.WinDLL("dwmapi")
    except OSError:
        return False
    dwm.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    dwm.DwmSetWindowAttribute.restype = ctypes.c_long

    def set_attribute(attribute: int, value: int) -> bool:
        data = ctypes.c_int(value)
        return dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(data), ctypes.sizeof(data)) >= 0

    dark_ok = set_attribute(20, int(dark)) or set_attribute(19, int(dark))  # USE_IMMERSIVE_DARK_MODE
    caption_ok = set_attribute(35, _colorref(caption))  # CAPTION_COLOR (Windows 11)
    set_attribute(34, _colorref(caption))  # BORDER_COLOR
    set_attribute(36, _colorref(text))  # TEXT_COLOR
    return dark_ok or caption_ok
