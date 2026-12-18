"""
Kokushibo Moon Macro for Anime Battle Arena (Roblox), ping-aware version (v1.0).

What it does
    Some of Kokushibo's moves show yellow crescent moons on the sides of the screen. A right-click (M2)
    at the right moment turns them blue and adds an extra attack. This macro watches the sides of the
    screen, right-clicks once for each set of yellow moons (earlier for a higher ping range) and counts
    hits (the moons turned blue) and misses (they stayed yellow).

How to run
    Double-click INICIAR_KOKUSHIBO.bat, or:  python kokushibo_macro.py
    Optional: --mode play|observe   --ping 1-6   --seconds N

Hotkeys (they work while the game is focused)
    F8 pause/resume  |  F9 exit  |  F6 lower ping range  |  F7 higher ping range

Requirements
    Windows, Python 3.8+ and:  pip install opencv-python numpy mss pydirectinput keyboard
"""

from __future__ import annotations

import argparse
import collections
import csv
import ctypes
import heapq
import json
import os
import re
import shutil
import sys
import threading
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime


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

VERSION = "1.0"

# =============================================================================
# SETTINGS (safe to tweak)
# =============================================================================
PING_RANGES_MS = ((0, 50), (50, 100), (100, 150), (150, 200), (200, 250), (250, 300))
DEFAULT_PING_INDEX = 2  # 100-150 ms

# How much earlier the right-click is made:
#     PING_FACTOR x (middle of your ping range) + BASE_LEAD_MS
# Roblox shows the ping as a round trip (your PC -> server -> your PC).
PING_FACTOR = 1.0
BASE_LEAD_MS = 15.0

# Best moment for the right-click, in ms after the yellow moons appear, for a player with no ping.
# Measured in game (ping range 0-50): right-clicks 205-333 ms after the moons appeared turned them blue,
# 127 ms was too early and 427 ms or more too late. Middle of the hits (270) + that range's lead (40) = 310.
# Only the first right-click on a wave of moons counts, so clicking too early ruins it.
# None = click as soon as the moons appear. The observe mode summary suggests a value from your own clicks.
PERFECT_DELAY_MS = 310.0

CLICK_HOLD_MS = 35.0  # how long the right button is held (15 ms can be shorter than one frame at 60 FPS)
REQUIRE_ROBLOX_FOCUS = True  # right-click only with Roblox in front and the mouse inside its window

# =============================================================================
# DETECTION (measured on 1920x1080 screenshots of the game; change with care)
# =============================================================================
# Colors in OpenCV HSV: hue 0-180, saturation 0-255, value (brightness) 0-255
YELLOW_HSV_LOW = (18, 150, 200)  # yellow moons measured at hue 23, saturation 220, value 255
YELLOW_HSV_HIGH = (28, 255, 255)
BLUE_HSV_LOW = (92, 100, 180)  # blue moons (after a good click) measured at hue 97, saturation 135, value 245
BLUE_HSV_HIGH = (102, 255, 255)  # the pale blue of the map (hue 107, saturation 70) stays out

SIDE_BAND = 0.30  # the moons appear in the left and right 30% of the window
ANALYSIS_SCALE = 0.5  # the sides are analyzed at half size (faster, still precise)
MOON_MIN_SIZE = 0.06  # longest side of one moon as a share of the window height (about 0.15 in game)
MOON_MAX_SIZE = 0.30
MOON_MIN_FILL = 0.12  # share of its box a crescent fills (about 0.25; a solid block fills 0.60 or more)
MOON_MAX_FILL = 0.45
MIN_MOONS = 8  # moons needed on screen (a wave shows 20-25; the moves' slash effects make 3-8 small ones)
MIN_MOON_SHARE = 0.025  # and their area / (window height)^2: a wave covers 0.06-0.10, the slash effects 0.01
NEW_WAVE_JUMP = 10  # moons added at once by a second wave over the first one (the 3rd Form has two waves)
WAVE_SETTLE_S = 0.15  # the moons of one wave appear within this time (right side first, then left)

GONE_AFTER_S = 0.20  # a set of moons is over after this long without moons
MOON_STALE_S = 0.10  # never right-click when no moons were seen for this long (they are gone)
EARLY_CLICK_S = 0.30  # observe mode: your clicks up to this long before the moons count for them
KEY_TO_MOONS_MAX_S = 3.0  # a move key (1-4) pressed this long before the moons is the move that made them

SPIN_WINDOW_S = 0.003
SLOW_LOOP_WARNING_MS = 50.0
STATUS_EVERY_S = 5.0
WINDOW_REFRESH_S = 1.0
MAX_DEBUG_IMAGES = 60
MAX_LOG_SESSIONS = 10

CONFIG_FILE_NAME = "kokushibo_config.json"
LOG_DIR_NAME = "debug_kokushibo"
MOVE_KEYS = ("1", "2", "3", "4")
CLICK_KEY = "m2"
MOONS_GONE = "the moons were already gone"

IS_WINDOWS = os.name == "nt"


# =============================================================================
# Ping helpers
# =============================================================================
def ping_range_label(index: int) -> str:
    low, high = PING_RANGES_MS[index]
    return f"{low}-{high} ms"


def ping_range_middle_ms(index: int) -> float:
    low, high = PING_RANGES_MS[index]
    return (low + high) / 2.0


def ping_lead_ms(index: int) -> float:
    return PING_FACTOR * ping_range_middle_ms(index) + BASE_LEAD_MS


def click_delay_ms(index: int) -> float:
    """How long after the yellow moons appear the macro right-clicks (0 = as soon as it sees them)."""
    if PERFECT_DELAY_MS is None:
        return 0.0
    return max(0.0, float(PERFECT_DELAY_MS) - ping_lead_ms(index))


def click_plan_text(index: int) -> str:
    if PERFECT_DELAY_MS is None:
        return "right-click as soon as the yellow moons appear (best moment not measured yet)"
    delay = click_delay_ms(index)
    if delay <= 0.0:
        return "right-click as soon as the yellow moons appear"
    return f"right-click {delay:.0f} ms after the yellow moons appear"


