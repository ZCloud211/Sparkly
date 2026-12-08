"""Windows integrations used by the desktop shell."""
from pathlib import Path
import ctypes
from ctypes import wintypes
import subprocess
import sys
import winreg

import win32con
import win32gui

from PySide6.QtGui import QColor
from qframelesswindow.utils.win32_utils import getSystemAccentColor
from qframelesswindow.windows.c_structures import MARGINS

# Keep the Windows registration used by previous versions.
APP_ID = 'Huohua.Douyin.Client'
RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
ACCENT_KEY = r'Software\Microsoft\Windows\CurrentVersion\Explorer\Accent'

_dwm = ctypes.windll.dwmapi
_dwm.DwmDefWindowProc.argtypes = (
    wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, ctypes.POINTER(ctypes.c_ssize_t),
)
_dwm.DwmDefWindowProc.restype = wintypes.BOOL
_dwm.DwmGetWindowAttribute.argtypes = (wintypes.HWND, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD)
_dwm.DwmGetWindowAttribute.restype = ctypes.c_long
_dwm.DwmExtendFrameIntoClientArea.argtypes = (wintypes.HWND, ctypes.POINTER(MARGINS))
_dwm.DwmExtendFrameIntoClientArea.restype = ctypes.c_long


def enable_caption_buttons(hwnd):
    # The frameless widget contributes WS_CAPTION and resize/min/max flags.
    # WS_SYSMENU enables the native caption controls on that extended frame.
    style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
    win32gui.SetWindowLong(hwnd, win32con.GWL_STYLE, (style & ~win32con.WS_POPUP) | win32con.WS_SYSMENU)
    win32gui.SetWindowPos(hwnd, None, 0, 0, 0, 0, win32con.SWP_FRAMECHANGED
                         | win32con.SWP_NOMOVE | win32con.SWP_NOSIZE
                         | win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE)


def extend_caption_frame(hwnd, height):
    _dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(MARGINS(0, 0, height, 0)))


def handle_caption_message(msg):
    result = ctypes.c_ssize_t()
    if _dwm.DwmDefWindowProc(msg.hWnd, msg.message, msg.wParam, msg.lParam, ctypes.byref(result)):
        return result.value
    return None


def caption_button_bounds(hwnd):
    # DWMWA_CAPTION_BUTTON_BOUNDS is relative to the outer window rectangle.
    bounds = wintypes.RECT()
    if _dwm.DwmGetWindowAttribute(hwnd, 5, ctypes.byref(bounds), ctypes.sizeof(bounds)) != 0:
        return None
    if bounds.right <= bounds.left or bounds.bottom <= bounds.top:
        return None
    x, y, _, _ = win32gui.GetWindowRect(hwnd)
    left, top = win32gui.ScreenToClient(hwnd, (x + bounds.left, y + bounds.top))
    return left, top, bounds.right - bounds.left, bounds.bottom - bounds.top


def windows_accent_color():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ACCENT_KEY) as key:
            value, _ = winreg.QueryValueEx(key, 'AccentColorMenu')
        return QColor(value & 0xff, (value >> 8) & 0xff, (value >> 16) & 0xff)
    except OSError:
        color = getSystemAccentColor()
        return color if color.isValid() else QColor('#FF5722')


def use_app_id():
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)


def use_rounded_corners(window):
    # DWMWA_WINDOW_CORNER_PREFERENCE + DWMWCP_ROUND.
    preference = ctypes.c_int(2)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(
        ctypes.c_void_p(int(window.winId())), 33, ctypes.byref(preference), ctypes.sizeof(preference)
    )


def set_startup(enabled):
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            if getattr(sys, 'frozen', False):
                command = [sys.executable, '--tray']
            else:
                pythonw = Path(sys.executable).with_name('pythonw.exe')
                project = Path(__file__).resolve().parents[2]
                command = [
                    str(pythonw if pythonw.exists() else sys.executable),
                    '-c',
                    'import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); '
                    'runpy.run_module("sparkly", run_name="__main__", alter_sys=True)',
                    str(project),
                    '--tray',
                ]
            winreg.SetValueEx(key, APP_ID, 0, winreg.REG_SZ, subprocess.list2cmdline(command))
        else:
            try:
                winreg.DeleteValue(key, APP_ID)
            except FileNotFoundError:
                pass


def show_toast(summary, icon_path):
    from windows_toasts import InteractableWindowsToaster, Toast
    from windows_toasts.register_hkey_aumid import register_hkey

    register_hkey(APP_ID, '火花', icon_path)
    toast = Toast()
    toast.text_fields = ['续火任务完成', summary]
    InteractableWindowsToaster('火花', APP_ID).show_toast(toast)
