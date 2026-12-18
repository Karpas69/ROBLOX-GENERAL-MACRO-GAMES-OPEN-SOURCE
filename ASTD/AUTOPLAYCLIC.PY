"""
All Star Tower Defense (Roblox) AFK helper, v2.0.

What it does
    - Turns Auto Battle back on: clicks the red dot next to "Auto Battle" when it turns off.
    - Confirms the "spend 20 gems" continue popup, up to a limit per session (protects your gems).
    - Clicks only while Roblox is the active window (never in Discord or the browser).
    - Works fullscreen or windowed, on any monitor.
    - Anti-idle: a tiny mouse nudge every few minutes, so Roblox does not kick you after 20 idle minutes.
    - Auto-reconnect (optional): teach it the Reconnect button once with F10; after that it clicks
      the button by itself when Roblox disconnects.

How to run
    Double-click INICIAR_ASTD.bat, or:  python AUTOPLAYCLIC.PY
    Options: --max-confirms N   --no-anti-idle   --forget-reconnect   --seconds N

Hotkeys
    F8 pause/resume  |  F9 exit  |  F10 teach the Reconnect button (while the disconnect screen is open)

Requirements
    Windows, Python 3.8+ and:  pip install opencv-python numpy mss pydirectinput keyboard
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import sys
import time
import traceback


def wait_for_enter(message: str = "Press Enter to close...") -> None:
    """Keeps a double-clicked console window open so the message can be read."""
    try:
        if sys.stdin is not None and sys.stdin.isatty():
            input(message)
    except (EOFError, OSError):
        pass


try:
    import cv2
    import keyboard
    import mss
    import numpy as np
    import pydirectinput
except ImportError as missing:
    print(f"Missing Python library: {missing.name}")
    print("Install everything with this command, then open the macro again:")
    print("    pip install opencv-python numpy mss pydirectinput keyboard")
    wait_for_enter()
    sys.exit(1)

pydirectinput.PAUSE = 0
pydirectinput.FAILSAFE = False

VERSION = "2.0"

# =============================================================================
# SETTINGS (safe to tweak)
# =============================================================================
DELAY_AUTO_BATTLE = 5.0  # seconds the red Auto Battle dot must stay before it is clicked
DELAY_CONFIRM = 5.0  # seconds the gem popup must stay before it is confirmed
CHECK_INTERVAL = 0.25  # seconds between screen checks
WAIT_AFTER_AUTO_BATTLE = 0.60
WAIT_AFTER_CONFIRM = 1.20

# Gem protection: at most this many "spend 20 gems" popups are confirmed per session.
MAX_GEM_CONFIRMS = 10  # 10 x 20 = 200 gems; 0 = never confirm
GEMS_PER_CONFIRM = 20

# Roblox kicks players after 20 minutes without mouse or keyboard input.
ANTI_IDLE_MINUTES = 10.0  # a tiny mouse nudge after this many minutes without clicks; 0 = off
ANTI_IDLE_KEY = None  # also press this key in the nudge, e.g. "space", if the mouse nudge is not enough

# Auto-reconnect: press F10 once with the mouse over the Reconnect button of the disconnect screen.
AUTO_RECONNECT = True
DELAY_RECONNECT = 5.0  # seconds the disconnect screen must stay before Reconnect is clicked
WAIT_AFTER_RECONNECT = 15.0  # the game needs time to load again
MAX_RECONNECTS = 5  # per session
RECONNECT_MATCH = 0.75  # how similar (0 to 1) the screen must be to the saved button picture

REQUIRE_ROBLOX_FOCUS = True  # never click into Discord, the browser, etc.
WINDOW_REFRESH_S = 1.0
SAVE_DEBUG = False  # True = save a picture of every click (debug_*.png in this folder)

CONFIG_FILE_NAME = "astd_config.json"
RECONNECT_IMAGE_NAME = "astd_reconnect_button.png"

IS_WINDOWS = os.name == "nt"


# =============================================================================
# Windows helpers (Roblox window, focus, mouse position)
# =============================================================================
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_SM_XVIRTUALSCREEN, _SM_YVIRTUALSCREEN, _SM_CXVIRTUALSCREEN, _SM_CYVIRTUALSCREEN = 76, 77, 78, 79
_INPUT_MOUSE = 0
_MOUSEEVENTF_MOVE = 0x0001
_MOUSEEVENTF_VIRTUALDESK = 0x4000
_MOUSEEVENTF_ABSOLUTE = 0x8000

if IS_WINDOWS:
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    _user32.GetForegroundWindow.restype = wintypes.HWND
    _user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    _user32.FindWindowW.restype = wintypes.HWND
    _user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    _user32.GetWindowTextLengthW.restype = ctypes.c_int
    _user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetWindowTextW.restype = ctypes.c_int
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]
    _user32.IsWindowVisible.restype = wintypes.BOOL
    _user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    _user32.GetClientRect.restype = wintypes.BOOL
    _user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    _user32.ClientToScreen.restype = wintypes.BOOL
    _user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    _user32.GetCursorPos.restype = wintypes.BOOL
    _user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    _user32.GetSystemMetrics.restype = ctypes.c_int
    _WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    _user32.EnumWindows.argtypes = [_WNDENUMPROC, wintypes.LPARAM]
    _user32.EnumWindows.restype = wintypes.BOOL
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    _kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    class _HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT), ("hi", _HARDWAREINPUT)]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("union", _INPUTUNION)]

    _user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
    _user32.SendInput.restype = wintypes.UINT


def set_dpi_aware() -> None:
    """Real pixel coordinates, also with Windows display scaling (125%, 150%)."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def window_title(hwnd) -> str:
    length = _user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buffer = ctypes.create_unicode_buffer(length + 1)
    _user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value