def ping_range_warning(index: int):
    """A warning when this ping range needs the click before the moons are even visible, else None."""
    if PERFECT_DELAY_MS is None or ping_lead_ms(index) <= float(PERFECT_DELAY_MS):
        return None
    return (
        "WARNING: with ping this high the best moment comes before the moons are visible. The macro "
        "right-clicks as soon as it sees them, so some clicks may be late."
    )


# =============================================================================
# Windows helpers (Roblox window, focus, mouse, timer precision)
# =============================================================================
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_VK_RBUTTON = 0x02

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
    _user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    _user32.GetAsyncKeyState.restype = ctypes.c_short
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


def cursor_position():
    point = wintypes.POINT()
    if not _user32.GetCursorPos(ctypes.byref(point)):
        return None
    return int(point.x), int(point.y)


def right_button_down() -> bool:
    return bool(_user32.GetAsyncKeyState(_VK_RBUTTON) & 0x8000)


def point_inside(region, point) -> bool:
    if not region or point is None:
        return False
    x, y = point
    return (
        region["left"] <= x < region["left"] + region["width"]
        and region["top"] <= y < region["top"] + region["height"]
    )


class WindowsTiming:
    """Precise timers and correct window coordinates while the macro runs."""

    def __enter__(self):
        self._period = False
        self._old_switch = sys.getswitchinterval()
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
        try:
            self._period = ctypes.windll.winmm.timeBeginPeriod(1) == 0
        except Exception:
            self._period = False
        sys.setswitchinterval(0.001)
        return self

    def __exit__(self, *_exc):
        sys.setswitchinterval(self._old_switch)
        if self._period:
            try:
                ctypes.windll.winmm.timeEndPeriod(1)
            except Exception:
                pass
        return False


# =============================================================================
# Images
# =============================================================================
def open_screen_capture():
    """mss.MSS on new versions of the library, mss.mss on old ones."""
    factory = getattr(mss, "MSS", None) or mss.mss
    return factory()


def write_image(path, image, quality: int = 80) -> bool:
    ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        return False
    try:
        encoded.tofile(path)
    except OSError:
        return False
    return True


# =============================================================================
# Finding the moons
# =============================================================================
@dataclass
class MoonReading:
    """What one look at the two sides of the window found."""

    yellow_left: int = 0
    yellow_right: int = 0
    blue_left: int = 0
    blue_right: int = 0
    yellow_px: int = 0  # yellow pixels of any shape on both sides (half size)
    blue_px: int = 0
    yellow_share: float = 0.0  # area of the yellow moons / (window height)^2
    blue_share: float = 0.0
    boxes: list = field(default_factory=list)  # (side, color, x, y, w, h) in half-size pixels

    @property
    def yellow(self) -> int:
        return self.yellow_left + self.yellow_right

    @property
    def blue(self) -> int:
        return self.blue_left + self.blue_right

    @property
    def yellow_wave(self) -> bool:
        """A wave of yellow moons is on screen (enough moons, big enough to not be slash effects)."""
        return self.yellow >= MIN_MOONS and self.yellow_share >= MIN_MOON_SHARE

    @property
    def blue_wave(self) -> bool:
        return self.blue >= MIN_MOONS and self.blue_share >= MIN_MOON_SHARE

    @property
    def sides(self) -> str:
        """Where the yellow moons are: both, left, right or none."""
        left, right = self.yellow_left > 0, self.yellow_right > 0
        if left and right:
            return "both"
        if left:
            return "left"
        return "right" if right else "none"


_MOON_COLORS = (("yellow", YELLOW_HSV_LOW, YELLOW_HSV_HIGH), ("blue", BLUE_HSV_LOW, BLUE_HSV_HIGH))


def side_bands(frame):
    """The left and right parts of a picture of the Roblox window, where the moons appear."""
    width = frame.shape[1]
    band = max(1, int(round(width * SIDE_BAND)))
    return frame[:, :band], frame[:, width - band :]


def band_regions(region):
    """Screen rectangles of the left and right parts of the Roblox window."""
    band = max(1, int(round(region["width"] * SIDE_BAND)))
    left = {"left": region["left"], "top": region["top"], "width": band, "height": region["height"]}
    right = dict(left, left=region["left"] + region["width"] - band)
    return left, right


def find_moons(mask, window_height: float) -> list:
    """Crescent-shaped blobs of a 0/255 mask, as (x, y, w, h, area)."""
    if cv2.countNonZero(mask) < 20:
        return []
    count, _labels, stats, _centers = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if count <= 1:
        return []
    stats = stats[1:]
    widths = stats[:, cv2.CC_STAT_WIDTH].astype(np.float64)
    heights = stats[:, cv2.CC_STAT_HEIGHT].astype(np.float64)
    fill = stats[:, cv2.CC_STAT_AREA] / np.maximum(1.0, widths * heights)
    longest = np.maximum(widths, heights)
    keep = (
        (longest >= MOON_MIN_SIZE * window_height)
        & (longest <= MOON_MAX_SIZE * window_height)
        & (fill >= MOON_MIN_FILL)
        & (fill <= MOON_MAX_FILL)
    )
    return [tuple(int(value) for value in row[:5]) for row in stats[keep]]


def read_side(band, side: str, reading: MoonReading) -> None:
    """Counts the yellow and blue moons in one side of the window picture (BGR or BGRA)."""
    small = cv2.resize(band, None, fx=ANALYSIS_SCALE, fy=ANALYSIS_SCALE, interpolation=cv2.INTER_NEAREST)
    if small.ndim == 3 and small.shape[2] == 4:
        small = cv2.cvtColor(small, cv2.COLOR_BGRA2BGR)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    height = small.shape[0]
    for color, low, high in _MOON_COLORS:
        mask = cv2.inRange(hsv, low, high)
        moons = find_moons(mask, height)
        setattr(reading, f"{color}_{side}", len(moons))
        setattr(reading, f"{color}_px", getattr(reading, f"{color}_px") + cv2.countNonZero(mask))
        share = sum(moon[4] for moon in moons) / float(height * height)
        setattr(reading, f"{color}_share", getattr(reading, f"{color}_share") + share)
        reading.boxes.extend((side, color) + moon[:4] for moon in moons)


def read_moons(left, right) -> MoonReading:
    """Counts the moons on both sides of one screenshot."""
    reading = MoonReading()
    read_side(left, "left", reading)
    read_side(right, "right", reading)
    return reading


