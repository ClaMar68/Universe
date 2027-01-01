import ctypes
from ctypes.util import find_library
import os
import sys
from time import perf_counter
from uuid import UUID


DISPLAY_STATUS_GUID = UUID("2B84C20E-AD23-4DDF-93DB-05FFBD7EFCA5").bytes_le


def display_off_value(value):
    if value in (0, 1, 2):
        return value == 0
    return None


class X11DisplayState:
    def __init__(self):
        self.display = None
        name = os.environ.get("DISPLAY")
        if not name:
            raise OSError("no X11 display")
        self.x11 = ctypes.CDLL(find_library("X11") or "libX11.so.6")
        self.xext = ctypes.CDLL(find_library("Xext") or "libXext.so.6")
        self.x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        self.x11.XOpenDisplay.restype = ctypes.c_void_p
        self.x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
        self.x11.XCloseDisplay.restype = ctypes.c_int
        self.xext.DPMSQueryExtension.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]
        self.xext.DPMSQueryExtension.restype = ctypes.c_int
        self.xext.DPMSCapable.argtypes = [ctypes.c_void_p]
        self.xext.DPMSCapable.restype = ctypes.c_int
        self.xext.DPMSInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ushort), ctypes.POINTER(ctypes.c_ubyte)]
        self.xext.DPMSInfo.restype = ctypes.c_int
        self.display = self.x11.XOpenDisplay(name.encode())
        if not self.display:
            raise OSError("X11 display unavailable")
        event, error = ctypes.c_int(), ctypes.c_int()
        if not self.xext.DPMSQueryExtension(self.display, ctypes.byref(event), ctypes.byref(error)) or not self.xext.DPMSCapable(self.display):
            self.close()
            raise OSError("X11 display does not support DPMS")

    def off(self):
        if not self.display:
            return False
        level, enabled = ctypes.c_ushort(), ctypes.c_ubyte()
        ok = self.xext.DPMSInfo(self.display, ctypes.byref(level), ctypes.byref(enabled))
        return bool(ok and enabled.value and level.value in (1, 2, 3))

    def close(self):
        if self.display:
            self.x11.XCloseDisplay(self.display)
            self.display = None


class WindowsDisplayState:
    def __init__(self, window):
        from ctypes import wintypes
        self._off = False
        self._installed = False
        self._notification = None
        self._hwnd = window.getWindowHandle().getIntHandle()
        if not self._hwnd:
            raise OSError("no native Windows window")
        user = self._user = ctypes.WinDLL("user32", use_last_error=True)
        common = self._common = ctypes.WinDLL("comctl32", use_last_error=True)
        callback_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                                          ctypes.c_size_t, ctypes.c_ssize_t,
                                          ctypes.c_size_t, ctypes.c_size_t)
        common.SetWindowSubclass.argtypes = [wintypes.HWND, callback_type, ctypes.c_size_t, ctypes.c_size_t]
        common.SetWindowSubclass.restype = wintypes.BOOL
        common.RemoveWindowSubclass.argtypes = [wintypes.HWND, callback_type, ctypes.c_size_t]
        common.RemoveWindowSubclass.restype = wintypes.BOOL
        common.DefSubclassProc.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
        common.DefSubclassProc.restype = ctypes.c_ssize_t
        user.RegisterPowerSettingNotification.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.DWORD]
        user.RegisterPowerSettingNotification.restype = wintypes.HANDLE
        user.UnregisterPowerSettingNotification.argtypes = [wintypes.HANDLE]
        user.UnregisterPowerSettingNotification.restype = wintypes.BOOL
        self._callback = callback_type(self._message)
        self._identifier = id(self)
        if not common.SetWindowSubclass(self._hwnd, self._callback, self._identifier, 0):
            raise OSError("Windows display notification hook unavailable")
        self._installed = True
        guid = (ctypes.c_ubyte * 16).from_buffer_copy(DISPLAY_STATUS_GUID)
        self._notification = user.RegisterPowerSettingNotification(self._hwnd, ctypes.byref(guid), 0)
        if not self._notification:
            self.close()
            raise OSError("Windows display notification registration failed")

    def _message(self, hwnd, message, wparam, lparam, identifier, data):
        if message == 0x0218 and wparam == 0x8013 and lparam:
            header = ctypes.string_at(lparam, 20)
            if header[:16] == DISPLAY_STATUS_GUID and int.from_bytes(header[16:20], "little") >= 4:
                status = display_off_value(int.from_bytes(ctypes.string_at(lparam+20, 4), "little"))
                if status is not None:
                    self._off = status
        elif message == 0x0082:
            self.close()
        return self._common.DefSubclassProc(hwnd, message, wparam, lparam)

    def off(self):
        return self._off

    def close(self):
        if self._notification:
            self._user.UnregisterPowerSettingNotification(self._notification)
            self._notification = None
        if self._installed:
            self._common.RemoveWindowSubclass(self._hwnd, self._callback, self._identifier)
            self._installed = False


def monitor_for(window):
    if not hasattr(window, "getProperties"):
        return None
    try:
        if sys.platform == "win32":
            return WindowsDisplayState(window)
        if sys.platform.startswith("linux") and os.environ.get("DISPLAY"):
            return X11DisplayState()
    except (OSError, AttributeError, ValueError) as error:
        print(f"Genesis | Automatic display standby unavailable: {error}; F9 and minimize remain available.", flush=True)
    return None


class GraphicsStandby:
    def __init__(self, window, monitor=None, detect=True):
        self.window = window
        self.monitor = monitor if monitor is not None else (monitor_for(window) if detect else None)
        self.manual = False
        self.sleeping = False
        self.reason = ""
        self._monitor_off = False
        self._next_poll = 0.

    def toggle(self):
        self.manual = not self.manual

    def update(self, now=None):
        now = perf_counter() if now is None else now
        if now >= self._next_poll:
            self._next_poll = now + .5
            self._monitor_off = bool(self.monitor.off()) if self.monitor is not None else False
        minimized = bool(self.window.getProperties().getMinimized()) if hasattr(self.window, "getProperties") else False
        self.reason = "manual (F9)" if self.manual else "minimized" if minimized else "display standby" if self._monitor_off else ""
        sleeping = bool(self.reason)
        if sleeping == self.sleeping:
            return False
        self.window.setActive(not sleeping)
        self.sleeping = sleeping
        return True

    def close(self):
        if self.monitor is not None:
            self.monitor.close()
            self.monitor = None