def window_process_name(hwnd) -> str:
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return ""
    handle = _kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(1024)
        buffer = ctypes.create_unicode_buffer(size.value)
        if _kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return os.path.basename(buffer.value).lower()
        return ""
    finally:
        _kernel32.CloseHandle(handle)


_roblox_window_cache: dict = {}


def is_roblox_window(hwnd) -> bool:
    """True for the Roblox game window (never Roblox Studio)."""
    if not hwnd:
        return False
    cached = _roblox_window_cache.get(hwnd)
    if cached is not None:
        return cached
    process = window_process_name(hwnd)
    if "studio" in process:
        result = False
    elif process.startswith("robloxplayer"):
        result = True
    else:
        result = window_title(hwnd) == "Roblox"
    if len(_roblox_window_cache) > 256:
        _roblox_window_cache.clear()
    _roblox_window_cache[hwnd] = result
    return result


def foreground_is_roblox() -> bool:
    return is_roblox_window(_user32.GetForegroundWindow())


def window_client_region(hwnd):
    """Screen rectangle of the window's inside area (without borders), or None."""
    rect = wintypes.RECT()
    if not _user32.GetClientRect(hwnd, ctypes.byref(rect)):
        return None
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width < 320 or height < 240:
        return None
    origin = wintypes.POINT(0, 0)
    if not _user32.ClientToScreen(hwnd, ctypes.byref(origin)):
        return None
    return {"left": int(origin.x), "top": int(origin.y), "width": int(width), "height": int(height)}


def find_roblox_window():
    hwnd = _user32.FindWindowW(None, "Roblox")
    if hwnd and _user32.IsWindowVisible(hwnd) and is_roblox_window(hwnd):
        return hwnd
    found = []

    def collect(handle, _lparam):
        if _user32.IsWindowVisible(handle) and window_process_name(handle).startswith("robloxplayer"):
            found.append(handle)
        return True

    _user32.EnumWindows(_WNDENUMPROC(collect), 0)
    best, best_area = None, 0
    for handle in found:
        region = window_client_region(handle)
        if region and region["width"] * region["height"] > best_area:
            best, best_area = handle, region["width"] * region["height"]
    return best


def get_cursor_pos():
    point = wintypes.POINT()
    if not _user32.GetCursorPos(ctypes.byref(point)):
        return None
    return int(point.x), int(point.y)


def virtual_desktop():
    """(left, top, width, height) of all monitors together, in pixels."""
    return tuple(
        int(_user32.GetSystemMetrics(index))
        for index in (_SM_XVIRTUALSCREEN, _SM_YVIRTUALSCREEN, _SM_CXVIRTUALSCREEN, _SM_CYVIRTUALSCREEN)
    )