def annotate_sides(left, right, reading: MoonReading, label: str):
    """Both sides next to each other (half size) with the moons found marked (for calibration)."""
    pictures = []
    for band in (left, right):
        small = cv2.resize(band, None, fx=ANALYSIS_SCALE, fy=ANALYSIS_SCALE, interpolation=cv2.INTER_NEAREST)
        if small.ndim == 3 and small.shape[2] == 4:
            small = cv2.cvtColor(small, cv2.COLOR_BGRA2BGR)
        pictures.append(small)
    gap = np.full((pictures[0].shape[0], 8, 3), 40, np.uint8)
    picture = np.ascontiguousarray(np.hstack([pictures[0], gap, pictures[1]]))
    right_offset = pictures[0].shape[1] + gap.shape[1]
    for side, color, x, y, w, h in reading.boxes:
        dx = 0 if side == "left" else right_offset
        outline = (0, 0, 255) if color == "yellow" else (255, 0, 255)
        cv2.rectangle(picture, (x + dx, y), (x + dx + w, y + h), outline, 2)
    for thickness, text_color in ((3, (0, 0, 0)), (1, (255, 255, 255))):
        cv2.putText(picture, label, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, text_color, thickness, cv2.LINE_AA)
    return picture


# =============================================================================
# Clicking and your own clicks
# =============================================================================
class RightMouseSender:
    """Presses and releases the right mouse button (M2) where the mouse is."""

    @staticmethod
    def key_down(_key: str) -> None:
        pydirectinput.mouseDown(button="right")

    @staticmethod
    def key_up(_key: str) -> None:
        pydirectinput.mouseUp(button="right")


class PressScheduler:
    """Clicks at exact moments on its own thread, so slow frames never delay a click."""

    def __init__(self, sender, hold_s: float, check, on_event):
        self._sender = sender
        self._hold_s = hold_s
        self._check = check  # check(info) right before clicking: None = click, else the reason not to
        self._on_event = on_event
        self._queue = []
        self._seq = 0
        self._cond = threading.Condition()
        self._stopping = False
        self._held = {}  # key -> token of the press holding it
        self._thread = threading.Thread(target=self._run, name="kokushibo-clicker", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        with self._cond:
            self._stopping = True
            self._cond.notify()
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)
        for key in list(self._held):
            self._safe(self._sender.key_up, key)
        self._held.clear()

    def schedule_press(self, when: float, key: str, info=None) -> None:
        self._push(when, "down", key, info)

    def _push(self, when, kind, key, info) -> None:
        with self._cond:
            self._seq += 1
            heapq.heappush(self._queue, (when, self._seq, kind, key, info))
            self._cond.notify()

    def _run(self) -> None:
        while True:
            with self._cond:
                while not self._stopping and not self._queue:
                    self._cond.wait()
                if self._stopping:
                    return
                when, _seq, kind, key, info = self._queue[0]
                remaining = when - time.perf_counter()
                if remaining > SPIN_WINDOW_S:
                    self._cond.wait(timeout=min(remaining - SPIN_WINDOW_S, 0.05))
                    continue
                heapq.heappop(self._queue)
            if kind == "down":
                reason = self._check(info) if self._check is not None else None
                if reason:
                    self._notify("skipped", key, info, when, None, reason)
                    continue
                while time.perf_counter() < when:
                    pass
                self._key_down(key, info, when)
            elif self._held.get(key) == info:
                del self._held[key]
                self._safe(self._sender.key_up, key)

    def _key_down(self, key, info, planned) -> None:
        if key in self._held:
            self._safe(self._sender.key_up, key)
            del self._held[key]
        actual = time.perf_counter()
        if not self._safe(self._sender.key_down, key):
            self._notify("error", key, info, planned, actual)
            return
        with self._cond:
            self._seq += 1
            token = self._seq
        self._held[key] = token
        self._push(actual + self._hold_s, "up", key, token)
        self._notify("pressed", key, info, planned, actual)

    def _notify(self, event, key, info, planned, actual, reason=None) -> None:
        try:
            self._on_event(event, key, info, planned, actual, reason)
        except Exception:
            traceback.print_exc()

    @staticmethod
    def _safe(function, key) -> bool:
        try:
            function(key)
            return True
        except Exception:
            traceback.print_exc()
            return False


class RightButtonWatcher:
    """Observe mode: notes the moments you press the right mouse button yourself (checks every 2 ms)."""

    def __init__(self, on_press, is_down=None, clock=time.perf_counter, interval_s: float = 0.002):
        self._on_press = on_press
        self._is_down = is_down or right_button_down
        self._clock = clock
        self._interval = interval_s
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=self._run, name="kokushibo-right-button", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stopping.set()
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def _down(self) -> bool:
        try:
            return bool(self._is_down())
        except Exception:
            return False

    def _run(self) -> None:
        was_down = self._down()
        while not self._stopping.is_set():
            time.sleep(self._interval)  # precise to about 1 ms on Windows
            down = self._down()
            if down and not was_down:
                self._on_press(self._clock())
            was_down = down


# =============================================================================
# Logs (debug_kokushibo folder)
# =============================================================================
CSV_FIELDS = [
    "time_s",
    "event",
    "set",
    "yellow_left",
    "yellow_right",
    "blue_left",
    "blue_right",
    "yellow_px",
    "blue_px",
    "yellow_share",
    "blue_share",
    "since_moons_ms",
    "delay_ms",
    "lead_ms",
    "ping_range",
    "loop_ms",
    "detail",
]
_SESSION_PATTERN = re.compile(r"^(play|observe)_(\d{8}_\d{6})")


class SessionLogger:
    def __init__(self, folder: str, mode: str, save_images: bool, start_time: float):
        os.makedirs(folder, exist_ok=True)
        self.folder = folder
        self.start_time = start_time
        self.stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._rotate()
        self.csv_path = os.path.join(folder, f"{mode}_{self.stamp}.csv")
        self.image_dir = os.path.join(folder, f"{mode}_{self.stamp}_images") if save_images else None
        self.images_saved = 0
        self._lock = threading.Lock()
        self._file = open(self.csv_path, "w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._file, fieldnames=CSV_FIELDS)
        self._writer.writeheader()

    def row(self, t: float, event: str, moon_set=None, reading: MoonReading | None = None, **values) -> None:
        record = {"time_s": f"{t - self.start_time:.4f}", "event": event}
        if moon_set is not None:
            record["set"] = moon_set.sid
            record["since_moons_ms"] = f"{(t - moon_set.onset) * 1000.0:.1f}"
        if reading is not None:
            record.update(
                yellow_left=reading.yellow_left,
                yellow_right=reading.yellow_right,
                blue_left=reading.blue_left,
                blue_right=reading.blue_right,
                yellow_px=reading.yellow_px,
                blue_px=reading.blue_px,
                yellow_share=f"{reading.yellow_share:.4f}",
                blue_share=f"{reading.blue_share:.4f}",
            )
        for name, value in values.items():
            record[name] = f"{value:.3f}" if isinstance(value, float) else value
        with self._lock:
            if not self._file.closed:
                self._writer.writerow(record)

    def save_image(self, name: str, image) -> bool:
        if self.image_dir is None or self.images_saved >= MAX_DEBUG_IMAGES:
            return False
        os.makedirs(self.image_dir, exist_ok=True)  # only sessions with moons get a picture folder
        if write_image(os.path.join(self.image_dir, name), image):
            self.images_saved += 1
            return True
        return False

    def write_summary(self, mode: str, lines) -> str:
        path = os.path.join(self.folder, f"{mode}_{self.stamp}_summary.txt")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
        return path

    def close(self) -> None:
        with self._lock:
            if not self._file.closed:
                self._file.close()

    def _rotate(self) -> None:
        """Keeps only the newest sessions, so the folder never grows forever."""
        sessions = {}
        for name in os.listdir(self.folder):
            match = _SESSION_PATTERN.match(name)
            if match:
                sessions.setdefault(match.group(2), []).append(name)
        for stamp in sorted(sessions)[: max(0, len(sessions) - (MAX_LOG_SESSIONS - 1))]:
            for name in sessions[stamp]:
                path = os.path.join(self.folder, name)
                try:
                    if os.path.isdir(path):
                        shutil.rmtree(path)
                    else:
                        os.remove(path)
                except OSError:
                    pass


# =============================================================================
# Settings file
# =============================================================================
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
# The macro
# =============================================================================
@dataclass(eq=False)
class MoonSet:
    """One wave of yellow moons, from the first look until they are gone or the next wave comes."""

    sid: int
    onset: float  # estimated moment the yellow moons appeared
    first_seen: float  # capture time of the first picture with them
    last_seen: float
    last_yellow: float
    max_yellow: int = 0
    sides: str = ""
    recent: list = field(default_factory=list)  # (time, yellow moons) of each look
    blue_at: float | None = None
    yellow_gone: bool = False  # the yellow moons were gone at least once after turning blue
    planned_delay_ms: float = 0.0
    press_at: float | None = None
    late_ms: float = 0.0
    pressed_actual: float | None = None
    skip_reason: str | None = None
    cancelled: bool = False
    user_click_at: float | None = None
    user_clicks: int = 0
    move_key: str | None = None
    key_to_moons_ms: float | None = None
    result: str = ""


class App:
    def __init__(
        self,
        mode: str,
        ping_index: int,
        folder: str,
        *,
        log_dir: str | None = None,
        config_path: str | None = None,
        sender=None,
        focus_check=None,
        scheduler=None,
        watcher=None,
        seconds: float | None = None,
        clock=time.perf_counter,
    ):
        if mode not in ("play", "observe"):
            raise ValueError(f"Unknown mode: {mode}")
        self.mode = mode
        self.ping_index = int(ping_index)
        self.seconds = seconds
        self.clock = clock
        self.config_path = config_path or os.path.join(folder, CONFIG_FILE_NAME)
        self.config = load_config(self.config_path)
        self.start_time = clock()
        self.logger = SessionLogger(log_dir or os.path.join(folder, LOG_DIR_NAME), mode, True, self.start_time)
        if focus_check is None:
            focus_check = self._roblox_ready if REQUIRE_ROBLOX_FOCUS else (lambda: None)
        self.focus_check = focus_check  # None = a right-click reaches Roblox, else the reason it would not
        self.scheduler = None
        self.watcher = None
        if mode == "play":
            self.scheduler = scheduler or PressScheduler(
                sender or RightMouseSender(), CLICK_HOLD_MS / 1000.0, self._click_check, self._on_click_event
            )
        else:
            self.watcher = watcher or RightButtonWatcher(self.note_user_click)
        self.paused = False
        self.exit_requested = False
        self.active: MoonSet | None = None
        self.finished = []
        self.loop_ema = None
        self.loop_times = []
        self.counters = {"sets": 0, "hits": 0, "misses": 0, "clicked": 0, "skipped": 0, "late": 0, "blue_alone": 0}
        self.skip_reasons = collections.Counter()
        self.user_clicks = []  # times of your own right-clicks (observe mode)
        self.user_keys = []  # (time, key) of your presses of the move keys 1-4
        self._next_click = 0  # first of your clicks not linked to a wave yet
        self._incoming_clicks = collections.deque()  # filled by the right-button thread
        self._incoming_keys = collections.deque()  # filled by the keyboard thread
        self._keys_down = set()
        self._next_id = 0
        self._last_cap = None
        self._blue_alone = False
        self._region = None
        self._bands = None
        self._source = "not started"
        self._frame_size = (0, 0)
        self._reset_requested = False

    # ----------------------------------------------------------------- safety
    def _roblox_ready(self):
        """None when a right-click would reach Roblox, else the reason it would not."""
        if not foreground_is_roblox():
            return "Roblox is not the active window"
        if not point_inside(self._region, cursor_position()):
            return "the mouse is outside the Roblox window"
        return None

    def _click_check(self, moon_set: MoonSet):
        """Press thread, right before clicking: None = click, else the reason not to."""
        if moon_set.cancelled or moon_set is not self.active or self.clock() - moon_set.last_seen > MOON_STALE_S:
            return MOONS_GONE
        return self.focus_check()

    # ----------------------------------------------------------------- frames
    def process_frame(self, left, right, t_cap: float, now: float | None = None) -> MoonReading:
        """Looks at the two sides of one screenshot and runs the moon logic."""
        reading = read_moons(left, right)
        self.process_reading(reading, t_cap, now, (left, right))
        return reading

    def process_reading(self, reading: MoonReading, t_cap: float, now: float | None = None, sides=None) -> None:
        if now is None:
            now = self.clock()
        self._take_user_input()
        yellow = reading.yellow_wave
        blue = reading.blue_wave
        moon_set = self.active
        if moon_set is not None:
            reason = self._new_wave(moon_set, reading, t_cap, yellow)
            if reason:
                self._finish(moon_set, t_cap, reason, until=self._onset_for(t_cap))
            elif yellow or blue:
                self._update_set(moon_set, reading, t_cap, yellow, blue, sides)
            else:
                if moon_set.blue_at is not None:
                    moon_set.yellow_gone = True
                if t_cap - moon_set.last_seen >= GONE_AFTER_S:
                    self._finish(moon_set, t_cap, "moons gone")
        if self.active is None:
            if yellow:
                self._blue_alone = False
                self._start(reading, t_cap, now, sides)
            elif blue:
                if not self._blue_alone:
                    self._blue_alone = True
                    self.counters["blue_alone"] += 1
                    self.logger.row(t_cap, "blue_without_yellow", reading=reading)
            else:
                self._blue_alone = False
        if self.active is not None or reading.yellow or reading.blue:
            self.logger.row(t_cap, "frame", self.active, reading, loop_ms=self._loop_ms())
        self._last_cap = t_cap

    def _onset_for(self, t_cap: float) -> float:
        """When moons first seen in this look appeared: between the last look and this one."""
        if self._last_cap is not None and 0.0 < t_cap - self._last_cap < GONE_AFTER_S:
            return (self._last_cap + t_cap) / 2.0
        return t_cap

    def _new_wave(self, moon_set: MoonSet, reading: MoonReading, t_cap: float, yellow: bool):
        """Why this look starts a new wave of yellow moons, else None (Kokushibo's 3rd Form has two)."""
        if not yellow:
            return None
        if moon_set.blue_at is not None:
            return "new yellow moons after a hit" if moon_set.yellow_gone else None
        if t_cap - moon_set.onset < WAVE_SETTLE_S:
            return None
        settled = [count for when, count in moon_set.recent if when - moon_set.onset >= 0.1][-10:]
        if len(settled) >= 2 and reading.yellow >= float(np.median(settled)) + NEW_WAVE_JUMP:
            return "a second wave of yellow moons"
        return None

    def _update_set(self, moon_set: MoonSet, reading: MoonReading, t_cap: float, yellow: bool, blue: bool, sides) -> None:
        moon_set.last_seen = t_cap
        if yellow:
            moon_set.last_yellow = t_cap
            moon_set.recent.append((t_cap, reading.yellow))
            if reading.yellow > moon_set.max_yellow:
                moon_set.max_yellow = reading.yellow
                moon_set.sides = reading.sides
        if blue and not yellow and moon_set.blue_at is None:
            # A hit is this wave's yellow turning blue. Blue moons next to yellow ones are still the
            # previous wave's (the 3rd Form's second wave appears while the first one is still blue).
            moon_set.blue_at = t_cap
            self._on_blue(moon_set, reading, t_cap, sides)
        if moon_set.blue_at is not None and not yellow:
            moon_set.yellow_gone = True

    def _start(self, reading: MoonReading, t_cap: float, now: float, sides) -> None:
        self._next_id += 1
        onset = self._onset_for(t_cap)
        moon_set = MoonSet(
            sid=self._next_id,
            onset=onset,
            first_seen=t_cap,
            last_seen=t_cap,
            last_yellow=t_cap,
            max_yellow=reading.yellow,
            sides=reading.sides,
            recent=[(t_cap, reading.yellow)],
        )
        self.active = moon_set
        self.counters["sets"] += 1
        self._attach_move_key(moon_set)
        delay = click_delay_ms(self.ping_index)
        target = onset + delay / 1000.0
        moon_set.planned_delay_ms = delay
        moon_set.press_at = max(target, now)
        if delay > 0.0 and now > target:
            moon_set.late_ms = (now - target) * 1000.0
            self.counters["late"] += 1
        values = {
            "delay_ms": delay,
            "lead_ms": ping_lead_ms(self.ping_index),
            "ping_range": ping_range_label(self.ping_index),
        }
        move = f"; move key {moon_set.move_key}" if moon_set.move_key else ""
        self.logger.row(t_cap, "yellow", moon_set, reading, detail=f"sides={reading.sides}{move}", **values)
        self._save_image(sides, reading, moon_set, t_cap, "yellow")
        late = f"; {moon_set.late_ms:.0f} ms late" if moon_set.late_ms else ""
        if self.mode == "play":
            self.scheduler.schedule_press(moon_set.press_at, CLICK_KEY, moon_set)
            self.logger.row(now, "scheduled", moon_set, detail=f"click in {(moon_set.press_at - now) * 1000.0:.0f} ms{late}", **values)
        else:
            self.logger.row(now, "would_click", moon_set, detail=f"in {(moon_set.press_at - now) * 1000.0:.0f} ms{late}", **values)

    def _on_blue(self, moon_set: MoonSet, reading: MoonReading, t_cap: float, sides) -> None:
        detail = ""
        if moon_set.pressed_actual is not None:
            detail = f"{(t_cap - moon_set.pressed_actual) * 1000.0:.0f} ms after the right-click"
        self.logger.row(t_cap, "blue", moon_set, reading, detail=detail)
        self._save_image(sides, reading, moon_set, t_cap, "blue")

    def _finish(self, moon_set: MoonSet, t_cap: float, reason: str, until: float | None = None) -> None:
        moon_set.cancelled = True  # a right-click still waiting is not made any more
        self.active = None
        moon_set.result = "hit" if moon_set.blue_at is not None else "miss"
        self.counters["hits" if moon_set.result == "hit" else "misses"] += 1
        if self.mode == "observe":
            self._attach_user_clicks(moon_set, until if until is not None else moon_set.last_seen + 0.05)
        self.finished.append(moon_set)
        yellow_ms = (moon_set.last_yellow - moon_set.onset) * 1000.0
        detail = [moon_set.result, reason, f"yellow_ms={yellow_ms:.0f}", f"moons={moon_set.max_yellow}"]
        if moon_set.user_click_at is not None:
            detail.append(f"your_click_ms={(moon_set.user_click_at - moon_set.onset) * 1000.0:.0f}")
        if moon_set.pressed_actual is not None:
            detail.append(f"click_ms={(moon_set.pressed_actual - moon_set.onset) * 1000.0:.0f}")
        self.logger.row(t_cap, "set_end", moon_set, detail="; ".join(detail))
        print(self._set_message(moon_set, yellow_ms))

    def _set_message(self, moon_set: MoonSet, yellow_ms: float) -> str:
        where = f"moon set #{moon_set.sid} ({moon_set.sides}, {moon_set.max_yellow} moons)"
        outcome = "turned blue (hit)" if moon_set.result == "hit" else "stayed yellow (miss)"
        if self.mode == "observe":
            if moon_set.user_click_at is None:
                return f"[observe] {where}: no right-click from you -> {outcome}, yellow for {yellow_ms:.0f} ms"
            since = (moon_set.user_click_at - moon_set.onset) * 1000.0
            return f"[observe] {where}: you right-clicked {since:.0f} ms after they appeared -> {outcome}"
        if moon_set.pressed_actual is None:
            return f"[miss] {where}: no right-click ({moon_set.skip_reason or MOONS_GONE})"
        since = (moon_set.pressed_actual - moon_set.onset) * 1000.0
        return f"[{moon_set.result}] {where}: right-click {since:.0f} ms after they appeared -> {outcome}"

    def _on_click_event(self, event, key, moon_set: MoonSet, planned, actual, reason=None) -> None:
        """Called by the press thread."""
        if event == "pressed":
            moon_set.pressed_actual = actual
            self.counters["clicked"] += 1
            self.logger.row(
                actual,
                "clicked",
                moon_set,
                delay_ms=moon_set.planned_delay_ms,
                detail=f"timer_error_ms={(actual - planned) * 1000.0:.2f}",
            )
        elif event == "skipped":
            moon_set.skip_reason = reason
            self.counters["skipped"] += 1
            self.skip_reasons[reason] += 1
            self.logger.row(planned, "skipped", moon_set, detail=reason)
            if reason != MOONS_GONE:
                print(f"[skip] moon set #{moon_set.sid}: no right-click ({reason})")
        else:
            self.logger.row(planned, "click_error", moon_set, detail="the right-click failed")

    def _loop_ms(self):
        return self.loop_ema * 1000.0 if self.loop_ema is not None else ""

    def _save_image(self, sides, reading: MoonReading, moon_set: MoonSet, t_cap: float, tag: str) -> None:
        if sides is None or self.logger.image_dir is None or self.logger.images_saved >= MAX_DEBUG_IMAGES:
            return
        since = (t_cap - moon_set.onset) * 1000.0
        label = (
            f"set #{moon_set.sid} {tag} +{since:.0f} ms | yellow {reading.yellow_left}+{reading.yellow_right} "
            f"blue {reading.blue_left}+{reading.blue_right}"
        )
        self.logger.save_image(f"set{moon_set.sid:03d}_{tag}.jpg", annotate_sides(sides[0], sides[1], reading, label))

    # ----------------------------------------------------------------- your own clicks and keys
    def note_user_click(self, when: float) -> None:
        """Right-button thread: you pressed the right mouse button yourself (observe mode)."""
        self._incoming_clicks.append(when)

    def note_user_key(self, key: str, is_down: bool, when: float | None = None) -> None:
        """Keyboard thread: you pressed one of the move keys 1-4."""
        if not is_down:
            self._keys_down.discard(key)
            return
        if key in self._keys_down:
            return  # Windows repeats a held key; only the first press counts
        self._keys_down.add(key)
        self._incoming_keys.append((self.clock() if when is None else when, key))

    def _take_user_input(self) -> None:
        while self._incoming_clicks:
            when = self._incoming_clicks.popleft()
            self.user_clicks.append(when)
            self.logger.row(when, "your_click", self.active)
        while self._incoming_keys:
            when, key = self._incoming_keys.popleft()
            self.user_keys.append((when, key))
            self.logger.row(when, "your_key", detail=key)

    def _attach_user_clicks(self, moon_set: MoonSet, end: float) -> None:
        """Your clicks from shortly before this wave until its end; each click counts for one wave only."""
        start = moon_set.onset - EARLY_CLICK_S
        mine = []
        while self._next_click < len(self.user_clicks) and self.user_clicks[self._next_click] <= end:
            when = self.user_clicks[self._next_click]
            if when >= start:
                mine.append(when)
            self._next_click += 1
        if mine:
            moon_set.user_click_at = mine[0]  # only the first click on a wave counts in the game
            moon_set.user_clicks = len(mine)

    def _attach_move_key(self, moon_set: MoonSet) -> None:
        for when, key in reversed(self.user_keys):
            if when <= moon_set.onset:
                if moon_set.onset - when <= KEY_TO_MOONS_MAX_S:
                    moon_set.move_key = key
                    moon_set.key_to_moons_ms = (moon_set.onset - when) * 1000.0
                return

    # ----------------------------------------------------------------- hotkeys
    def _register_hotkeys(self) -> None:
        try:
            keyboard.add_hotkey("f8", self._toggle_pause)
            keyboard.add_hotkey("f9", self._request_exit)
            keyboard.add_hotkey("f6", lambda: self._change_ping(-1))
            keyboard.add_hotkey("f7", lambda: self._change_ping(1))
        except Exception as error:
            print(f"Warning: hotkeys are not available ({error}). Close this window to stop the macro.")
        try:
            for key in MOVE_KEYS:
                keyboard.hook_key(key, lambda event, key=key: self.note_user_key(key, event.event_type == "down"))
        except Exception as error:
            print(f"Note: your move keys (1-4) will not be logged ({error}).")

    def _toggle_pause(self) -> None:
        self.paused = not self.paused
        self._reset_requested = True
        print("Paused (F8 to resume)" if self.paused else "Running")

    def _request_exit(self) -> None:
        print("F9 pressed: closing...")
        self.exit_requested = True

    def _change_ping(self, step: int) -> None:
        new_index = min(max(self.ping_index + step, 0), len(PING_RANGES_MS) - 1)
        if new_index == self.ping_index:
            print(f"Ping range is already the {'lowest' if step < 0 else 'highest'}: {ping_range_label(new_index)}")
            return
        self.ping_index = new_index
        self.config["ping_index"] = new_index
        save_config(self.config_path, self.config)
        self.logger.row(self.clock(), "ping_range", detail=ping_range_label(new_index))
        print(f"Ping range: {ping_range_label(new_index)} -> {click_plan_text(new_index)}")
        warning = ping_range_warning(new_index)
        if warning:
            print(warning)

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
        if self._region is None or (region["width"], region["height"]) != (self._region["width"], self._region["height"]):
            self._reset_requested = True
        if region != self._region or source != self._source:
            print(f"Watching: {source}, {region['width']}x{region['height']}")
        self._region = region
        self._bands = band_regions(region)
        self._source = source
        self._frame_size = (region["width"], region["height"])

    def _print_status(self) -> None:
        counters = self.counters
        parts = [f"[{self.mode}]", f"ping {ping_range_label(self.ping_index)}"]
        if self.loop_ema:
            parts.append(f"{1.0 / self.loop_ema:.0f} checks/s")
        parts.append(self._source)
        parts.append(f"moon sets {counters['sets']} (hits {counters['hits']}, misses {counters['misses']})")
        if self.loop_ema and self.loop_ema * 1000.0 > SLOW_LOOP_WARNING_MS:
            parts.append("WARNING: PC too slow for precise timing (close other programs or lower graphics)")
        if self.mode == "play":
            reason = self.focus_check()
            if reason:
                parts.append(f"{reason}: right-clicks are blocked")
        print(" | ".join(parts))

    def run(self) -> None:
        self._register_hotkeys()
        if self.scheduler is not None:
            self.scheduler.start()
        if self.watcher is not None:
            self.watcher.start()
        started = self.clock()
        next_status = started + 2.0
        next_window = started
        try:
            with open_screen_capture() as sct:
                while not self.exit_requested:
                    now = self.clock()
                    if self.seconds is not None and now - started >= self.seconds:
                        print(f"Stopping after {self.seconds:.0f} s.")
                        break
                    if now >= next_window:
                        self._refresh_region(sct)
                        next_window = now + WINDOW_REFRESH_S
                    if self._reset_requested:
                        if self.active is not None:
                            self._finish(self.active, now, "paused or window changed")
                        self._last_cap = None
                        self._reset_requested = False
                    if self.paused:
                        time.sleep(0.05)
                        continue
                    before = self.clock()
                    try:
                        left = np.asarray(sct.grab(self._bands[0]))
                        right = np.asarray(sct.grab(self._bands[1]))
                    except Exception as error:
                        print(f"Screen capture failed ({error}); trying again...")
                        time.sleep(0.5)
                        next_window = 0.0
                        continue
                    after = self.clock()
                    self.process_frame(left, right, (before + after) / 2.0)
                    loop = self.clock() - before
                    self.loop_ema = loop if self.loop_ema is None else 0.9 * self.loop_ema + 0.1 * loop
                    if len(self.loop_times) < 100000:
                        self.loop_times.append(loop)
                    if now >= next_status:
                        self._print_status()
                        next_status = now + STATUS_EVERY_S
                    if self.active is None:
                        time.sleep(0.001)
        finally:
            try:
                keyboard.unhook_all()
            except Exception:
                pass
            if self.scheduler is not None:
                self.scheduler.stop()
            if self.watcher is not None:
                self.watcher.stop()
            if self.active is not None:
                self._finish(self.active, self.clock(), "macro closed")
            self.logger.close()
            lines = self.summary_lines()
            self.logger.write_summary(self.mode, lines)
            print()
            print("\n".join(lines))
            print(f"\nLogs saved in: {self.logger.folder}")

    # ----------------------------------------------------------------- summary
    def summary_lines(self) -> list:
        sets = list(self.finished) + ([self.active] if self.active is not None else [])
        hits = [moon_set for moon_set in sets if moon_set.blue_at is not None]
        misses = [moon_set for moon_set in sets if moon_set.blue_at is None]
        width, height = self._frame_size
        lines = [
            f"Kokushibo macro v{VERSION} - {self.mode} summary ({self.logger.stamp})",
            f"Capture: {self._source}, {width}x{height}",
            f"Ping range: {ping_range_label(self.ping_index)} -> {click_plan_text(self.ping_index)}",
        ]
        if self.loop_times:
            loops = np.array(self.loop_times) * 1000.0
            lines.append(f"Loop time: median {np.median(loops):.1f} ms, 95% under {np.percentile(loops, 95):.1f} ms")
        lines.append(f"Yellow moon sets: {len(sets)} | turned blue (hit): {len(hits)} | stayed yellow (miss): {len(misses)}")
        if sets:
            places = collections.Counter(moon_set.sides for moon_set in sets)
            moons = np.median([moon_set.max_yellow for moon_set in sets])
            lines.append(
                "Moons appeared on: "
                + ", ".join(f"{name} side{'s' if name == 'both' else ''} {count}" for name, count in places.most_common())
                + f" | moons per set: median {moons:.0f}"
            )
        if self.counters["blue_alone"]:
            lines.append(
                f"Blue moons without yellow first: {self.counters['blue_alone']} "
                "(the yellow ones lasted less than one check, or the macro was paused)"
            )
        yellow_ms = [(moon_set.last_yellow - moon_set.onset) * 1000.0 for moon_set in misses]
        if yellow_ms:
            lines.append(f"Yellow moons stayed on screen when missed: median {np.median(yellow_ms):.0f} ms (max {max(yellow_ms):.0f})")
        lines.extend(self._move_lines(sets))
        if self.mode == "observe":
            lines.extend(self._observe_lines(sets))
        else:
            lines.extend(self._play_lines(sets))
        return lines

    def _move_lines(self, sets) -> list:
        by_key = collections.defaultdict(list)
        for moon_set in sets:
            if moon_set.move_key is not None:
                by_key[moon_set.move_key].append(moon_set)
        lines = []
        for key in sorted(by_key):
            group = by_key[key]
            delays = [moon_set.key_to_moons_ms for moon_set in group]
            hits = sum(1 for moon_set in group if moon_set.blue_at is not None)
            lines.append(
                f"Move key {key}: {len(group)} set{'' if len(group) == 1 else 's'}, moons {np.median(delays):.0f} ms after the key "
                f"(min {min(delays):.0f}, max {max(delays):.0f}), hits {hits}"
            )
        return lines

    def _observe_lines(self, sets) -> list:
        clicked = [moon_set for moon_set in sets if moon_set.user_click_at is not None]
        lines = [f"Your right-clicks: {len(self.user_clicks)} (on a moon set: {len(clicked)})"]
        good = [(s.user_click_at - s.onset) * 1000.0 for s in clicked if s.blue_at is not None]
        bad = [(s.user_click_at - s.onset) * 1000.0 for s in clicked if s.blue_at is None]
        if good:
            lines.append(
                f"Your clicks that turned the moons blue: {len(good)}, {min(good):.0f} to {max(good):.0f} ms "
                f"after the moons appeared (median {np.median(good):.0f})"
            )
        if bad:
            shown = ", ".join(f"{value:.0f}" for value in sorted(bad)[:12])
            lines.append(f"Your clicks that left them yellow: {len(bad)}, at {shown} ms after the moons appeared")
        blue_after = [
            (s.blue_at - s.user_click_at) * 1000.0 for s in clicked if s.blue_at is not None and s.blue_at >= s.user_click_at
        ]
        if blue_after:
            lines.append(f"Blue appeared after your click: median {np.median(blue_after):.0f} ms")
        if len(good) >= 5:
            lead = ping_lead_ms(self.ping_index)
            lines.append(
                f"Suggested PERFECT_DELAY_MS: {np.median(good) + lead:.0f} (now {PERFECT_DELAY_MS}) = middle of "
                f"your good clicks + {lead:.0f} ms for your ping range"
            )
        lines.append(f"With this ping range the macro would {click_plan_text(self.ping_index)}")
        return lines

    def _play_lines(self, sets) -> list:
        counters = self.counters
        lines = [f"Right-clicks: {counters['clicked']} | not made: {counters['skipped']} | late: {counters['late']}"]
        for reason, count in self.skip_reasons.most_common():
            lines.append(f"   not made because {reason}: {count}")
        clicked = [moon_set for moon_set in sets if moon_set.pressed_actual is not None]
        if clicked:
            offsets = [(s.pressed_actual - s.onset) * 1000.0 for s in clicked]
            lines.append(
                f"Right-click after the moons appeared: median {np.median(offsets):.0f} ms "
                f"(planned {click_delay_ms(self.ping_index):.0f})"
            )
            blue_after = [
                (s.blue_at - s.pressed_actual) * 1000.0 for s in clicked if s.blue_at is not None and s.blue_at >= s.pressed_actual
            ]
            if blue_after:
                lines.append(f"Blue appeared after the right-click: median {np.median(blue_after):.0f} ms")
            hit_rate = 100.0 * sum(1 for s in clicked if s.blue_at is not None) / len(clicked)
            lines.append(f"Hit rate of the right-clicks: {hit_rate:.0f}%")
        return lines


# =============================================================================
# Start
# =============================================================================
def ask_choice(title: str, options, default_index: int) -> int:
    while True:
        print(title)
        for number, text in enumerate(options, start=1):
            print(f"  {number}) {text}")
        raw = input(f"Choose 1-{len(options)} [Enter = {default_index + 1}]: ").strip()
        if raw == "":
            return default_index
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print("Invalid choice, try again.\n")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Kokushibo moon macro for Anime Battle Arena (ping-aware).")
    parser.add_argument("--mode", choices=("play", "observe"), help="skip the mode question")
    parser.add_argument(
        "--ping",
        type=int,
        choices=range(1, len(PING_RANGES_MS) + 1),
        metavar="1-6",
        help="skip the ping question (1 = 0-50 ms ... 6 = 250-300 ms)",
    )
    parser.add_argument("--seconds", type=float, help="stop automatically after this many seconds")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    if not IS_WINDOWS:
        print("This macro only works on Windows.")
        return 1
    args = parse_args(argv)
    folder = os.path.dirname(os.path.abspath(__file__))
    config_path = os.path.join(folder, CONFIG_FILE_NAME)
    config = load_config(config_path)

    print("=" * 64)
    print(f" Kokushibo Moon Macro for Anime Battle Arena - v{VERSION} (ping-aware)")
    print("=" * 64)
    if args.mode:
        mode = args.mode
    else:
        choice = ask_choice(
            "Mode:",
            ["Play (right-clicks for you)", "Observe only (no clicks, saves a log for calibration)"],
            0,
        )
        mode = ("play", "observe")[choice]
        print()

    saved = config.get("ping_index")
    default_ping = saved if isinstance(saved, int) and 0 <= saved < len(PING_RANGES_MS) else DEFAULT_PING_INDEX
    if args.ping:
        ping_index = args.ping - 1
    else:
        print("To see your ping in Roblox: Esc > Settings > Performance Stats = On (or press Shift+F3).")
        labels = [ping_range_label(index) for index in range(len(PING_RANGES_MS))]
        labels[-1] += " (also for higher ping)"
        ping_index = ask_choice("Your ping range:", labels, default_ping)
    config["ping_index"] = ping_index
    save_config(config_path, config)

    print()
    print(f"Mode: {mode.upper()} | ping {ping_range_label(ping_index)} -> {click_plan_text(ping_index)}")
    warning = ping_range_warning(ping_index)
    if warning:
        print(warning)
    print("Hotkeys: F8 pause/resume | F9 exit | F6 lower ping range | F7 higher ping range")
    if mode == "observe":
        print("Observe mode: the macro clicks nothing. Use Kokushibo's moves (1-4) on the training dummy and")
        print("right-click yourself when the yellow moons appear (hits and misses both help), then press F9.")
    else:
        print("Right-clicks only while Roblox is the active window and the mouse is inside it.")
        print("Do not right-click yourself when the moons appear: the macro does it.")
    print()

    with WindowsTiming():
        app = App(mode, ping_index, folder, seconds=args.seconds)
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