def to_absolute(x: int, y: int, desktop) -> tuple:
    """Screen pixel -> the 0..65535 scale of an absolute mouse move over all monitors (Windows SendInput)."""
    left, top, width, height = desktop
    # The +1 makes Windows land on the pixel itself, not on the one before it (same as pydirectinput)
    ax = ((int(x) - left) * 65536) // max(1, width) + 1
    ay = ((int(y) - top) * 65536) // max(1, height) + 1
    return min(65535, max(0, ax)), min(65535, max(0, ay))


def move_mouse_to(x: int, y: int) -> bool:
    """A real mouse move to screen pixel (x, y), on any monitor: the kind of move Roblox registers."""
    ax, ay = to_absolute(x, y, virtual_desktop())
    event = _INPUT(type=_INPUT_MOUSE)
    event.union.mi = _MOUSEINPUT(ax, ay, 0, _MOUSEEVENTF_MOVE | _MOUSEEVENTF_ABSOLUTE | _MOUSEEVENTF_VIRTUALDESK, 0, 0)
    return _user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(_INPUT)) == 1


# =============================================================================
# Images
# =============================================================================
def open_screen_capture():
    """mss.MSS on new versions of the library, mss.mss on old ones."""
    factory = getattr(mss, "MSS", None) or mss.mss
    return factory()


def read_image(path):
    """cv2.imread that also works with accents and other special characters in the path."""
    try:
        data = np.fromfile(path, dtype=np.uint8)
    except OSError:
        return None
    if data.size == 0:
        return None
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def write_image(path, image) -> bool:
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        return False
    try:
        encoded.tofile(path)
    except OSError:
        return False
    return True


def load_config(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_config(path: str, data: dict) -> None:
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
    except OSError:
        pass


# =============================================================================
# Finding the game buttons (sizes are shares of the Roblox window, so any resolution works)
# =============================================================================
def find_confirm_button(img, w: int, h: int):
    """The dark "Want to spend 20 gems" popup: returns the center of its green Confirm button, or None."""
    tx1, tx2 = int(w * 0.36), int(w * 0.64)
    ty1, ty2 = int(h * 0.42), int(h * 0.49)
    top = img[ty1:ty2, tx1:tx2].astype(np.int16)
    if top.size == 0:
        return None
    b, g, r = top[:, :, 0], top[:, :, 1], top[:, :, 2]
    dark_share = np.mean((b < 55) & (g < 55) & (r < 55))
    purple_pixels = np.sum((b > 165) & (r > 115) & ((b - g) > 35))
    if dark_share < 0.35 or purple_pixels < 40:
        return None

    gx1, gx2 = int(w * 0.49), int(w * 0.64)
    gy1, gy2 = int(h * 0.49), int(h * 0.60)
    area = img[gy1:gy2, gx1:gx2].astype(np.int16)
    b, g, r = area[:, :, 0], area[:, :, 1], area[:, :, 2]
    green = ((g > 180) & ((g - r) > 45) & ((g - b) > 45)).astype(np.uint8) * 255
    contours, _ = cv2.findContours(green, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    biggest = max(contours, key=cv2.contourArea)
    x, y, cw, ch = cv2.boundingRect(biggest)
    if cw >= int(w * 0.04) and ch >= int(h * 0.025):
        return (gx1 + x + cw // 2, gy1 + y + ch // 2)
    return None


def find_auto_battle_dot(img, w: int, h: int):
    """The red dot next to "Auto Battle" (bottom left, Auto Battle is off): returns its center, or None."""
    rx1, rx2 = int(w * 0.14), int(w * 0.24)
    ry1, ry2 = int(h * 0.74), int(h * 0.86)
    area = img[ry1:ry2, rx1:rx2].astype(np.int16)
    if area.size == 0:
        return None
    b, g, r = area[:, :, 0], area[:, :, 1], area[:, :, 2]
    red = ((r > 165) & ((r - g) > 70) & ((r - b) > 70)).astype(np.uint8) * 255
    contours, _ = cv2.findContours(red, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    smallest = max(12, int(h * 0.020))
    largest = int(h * 0.065)
    for contour in contours:
        x, y, cw, ch = cv2.boundingRect(contour)
        if not (smallest <= cw <= largest and smallest <= ch <= largest):
            continue
        ratio = cw / float(ch)
        fill = cv2.contourArea(contour) / float(cw * ch)
        if not (0.75 <= ratio <= 1.35 and fill >= 0.55):
            continue

        cx = rx1 + x + cw // 2
        cy = ry1 + y + ch // 2
        # The "Auto Battle" text (white) must be just left of the dot
        tx1 = max(0, cx - int(cw * 3.5))
        tx2 = max(1, cx - int(cw * 0.7))
        ty1 = max(0, cy - ch // 2)
        ty2 = min(h, cy + ch // 2)
        text = img[ty1:ty2, tx1:tx2]
        white_pixels = np.sum((text[:, :, 0] > 220) & (text[:, :, 1] > 220) & (text[:, :, 2] > 220))
        if white_pixels >= 35:
            return (cx, cy)
    return None


class ReconnectButton:
    """The Reconnect button of Roblox's disconnect screen, taught once with F10 and saved on disk."""

    def __init__(self, image_path: str, config_path: str):
        self.image_path = image_path
        self.config_path = config_path
        self.template = None  # gray picture around the button
        self.ref_height = None  # Roblox window height when it was taught
        self.click_offset = (0, 0)  # click point inside the picture
        self.rel_pos = (0.5, 0.5)  # click point as a share of the window size
        self._load()

    @property
    def learned(self) -> bool:
        return self.template is not None

    def _load(self) -> None:
        data = load_config(self.config_path).get("reconnect")
        if not isinstance(data, dict):
            return
        image = read_image(self.image_path)
        if image is None:
            return
        try:
            self.ref_height = int(data["ref_height"])
            self.click_offset = (int(data["offset_x"]), int(data["offset_y"]))
            self.rel_pos = (float(data["rel_x"]), float(data["rel_y"]))
        except (KeyError, TypeError, ValueError):
            return
        self.template = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    def teach(self, img, x: int, y: int) -> bool:
        """Saves the area around (x, y) of the Roblox window picture. False if there is no button there."""
        h, w = img.shape[:2]
        half_w, half_h = max(24, int(h * 0.09)), max(12, int(h * 0.035))
        x0, x1 = max(0, x - half_w), min(w, x + half_w)
        y0, y1 = max(0, y - half_h), min(h, y + half_h)
        if x1 - x0 < 16 or y1 - y0 < 8:
            return False
        crop = np.ascontiguousarray(img[y0:y1, x0:x1, :3])
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        if float(gray.std()) < 8.0:
            return False  # a flat area: the mouse was not over a button with text
        if not write_image(self.image_path, crop):
            return False
        self.template = gray
        self.ref_height = h
        self.click_offset = (x - x0, y - y0)
        self.rel_pos = (x / float(w), y / float(h))
        config = load_config(self.config_path)
        config["reconnect"] = {
            "ref_height": h,
            "offset_x": self.click_offset[0],
            "offset_y": self.click_offset[1],
            "rel_x": round(self.rel_pos[0], 5),
            "rel_y": round(self.rel_pos[1], 5),
        }
        save_config(self.config_path, config)
        return True

    def find(self, img):
        """Where to click Reconnect in this picture of the Roblox window, or None if it is not there."""
        if self.template is None:
            return None
        h, w = img.shape[:2]
        template = self.template
        offset_x, offset_y = self.click_offset
        if self.ref_height and abs(h / float(self.ref_height) - 1.0) > 0.02:
            factor = h / float(self.ref_height)
            size = (max(8, int(round(template.shape[1] * factor))), max(8, int(round(template.shape[0] * factor))))
            method = cv2.INTER_AREA if factor < 1.0 else cv2.INTER_LINEAR
            template = cv2.resize(template, size, interpolation=method)
            offset_x, offset_y = int(round(offset_x * factor)), int(round(offset_y * factor))
        th, tw = template.shape
        cx, cy = int(self.rel_pos[0] * w), int(self.rel_pos[1] * h)
        margin_x, margin_y = int(w * 0.20) + tw, int(h * 0.20) + th
        x0, x1 = max(0, cx - margin_x), min(w, cx + margin_x)
        y0, y1 = max(0, cy - margin_y), min(h, cy + margin_y)
        if y1 - y0 < th or x1 - x0 < tw:
            return None
        gray = cv2.cvtColor(np.ascontiguousarray(img[y0:y1, x0:x1, :3]), cv2.COLOR_BGR2GRAY)
        result = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
        _, best, _, location = cv2.minMaxLoc(result)
        if best < RECONNECT_MATCH:
            return None
        return (x0 + location[0] + offset_x, y0 + location[1] + offset_y)

    def forget(self) -> None:
        self.template = None
        config = load_config(self.config_path)
        if config.pop("reconnect", None) is not None:
            save_config(self.config_path, config)
        try:
            os.remove(self.image_path)
        except OSError:
            pass


# =============================================================================
# Mouse
# =============================================================================
class MouseClicker:
    """Real mouse input with the same steps as v1 of this macro, now on any monitor."""

    @staticmethod
    def click(x: int, y: int) -> None:
        move_mouse_to(x, y)
        time.sleep(0.03)
        move_mouse_to(x + 1, y)  # a 1-pixel move, so Roblox registers the hover before the click
        time.sleep(0.03)
        pydirectinput.mouseDown(button="left")
        time.sleep(0.05)
        pydirectinput.mouseUp(button="left")

    @staticmethod
    def nudge(key=None) -> None:
        cursor = get_cursor_pos()
        if cursor is not None:
            move_mouse_to(cursor[0] + 1, cursor[1])
            time.sleep(0.05)
            move_mouse_to(*cursor)
        if key:
            pydirectinput.press(key)


# =============================================================================
# The macro
# =============================================================================
class App:
    def __init__(
        self,
        folder: str,
        *,
        max_confirms: int = MAX_GEM_CONFIRMS,
        anti_idle_minutes: float = ANTI_IDLE_MINUTES,
        auto_reconnect: bool = AUTO_RECONNECT,
        seconds=None,
        clicker=None,
        focus_check=None,
        clock=time.monotonic,
        log=print,
        config_path=None,
        reconnect_image=None,
    ):
        self.folder = folder
        self.max_confirms = max(0, int(max_confirms))
        self.anti_idle_s = max(0.0, float(anti_idle_minutes)) * 60.0
        self.auto_reconnect = auto_reconnect
        self.seconds = seconds
        self.clicker = clicker or MouseClicker()
        if focus_check is None:
            focus_check = foreground_is_roblox if REQUIRE_ROBLOX_FOCUS else (lambda: True)
        self.focus_check = focus_check
        self.clock = clock
        self.log = log
        self.reconnect = ReconnectButton(
            reconnect_image or os.path.join(folder, RECONNECT_IMAGE_NAME),
            config_path or os.path.join(folder, CONFIG_FILE_NAME),
        )
        self.paused = False
        self.exit_requested = False
        self.teach_requested = False
        self.counters = {"auto_battle": 0, "confirms": 0, "gems": 0, "nudges": 0, "reconnects": 0}
        self.started = clock()
        self.last_activity = self.started
        self._confirm_since = None
        self._dot_since = None
        self._reconnect_since = None
        self._warned = set()
        self._region = None
        self._source = "not started"

    # ----------------------------------------------------------------- one screenshot
    def step(self, img, origin, now: float) -> float:
        """Looks at one picture of the Roblox window and clicks what is needed. Returns the seconds to wait."""
        if not self.focus_check():
            self._reset_timers()
            self._warn_once("focus", "Roblox is not the active window: waiting (no clicks until you click back into Roblox).")
            return CHECK_INTERVAL
        self._warned.discard("focus")
        h, w = img.shape[:2]

        if self.auto_reconnect and self.reconnect.learned:
            pos = self.reconnect.find(img)
            if pos is not None:
                return self._on_reconnect_screen(img, pos, origin, now)
            self._reconnect_since = None

        pos = find_confirm_button(img, w, h)
        if pos is not None:
            self._dot_since = None
            return self._on_gem_popup(img, pos, origin, now)
        self._confirm_since = None

        pos = find_auto_battle_dot(img, w, h)
        if pos is not None:
            return self._on_auto_battle_off(img, pos, origin, now)
        self._dot_since = None

        self._maybe_anti_idle(now)
        return CHECK_INTERVAL

    def _on_reconnect_screen(self, img, pos, origin, now: float) -> float:
        if self.counters["reconnects"] >= MAX_RECONNECTS:
            self._reconnect_since = None
            self._warn_once(
                "reconnect_limit",
                f"[RECONNECT] Disconnected, but the limit of {MAX_RECONNECTS} reconnects per session was reached: "
                "not clicking Reconnect.",
            )
            return CHECK_INTERVAL
        if self._reconnect_since is None:
            self._reconnect_since = now
            self.log(f"[RECONNECT] Disconnect screen found - clicking Reconnect in {DELAY_RECONNECT:.0f} s...")
        if now - self._reconnect_since < DELAY_RECONNECT:
            return CHECK_INTERVAL
        if not self._click(img, pos, origin, "reconnect"):
            return CHECK_INTERVAL
        self.counters["reconnects"] += 1
        self._reset_timers()
        self.last_activity = now
        self.log(
            f"[RECONNECT] Clicked Reconnect ({self.counters['reconnects']}/{MAX_RECONNECTS}). "
            "If the game sends you back to the lobby, start a stage again."
        )
        return WAIT_AFTER_RECONNECT

    def _on_gem_popup(self, img, pos, origin, now: float) -> float:
        if self.counters["confirms"] >= self.max_confirms:
            self._confirm_since = None
            if self.max_confirms == 0:
                message = "[CONFIRM] Gem popup NOT confirmed: confirming is off (--max-confirms 0)."
            else:
                message = (
                    f"[CONFIRM] Gem popup NOT confirmed: the limit of {self.max_confirms} per session "
                    f"({self.max_confirms * GEMS_PER_CONFIRM} gems) was reached. Restart the macro to allow more."
                )
            self._warn_once("gem_limit", message)
            self._maybe_anti_idle(now)
            return CHECK_INTERVAL
        if self._confirm_since is None:
            self._confirm_since = now
            self.log(
                f"[CONFIRM] Gem popup found - confirming in {DELAY_CONFIRM:.0f} s "
                f"({self.counters['confirms'] + 1}/{self.max_confirms})..."
            )
        if now - self._confirm_since < DELAY_CONFIRM:
            return CHECK_INTERVAL
        if not self._click(img, pos, origin, "confirm"):
            return CHECK_INTERVAL
        self.counters["confirms"] += 1
        self.counters["gems"] += GEMS_PER_CONFIRM
        self._confirm_since = None
        self.last_activity = now
        self.log(
            f"[CONFIRM] Confirmed ({self.counters['confirms']}/{self.max_confirms}, "
            f"{self.counters['gems']} gems spent this session)"
        )
        return WAIT_AFTER_CONFIRM

    def _on_auto_battle_off(self, img, pos, origin, now: float) -> float:
        if self._dot_since is None:
            self._dot_since = now
            self.log(f"[AUTO BATTLE] Auto Battle is off - turning it on in {DELAY_AUTO_BATTLE:.0f} s...")
        if now - self._dot_since < DELAY_AUTO_BATTLE:
            return CHECK_INTERVAL
        if not self._click(img, pos, origin, "autobattle"):
            return CHECK_INTERVAL
        self.counters["auto_battle"] += 1
        self._dot_since = None
        self.last_activity = now
        self.log(f"[AUTO BATTLE] Clicked ({self.counters['auto_battle']} times this session)")
        return WAIT_AFTER_AUTO_BATTLE

    def _maybe_anti_idle(self, now: float) -> None:
        if self.anti_idle_s <= 0 or now - self.last_activity < self.anti_idle_s:
            return
        self.clicker.nudge(ANTI_IDLE_KEY)
        self.counters["nudges"] += 1
        self.last_activity = now
        self.log(f"[ANTI-IDLE] Small mouse nudge so Roblox does not kick you for being idle ({self.counters['nudges']})")

    def _click(self, img, pos, origin, tag: str) -> bool:
        if not self.focus_check():  # Roblox stopped being the active window a moment ago
            self._reset_timers()
            return False
        x, y = int(origin[0]) + int(pos[0]), int(origin[1]) + int(pos[1])
        self.clicker.click(x, y)
        if SAVE_DEBUG:
            picture = np.ascontiguousarray(img[:, :, :3]).copy()
            cv2.circle(picture, (int(pos[0]), int(pos[1])), 10, (255, 0, 255), 2)
            write_image(os.path.join(self.folder, f"debug_{tag}.png"), picture)
        return True

    def _reset_timers(self) -> None:
        self._confirm_since = None
        self._dot_since = None
        self._reconnect_since = None

    def _warn_once(self, key: str, message: str) -> None:
        if key not in self._warned:
            self._warned.add(key)
            self.log(message)

    # ----------------------------------------------------------------- hotkeys
    def register_hotkeys(self) -> None:
        try:
            keyboard.add_hotkey("f8", self.toggle_pause)
            keyboard.add_hotkey("f9", self.request_exit)
            keyboard.add_hotkey("f10", self.request_teach)
        except Exception as error:
            self.log(f"Warning: hotkeys are not available ({error}). Close this window to stop the macro.")

    def toggle_pause(self) -> None:
        self.paused = not self.paused
        self._reset_timers()
        self.log("Paused (F8 to resume)" if self.paused else "Running")

    def request_exit(self) -> None:
        self.log("F9 pressed: closing...")
        self.exit_requested = True

    def request_teach(self) -> None:
        self.teach_requested = True

    def teach_reconnect(self, img, x: int, y: int) -> bool:
        """Saves the Reconnect button at (x, y) of this picture of the Roblox window."""
        if not self.reconnect.teach(img, x, y):
            self.log("[F10] Could not save: the mouse was not over a button. Put it over Reconnect and press F10 again.")
            return False
        extra = "" if self.auto_reconnect else " (auto-reconnect is turned off in the settings)"
        self.log(
            f"[F10] Reconnect button saved. When Roblox disconnects, the macro clicks it after "
            f"{DELAY_RECONNECT:.0f} s (at most {MAX_RECONNECTS} times per session){extra}."
        )
        return True

    def _teach_from_screen(self, sct) -> None:
        self.teach_requested = False
        region = self._region
        cursor = get_cursor_pos()
        if region is None or cursor is None:
            return
        if not self.focus_check():
            self.log("[F10] Click into the Roblox window first, then press F10 again.")
            return
        local_x, local_y = cursor[0] - region["left"], cursor[1] - region["top"]
        if not (0 <= local_x < region["width"] and 0 <= local_y < region["height"]):
            self.log("[F10] Put the mouse over the Reconnect button inside the Roblox window, then press F10 again.")
            return
        # Move the mouse aside, so the saved picture shows the button without the mouse-over highlight
        move_mouse_to(region["left"] + 2, region["top"] + region["height"] // 2)
        time.sleep(0.35)
        try:
            img = np.asarray(sct.grab(region))[:, :, :3]
        finally:
            move_mouse_to(*cursor)
        self.teach_reconnect(img, local_x, local_y)

    # ----------------------------------------------------------------- main loop
    def _refresh_region(self, sct) -> None:
        hwnd = find_roblox_window()
        region = window_client_region(hwnd) if hwnd else None
        if region is None:
            monitor = sct.monitors[1]
            region = {name: int(monitor[name]) for name in ("left", "top", "width", "height")}
            source = "primary monitor (Roblox window not found)"
        else:
            source = "Roblox window"
        if region != self._region or source != self._source:
            self.log(f"Watching: {source}, {region['width']}x{region['height']}")
            self._reset_timers()
        self._region = region
        self._source = source

    def _wait(self, seconds: float) -> None:
        end = time.monotonic() + seconds
        paused = self.paused
        while time.monotonic() < end:
            if self.exit_requested or self.teach_requested or self.paused != paused:
                return
            time.sleep(min(0.05, max(0.0, end - time.monotonic())))

    def run(self) -> None:
        self.register_hotkeys()
        started = self.clock()
        next_window = started
        try:
            with open_screen_capture() as sct:
                while not self.exit_requested:
                    now = self.clock()
                    if self.seconds is not None and now - started >= self.seconds:
                        self.log(f"Stopping after {self.seconds:.0f} s.")
                        break
                    if now >= next_window:
                        self._refresh_region(sct)
                        next_window = now + WINDOW_REFRESH_S
                    if self.teach_requested:
                        self._teach_from_screen(sct)
                        continue
                    if self.paused:
                        time.sleep(0.05)
                        continue
                    try:
                        img = np.asarray(sct.grab(self._region))[:, :, :3]
                    except Exception as error:
                        self.log(f"Screen capture failed ({error}); trying again...")
                        time.sleep(0.5)
                        next_window = 0.0
                        continue
                    self._wait(self.step(img, (self._region["left"], self._region["top"]), now))
        finally:
            try:
                keyboard.unhook_all()
            except Exception:
                pass
            self.log("")
            for line in self.summary_lines():
                self.log(line)

    # ----------------------------------------------------------------- summary
    def summary_lines(self) -> list:
        elapsed = int(max(0.0, self.clock() - self.started))
        hours, rest = divmod(elapsed, 3600)
        minutes, seconds = divmod(rest, 60)
        counters = self.counters
        if self.max_confirms == 0:
            gems = f"Gem popups confirmed: {counters['confirms']} (confirming was off)"
        else:
            gems = (
                f"Gem popups confirmed: {counters['confirms']} of {self.max_confirms} allowed "
                f"({counters['gems']} gems spent)"
            )
        nudges = f"Anti-idle nudges: {counters['nudges']}" + ("" if self.anti_idle_s > 0 else " (anti-idle was off)")
        reconnects = f"Reconnects: {counters['reconnects']}"
        if not self.reconnect.learned:
            reconnects += " (Reconnect button not taught yet: press F10 on the disconnect screen)"
        return [
            f"ASTD AFK helper v{VERSION} - session summary",
            f"Time running: {hours}h {minutes:02d}m {seconds:02d}s",
            f"Auto Battle turned back on: {counters['auto_battle']} times",
            gems,
            nudges,
            reconnects,
        ]


# =============================================================================
# Start
# =============================================================================
def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="All Star Tower Defense AFK helper (Auto Battle and gem popups).")
    parser.add_argument(
        "--max-confirms",
        type=int,
        default=MAX_GEM_CONFIRMS,
        help=f"gem popups confirmed per session at most (default {MAX_GEM_CONFIRMS}; 0 = never)",
    )
    parser.add_argument("--no-anti-idle", action="store_true", help="turn off the anti-idle mouse nudge")
    parser.add_argument("--forget-reconnect", action="store_true", help="delete the saved Reconnect button")
    parser.add_argument("--seconds", type=float, help="stop automatically after this many seconds")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    if not IS_WINDOWS:
        print("This macro only works on Windows.")
        return 1
    args = parse_args(argv)
    set_dpi_aware()
    folder = os.path.dirname(os.path.abspath(__file__))
    app = App(
        folder,
        max_confirms=args.max_confirms,
        anti_idle_minutes=0.0 if args.no_anti_idle else ANTI_IDLE_MINUTES,
        seconds=args.seconds,
    )
    if args.forget_reconnect:
        app.reconnect.forget()
        print("Saved Reconnect button deleted.")

    print("=" * 64)
    print(f" All Star Tower Defense AFK helper - v{VERSION}")
    print("=" * 64)
    print(f"Auto Battle: turned back on {DELAY_AUTO_BATTLE:.0f} s after it turns off.")
    if app.max_confirms == 0:
        print("Gem popups: never confirmed (--max-confirms 0).")
    else:
        print(
            f"Gem popups: confirmed {DELAY_CONFIRM:.0f} s after they appear, at most {app.max_confirms} per session "
            f"({app.max_confirms * GEMS_PER_CONFIRM} gems)."
        )
    if app.anti_idle_s > 0:
        print(f"Anti-idle: a tiny mouse nudge after {ANTI_IDLE_MINUTES:.0f} minutes without clicks.")
    else:
        print("Anti-idle: off.")
    if not AUTO_RECONNECT:
        print("Auto-reconnect: off in the settings.")
    elif app.reconnect.learned:
        print(f"Auto-reconnect: ready (at most {MAX_RECONNECTS} per session).")
    else:
        print("Auto-reconnect: not taught yet. When Roblox disconnects, put the mouse over Reconnect and press F10.")
    print("Hotkeys: F8 pause/resume | F9 exit | F10 teach the Reconnect button")
    print("Clicks only while Roblox is the active window. Keep Roblox in front while AFK.")
    print()
    app.run()
    return 0


if __name__ == "__main__":
    try:
        exit_code = main()
    except KeyboardInterrupt:
        exit_code = 0
    except Exception:
        traceback.print_exc()
        print("\nThe macro stopped because of the error above.")
        wait_for_enter()
        exit_code = 1
    sys.exit(exit_code)
