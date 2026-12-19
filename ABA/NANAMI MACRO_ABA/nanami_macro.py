"""
Nanami Timing Bar Macro for Anime Battle Arena (Roblox), ping-aware version (v1.3, beta).

What it does
    After some moves, a white bar with a red mark appears on the other player and a black line
    slides along it. Left-clicking when the black line reaches the red mark is the timing hit.
    This macro finds the bar at any angle and size (near or far), follows the black line and
    left-clicks just before it reaches the red mark, earlier for a higher ping range. A hit turns
    the screen black for a moment, so the macro also counts hits and misses.

How to run
    Double-click INICIAR_NANAMI.bat, or:  python nanami_macro.py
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

VERSION = "1.3"

# =============================================================================
# SETTINGS (safe to tweak)
# =============================================================================
PING_RANGES_MS = ((0, 50), (50, 100), (100, 150), (150, 200), (200, 250), (250, 300))
DEFAULT_PING_INDEX = 2  # 100-150 ms

# How much earlier the click is made:
#     PING_FACTOR x (middle of your ping range) + BASE_LEAD_MS
# Roblox shows the ping as a round trip (your PC -> server -> your PC).
PING_FACTOR = 1.0
BASE_LEAD_MS = 15.0
EXTRA_DELAY_MS = 0.0  # fine-tune: positive = click later, negative = earlier (the observe mode measures it)

CLICK_HOLD_MS = 35.0
REQUIRE_ROBLOX_FOCUS = True  # click only with Roblox in front and the mouse inside its window

# =============================================================================
# DETECTION (measured on a 1280x720 video of the game; bar parts are shares of the bar length,
# so near and far bars work the same)
# =============================================================================
RED_MIN = 170  # the red mark: red above this, green and blue below RED_MAX_OTHER
RED_MAX_OTHER = 90
RED_MARK_MAX = 0.04  # longest side of the red mark, share of the window height (damage numbers are bigger)
WHITE_MIN = 220  # the white bar
TOPHAT_MIN = 12  # far bars are blurred: a thin line this much brighter than around it also counts as white
TOPHAT_SIZE = 0.009  # share of the window height: bright areas wider than this are not thin lines
NEAR_WHITE_MIN = 212  # the bar next to the red mark, blurred when far
ROI_HALF = 0.30  # the bar is measured in a square of this half-size (share of the height) around its red mark
SMALL_WINDOW = 0.06  # first, a quick look for a bright line through the red mark in this half-size
STRIP_HALF = 0.08  # then the bar is measured in a straight strip this wide on each side (share of the height)
BAR_MIN_PX = 30  # shortest bar in pixels (the bar is about 0.25 of the height near the target, smaller far away)
RAY_ANGLES = np.radians(np.arange(0.0, 180.0, 1.0))  # directions, 1 degree apart, for the search across the red mark
RAY_TURN_MAX = 25  # degrees: the bar crosses its red mark about at a right angle (the 3D view tilts it a bit)
RAY_MARK_ELONGATION = 1.6  # the red mark is at least this much longer than wide
RAY_REACH_MAX = 80  # pixels walked from the red mark on each side
RAY_GAP_MAX = 6  # pixels without line that still continue it (the red mark and the black line)
RAY_SIDE_PX = 6.0  # a line pixel must not be bright this far on both sides (a bright area is not a line)
RAY_MIN_PX = 24  # line pixels needed along the best direction, both sides together
_RAY_CACHE: dict = {}
MAX_RED_CANDIDATES = 8  # red marks examined per screen picture (red_candidates says in which order)
HINT_RADIUS = 0.08  # share of the height: red marks this close to where the bar was are examined first
MIN_TICKS = 5  # white ticks across the bar (the real bar has about 10, one every 0.10 of its length)
TICK_SPACING = (0.035, 0.14)  # accepted tick spacing, share of the white line (it can run into other white things)
TICK_OFFSET = 0.02  # ticks stick out about 0.033 of the bar length on each side; the bar itself about 0.01
BLACK_SIDES = (0.06, 0.08)  # the black line sticks out about 0.09 of the bar on each side: it is looked for
# beyond the red mark (0.04, drawn over the black line) and beyond the ticks (0.033)
BLACK_MAX_WIDTH = 0.045  # the black line is thin (about 0.012 of the bar): wider dark things are behind the bar
BLACK_SIDE_MAX = 95  # the black line above and below the bar (blurred far away: up to about 80)
BLACK_ON_BAR_MAX = 125  # the black line on the white bar (a thin blurred line only greys it)
RULER_AGREE = 1.15  # three looks in a row whose rulers agree this well replace a misread first ruler
MAX_RED_SHARE = 0.06  # red around a real bar is only its mark (about 0.01); "PRESS G" is mostly red
BAR_TICK_STEPS = 10  # the bar is 10 tick spacings long and its red mark sits on a tick (0.3 or 0.7 of it)
RULER_JUMP = 1.35  # a look whose ruler differs more than this from the bar's misread the ticks: ignored
MAX_JUMP = 0.06  # bar lengths the black line may seem to move between two looks, plus MAX_LINE_SPEED per second
MAX_LINE_SPEED = 2.0  # (looks can be missing for a while when the bar spins in over other things)
LAST_CHANCE_S = 0.15  # after the last look, the black line's place is guessed from its speed for this long:
# the bar often vanishes for a moment right when the black line covers the red mark
LAST_CHANCE_LEFT = 0.035  # ... when the black line was this close to the mark (it crawls over the mark slowly)

# TIMING (measured: the black line comes fast, then creeps into the red mark)
ALIGN_TOL = 0.011  # share of the bar still to go when the click lands (hits: -0.02 to 0.025, early misses: 0.03+)
CREEP_SPEED = 0.12  # bar lengths per second of the black line in its slow last part
MISSED_BY = 0.005  # no click when the black line already passed the red mark by more than this
APPROACH_WINDOW_S = 0.5  # the black line must have come MIN_APPROACH closer within this time before a click:
MIN_APPROACH = 0.015  # a bar frozen after a click is never clicked (frozen, it moves less than 0.005)
FIT_MIN_SAMPLES = 3
BAR_GONE_S = 0.30
BAR_STALE_S = 0.15  # never click when the bar was not seen for this long
BLACKOUT_MAX = 40  # a hit turns the screen almost black for ~0.15 s (brightness about 8, normal about 180)
RESULT_WAIT_S = 0.60  # a click is a miss when no black screen comes within this time
MAX_DEBUG_IMAGES = 80
MAX_REFUSED_IMAGES = 20  # pictures of red marks that were not a bar (the rest is kept for the bars)
STATIC_S = 3.0  # a red mark seen in the same spot this long without a break is part of the screen, not a bar
STATIC_GAP_S = 0.35  # (a break this long starts the count again: two bars in the same spot have longer breaks)
STATIC_CELL_PX = 6

SPIN_WINDOW_S = 0.003
SLOW_LOOP_WARNING_MS = 60.0
STATUS_EVERY_S = 5.0
WINDOW_REFRESH_S = 1.0
MAX_LOG_SESSIONS = 10

CONFIG_FILE_NAME = "bar_config.json"
LOG_DIR_NAME = "debug_bar"
CLICK_KEY = "m1"
BAR_GONE = "the bar was already gone"

IS_WINDOWS = os.name == "nt"


# =============================================================================
# Ping helpers
# =============================================================================
def ping_range_label(index: int) -> str:
    low, high = PING_RANGES_MS[index]
    return f"{low}-{high} ms"


def lead_seconds(index: int) -> float:
    low, high = PING_RANGES_MS[index]
    return (PING_FACTOR * (low + high) / 2.0 + BASE_LEAD_MS - EXTRA_DELAY_MS) / 1000.0


# =============================================================================
# Windows helpers (Roblox window, focus, mouse, timer precision)
# =============================================================================
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_VK_LBUTTON = 0x01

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


def left_button_down() -> bool:
    return bool(_user32.GetAsyncKeyState(_VK_LBUTTON) & 0x8000)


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
# Clicking and your own clicks
# =============================================================================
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
        self._thread = threading.Thread(target=self._run, name="bar-clicker", daemon=True)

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


class ButtonWatcher:
    """Observe mode: notes the moments you press the left mouse button yourself (checks every 2 ms)."""

    def __init__(self, on_press, is_down=None, clock=time.perf_counter, interval_s: float = 0.002):
        self._on_press = on_press
        self._is_down = is_down or left_button_down
        self._clock = clock
        self._interval = interval_s
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=self._run, name="bar-left-button", daemon=True)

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
# Finding the bar
# =============================================================================
@dataclass
class BarReading:
    t_red: float  # red mark position along the white line (0 = one end, 1 = the other)
    t_black: float | None  # black line position on the white line (longest dark crossing), None if not seen
    blacks: list  # every black-line position found on the white line
    length: float  # white line length in pixels (it can run into other white things next to the bar)
    center: tuple  # middle of the white line on the screen picture (x, y)
    ticks: int = 0
    box: tuple = (0, 0, 1, 1)  # area of the screen picture around the bar (x0, y0, x1, y1)
    ruler: float = 0.0  # the bar's real length in pixels: BAR_TICK_STEPS tick spacings
    offsets: list = field(default_factory=list)  # every black line position from the red mark, in rulers
    offset: float | None = None  # the longest black line's position from the red mark, in rulers
    axis: tuple = (1.0, 0.0)  # direction of the bar on the screen (positive offsets are on this side)
    mark: tuple = (0.0, 0.0)  # the red mark on the screen picture (x, y)


def color_mask(image, low, high):
    """0/255 mask of the pixels between low and high (BGR order), for BGR or BGRA pictures."""
    extra = image.shape[2] - 3
    return cv2.inRange(image, tuple(low) + (0,) * extra, tuple(high) + (255,) * extra)


RED_LOW, RED_HIGH = (0, 0, RED_MIN + 1), (RED_MAX_OTHER - 1, RED_MAX_OTHER - 1, 255)
WHITE_LOW, WHITE_HIGH = (WHITE_MIN + 1,) * 3, (255, 255, 255)


def red_candidates(frame, hint=None) -> list:
    """Small pure-red marks with white right next to them (the mark sits on the white bar), as (x, y, long side
    angle or None). The screen has many red things bigger than a far bar's mark (buttons, damage numbers), so the
    order is: marks near hint (where the bar was last seen), then long thin marks, then the rest, biggest first.
    hint = (x, y, angle of the mark's long side or None) of the bar being followed."""
    mask = color_mask(frame, RED_LOW, RED_HIGH)
    if cv2.countNonZero(mask) == 0:
        return []
    count, labels, stats, centers = cv2.connectedComponentsWithStats(mask, connectivity=8)
    height, width = frame.shape[:2]
    limit = RED_MARK_MAX * height
    found = []
    for index in range(1, count):
        x, y, w, h, area = (int(value) for value in stats[index])
        if area < 3 or max(w, h) > limit:
            continue
        near = max(3, max(w, h))
        box = frame[max(0, y - near): min(height, y + h + near), max(0, x - near): min(width, x + w + near)]
        near_white = cv2.inRange(box[:, :, :3], (NEAR_WHITE_MIN,) * 3, (255, 255, 255))
        if cv2.countNonZero(near_white) < 2:
            continue
        if cv2.countNonZero(color_mask(box, RED_LOW, RED_HIGH)) > 2.5 * area:
            continue  # a piece of a big red panel, not a small mark
        found.append((float(centers[index][0]), float(centers[index][1]), area, index, (x, y, w, h)))
    marks = []
    for cx, cy, area, index, (x, y, w, h) in found:
        ys, xs = np.nonzero(labels[y: y + h, x: x + w] == index)
        marks.append((cx, cy, area, mark_axis(xs, ys)))
    near_px = HINT_RADIUS * height

    def order(item):
        cx, cy, area, axis = item
        if hint is not None:
            distance = float(np.hypot(cx - hint[0], cy - hint[1]))
            if distance < near_px:
                return (0, distance)
        return (1 if axis is not None else 2, -area)

    marks.sort(key=order)
    chosen = [(cx, cy, axis) for cx, cy, _area, axis in marks[:MAX_RED_CANDIDATES]]
    if hint is not None and not any(np.hypot(cx - hint[0], cy - hint[1]) <= 4.0 for cx, cy, _axis in chosen):
        # the black line is drawn over the red mark and can hide it: look where the mark was anyway (the ticks
        # then say exactly where the mark is)
        chosen.insert(0, (float(hint[0]), float(hint[1]), hint[2] if len(hint) > 2 else None))
    return chosen


def mark_axis(xs, ys):
    """Angle (radians) of the long side of a red mark from its pixels, or None when it is not long and thin.
    The real mark is a small rectangle standing across the bar (about 3 times longer than wide)."""
    if len(xs) < 4:
        return None
    values, vectors = np.linalg.eigh(np.cov(np.stack([xs, ys]).astype(np.float64)))
    if values[1] < RAY_MARK_ELONGATION ** 2 * max(values[0], 1.0 / 12.0):
        return None
    return float(np.arctan2(vectors[1, 1], vectors[0, 1]))


def _sample(roi, along, normal, offset):
    """Pixels at one distance across the bar, for every step along it: (inside the picture?, BGR values)."""
    xs = np.rint(along[:, 0] + normal[0] * offset).astype(int)
    ys = np.rint(along[:, 1] + normal[1] * offset).astype(int)
    inside = (xs >= 0) & (xs < roi.shape[1]) & (ys >= 0) & (ys < roi.shape[0])
    pixels = roi[np.clip(ys, 0, roi.shape[0] - 1), np.clip(xs, 0, roi.shape[1] - 1), :3]
    return inside, pixels


def bright_mask(frame, height=None):
    """0/255 mask of pure white pixels and of thin lines clearly brighter than what is around them.
    height = the window height (the part of the picture can be smaller)."""
    height = height or frame.shape[0]
    channels = cv2.split(frame)
    b, g, r = channels[0], channels[1], channels[2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGRA2GRAY if frame.shape[2] == 4 else cv2.COLOR_BGR2GRAY)
    size = max(5, int(round(TOPHAT_SIZE * height)) | 1)
    tophat = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_RECT, (size, size)))
    low = cv2.min(cv2.min(b, g), r)
    spread = cv2.subtract(cv2.max(cv2.max(b, g), r), low)
    thin = cv2.bitwise_and(cv2.compare(tophat, TOPHAT_MIN, cv2.CMP_GE), cv2.compare(gray, 170, cv2.CMP_GE))
    thin = cv2.bitwise_and(thin, cv2.compare(spread, 60, cv2.CMP_LE))
    return cv2.bitwise_or(cv2.compare(low, WHITE_MIN, cv2.CMP_GT), thin)


def bar_direction(mask, center):
    """Angle (radians) of the strongest bright line through center, or None. Cheap: one histogram
    of the angles of the bright pixels around the point (the bar gives a peak, the rest is spread)."""
    ys, xs = np.nonzero(mask)
    if len(xs) < 12:
        return None
    dx = xs - center[0]
    dy = ys - center[1]
    keep = dx * dx + dy * dy >= 9.0  # not the red mark itself
    if np.count_nonzero(keep) < 12:
        return None
    angles = np.degrees(np.arctan2(dy[keep], dx[keep])) % 180.0
    histogram = np.bincount(np.rint(angles).astype(int) % 180, minlength=180).astype(np.float64)
    smooth = histogram + np.roll(histogram, 1) + np.roll(histogram, -1)
    peak = int(np.argmax(smooth))
    if smooth[peak] < max(12.0, 3.0 * float(np.median(smooth))):
        return None
    return float(np.radians(peak))


def _ray_offsets(reach: int):
    """Pixel offsets of the rays from a red mark, as [angle, side, across, step] (x and y), cached per reach."""
    cached = _RAY_CACHE.get(reach)
    if cached is None:
        steps = np.arange(1, reach + 1, dtype=np.float64)[None, None, None, :]
        cos = np.cos(RAY_ANGLES)[:, None, None, None]
        sin = np.sin(RAY_ANGLES)[:, None, None, None]
        side = np.array([1.0, -1.0])[None, :, None, None]
        across = np.array([-RAY_SIDE_PX, -1.0, 0.0, 1.0, RAY_SIDE_PX])[None, None, :, None]
        cached = (side * cos * steps - sin * across, side * sin * steps + cos * across)
        _RAY_CACHE[reach] = cached
    return cached


def bar_direction_rays(mask, center, mark, picture):
    """Angle (radians) of the bar through the red mark at center, or None. Used when the angle histogram finds
    no clear peak, which happens with far bars on busy backgrounds (text, floor tiles). The bar is a thin
    bright line crossing its long thin red mark (mark = angle of the mark's long side): walk out from the mark
    along the directions across it, on both sides, counting the pixels that are bright on the line but not on
    both sides of it (a big bright area is not a line), until a gap. The direction with the longest line wins."""
    height, width = mask.shape[:2]
    if cv2.countNonZero(color_mask(picture, RED_LOW, RED_HIGH)) > MAX_RED_SHARE * height * width:
        return None  # a red panel ("PRESS G"), not a bar with only its small mark
    reach = int(max(8, min(RAY_REACH_MAX, max(height, width) // 2)))
    across_mark = int(round(np.degrees(mark) + 90.0))
    turns = np.arange(-RAY_TURN_MAX, RAY_TURN_MAX + 1)
    rows = (across_mark + turns) % len(RAY_ANGLES)
    dx, dy = _ray_offsets(reach)
    xs = np.rint(center[0] + dx[rows]).astype(np.intp)
    ys = np.rint(center[1] + dy[rows]).astype(np.intp)
    inside = (xs >= 0) & (xs < width) & (ys >= 0) & (ys < height)
    lit = inside & (mask[np.clip(ys, 0, height - 1), np.clip(xs, 0, width - 1)] > 0)
    line = lit[:, :, 1:4, :].any(axis=2) & ~(lit[:, :, 0, :] & lit[:, :, 4, :])
    # each ray ends where more than RAY_GAP_MAX steps in a row have no line (the red mark and the black
    # line in the middle are shorter gaps than that)
    run_gap = RAY_GAP_MAX + 1
    dark = np.cumsum(~line, axis=2, dtype=np.int32)
    dark = np.concatenate([np.zeros(line.shape[:2] + (1,), np.int32), dark], axis=2)
    gap_found = (dark[:, :, run_gap:] - dark[:, :, :-run_gap]) >= run_gap
    first_gap = np.where(gap_found.any(axis=2), gap_found.argmax(axis=2), reach)
    counted = np.cumsum(line, axis=2, dtype=np.int32)
    before = np.take_along_axis(counted, np.clip(first_gap - 1, 0, reach - 1)[:, :, None], axis=2)[:, :, 0]
    score = np.where(first_gap > 0, before, 0).sum(axis=1).astype(np.float64)
    best = int(np.argmax(score))
    if score[best] < RAY_MIN_PX:
        return None
    # thick bars light up a few neighbouring angles: take the middle of that plateau
    low = high = 0
    while best - low - 1 >= 0 and score[best - low - 1] >= 0.95 * score[best]:
        low += 1
    while best + high + 1 < len(score) and score[best + high + 1] >= 0.95 * score[best]:
        high += 1
    return float(np.radians(across_mark + turns[best] + (high - low) / 2.0))


def _mask_at(mask, along, normal, offset):
    """Mask values at one distance across the bar, for every step along it."""
    xs = np.rint(along[:, 0] + normal[0] * offset).astype(int)
    ys = np.rint(along[:, 1] + normal[1] * offset).astype(int)
    inside = (xs >= 0) & (xs < mask.shape[1]) & (ys >= 0) & (ys < mask.shape[0])
    return inside & (mask[np.clip(ys, 0, mask.shape[0] - 1), np.clip(xs, 0, mask.shape[1] - 1)] > 0)


def _runs(flags) -> list:
    """(first, last) indexes of each run of True values."""
    runs, start = [], None
    for index, flag in enumerate(flags):
        if flag and start is None:
            start = index
        elif not flag and start is not None:
            runs.append((start, index - 1))
            start = None
    if start is not None:
        runs.append((start, len(flags) - 1))
    return runs


def _white_run(mask, center, unit, normal, reach: int, gap_max: int):
    """Steps (along the axis, from the red mark) where the white bar starts and ends, or None."""
    steps = np.arange(-reach, reach + 1, 1.0)
    along = center[None, :] + unit[None, :] * steps[:, None]
    white = np.zeros(len(steps), bool)
    for k in (-1, 0, 1):  # thin bars can fall between pixels
        white |= _mask_at(mask, along, normal, k)
    middle = reach
    ends = []
    for direction in (-1, 1):
        last, index = middle, middle
        while 0 < index < len(steps) - 1:
            index += direction
            if white[index]:
                last = index
            elif abs(index - last) > gap_max:
                break
        ends.append(steps[last])
    start, end = ends
    if end - start < BAR_MIN_PX or not white[max(0, middle - gap_max): middle + gap_max + 1].any():
        return None
    return float(start), float(end), steps, along, white


def tick_grid(centers, length):
    """(spacing, red mark position, ticks on the grid) of the ticks around a red mark at 0, or None.
    The bar's ticks sit at whole numbers of spacings from its mark. The spacing chosen is the one that puts the most
    ticks on its grid while leaving few of the grid's places empty (half the spacing fits every tick too, but leaves
    every other place empty), so extra marks (the black line) and missing ticks (hidden by the mark) do not change
    it. A straight line through the ticks on the grid then gives the exact spacing and the mark's exact place."""
    ticks = np.asarray(centers, np.float64)
    useful = np.abs(ticks[np.abs(ticks) >= 2.0])
    if len(useful) < 3:
        return None
    low = max(3.0, TICK_SPACING[0] * length)
    high = max(low + 1.0, 0.25 * length)
    candidates = (useful[:, None] / np.arange(1, 13, dtype=np.float64)[None, :]).ravel()
    candidates = np.unique(np.round(candidates[(candidates >= low) & (candidates <= high)], 1))
    if len(candidates) == 0:
        return None
    steps = np.round(ticks[None, :] / candidates[:, None])
    tolerance = np.maximum(1.0, 0.15 * candidates)[:, None]
    on = (np.abs(ticks[None, :] - steps * candidates[:, None]) <= tolerance) & (steps != 0)
    matches = on.sum(axis=1)
    lowest = np.where(on, steps, np.inf).min(axis=1)
    highest = np.where(on, steps, -np.inf).max(axis=1)
    spread = np.where(matches > 0, highest - lowest + 1 - ((lowest <= 0) & (highest >= 0)), 0)
    score = np.where(matches >= 3, matches - 0.5 * np.maximum(spread - matches, 0), -np.inf)
    if not np.isfinite(score.max()):
        return None
    best = int(np.flatnonzero(score == score.max())[-1])  # ties: the longest spacing
    spacing, red_at = float(candidates[best]), 0.0
    chosen = on[best]
    if np.ptp(steps[best][chosen]) >= 2:
        slope, intercept = np.polyfit(steps[best][chosen], ticks[chosen], 1)
        if slope > 0:
            spacing, red_at = float(slope), float(intercept)
    return spacing, red_at, int(np.count_nonzero(chosen))


def straight_strip(frame, center, angle: float, reach: int, half_width: int):
    """A straight picture of the line through center at this angle: x goes along the line (center at
    x = reach), y goes across it (center at y = half_width)."""
    c, s = float(np.cos(angle)), float(np.sin(angle))
    matrix = np.array([[c, -s, center[0] - c * reach + s * half_width],
                       [s, c, center[1] - s * reach - c * half_width]], np.float32)
    size = (2 * reach + 1, 2 * half_width + 1)
    return cv2.warpAffine(frame, matrix, size, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=(128, 128, 128, 255))


def bar_at(frame, red_xy, bright=None):
    """(the white bar through this red mark, None) or (None, why it is not a bar)."""
    height, width = frame.shape[:2]
    cx, cy = red_xy[0], red_xy[1]
    mark = red_xy[2] if len(red_xy) > 2 else None
    gap_max = max(4, int(0.015 * height))
    # Stage 1 (cheap): is there a bright line through the red mark, and in which direction?
    small = max(24, int(SMALL_WINDOW * height))
    sx0, sy0 = max(0, int(cx) - small), max(0, int(cy) - small)
    sx1, sy1 = min(width, int(cx) + small + 1), min(height, int(cy) + small + 1)
    near = bright[sy0:sy1, sx0:sx1] if bright is not None else bright_mask(frame[sy0:sy1, sx0:sx1], height)
    angle = bar_direction(near, (cx - sx0, cy - sy0))
    if angle is None and mark is not None:  # far bars on busy backgrounds: walk across the red mark instead
        angle = bar_direction_rays(near, (cx - sx0, cy - sy0), mark, frame[sy0:sy1, sx0:sx1])
    if angle is None:
        return None, "no white line through the red mark"
    # Stage 2: a straight strip along that direction; the bar becomes horizontal in it
    reach = int(ROI_HALF * height)
    strip_half = max(12, int(STRIP_HALF * height))
    world = np.array([cx, cy], np.float64)
    center = np.array([reach, strip_half], np.float64)
    unit = np.array([1.0, 0.0])
    normal = np.array([0.0, 1.0])
    run = None
    for _attempt in range(2):  # the second pass uses the angle fitted to the bar's own pixels
        roi = straight_strip(frame, world, angle, reach, strip_half)
        white = bright_mask(roi, height)
        run = _white_run(white, center, unit, normal, reach, gap_max)
        if run is None:
            return None, "white line too short"
        start, end, steps, along, on_white = run
        if _attempt == 1:
            break
        band_rows = white[strip_half - 3: strip_half + 4, :]
        ys, xs = np.nonzero(band_rows)
        keep = (xs - reach >= start) & (xs - reach <= end)
        if np.count_nonzero(keep) < 10:
            break
        points = np.stack([xs[keep], ys[keep] + strip_half - 3], axis=1).astype(np.float32)
        vx, vy, px, py = cv2.fitLine(points, cv2.DIST_L2, 0, 0.01, 0.01).ravel()
        if vx < 0:
            vx, vy = -vx, -vy
        t = (reach - px) * vx + (strip_half - py) * vy
        across = (py + t * vy) - strip_half  # the red mark projected on the fitted line
        world_unit = np.array([np.cos(angle), np.sin(angle)])
        world_normal = np.array([-world_unit[1], world_unit[0]])
        world = world + world_normal * across + world_unit * ((px + t * vx) - reach)
        angle = angle + float(np.arctan2(vy, vx))
    length = end - start
    t_red = -start / length
    if not 0.03 <= t_red <= 0.97:
        return None, f"red mark at the end of the line ({t_red:.2f})"
    inside_bar = (steps >= start) & (steps <= end)
    bar_steps = steps[inside_bar]
    bar_along = along[inside_bar]
    # Ticks: white on both sides of the bar, about every 0.10 of its length
    half_width = 0  # the bar's own half width (most steps have no tick)
    for k in range(1, 6):
        if np.mean(_mask_at(white, bar_along, normal, k) & _mask_at(white, bar_along, normal, -k)) > 0.5:
            half_width = k
        else:
            break
    side = max(half_width + 1, 2, int(round(TICK_OFFSET * length)))
    tick = _mask_at(white, bar_along, normal, side) & _mask_at(white, bar_along, normal, -side)
    tick_runs = _runs(tick)
    centers_ = [(bar_steps[a] + bar_steps[b]) / 2.0 for a, b in tick_runs]
    if len(centers_) < MIN_TICKS:
        return None, f"only {len(centers_)} ticks"
    grid = tick_grid(centers_, length)
    if grid is None:
        return None, "ticks not evenly spaced"
    spacing_px, red_at, on_grid = grid
    spacing = spacing_px / length
    if not TICK_SPACING[0] <= spacing <= TICK_SPACING[1]:
        return None, f"ticks every {spacing:.2f} of the line"
    # The ticks are the bar's ruler: the bar is BAR_TICK_STEPS spacings long whatever white is around it
    ruler = BAR_TICK_STEPS * spacing_px
    if abs(red_at) > max(1.5, 0.3 * spacing_px):
        return None, "red mark not on a tick"
    # the bar's own ticks are evenly spaced around the mark (text and stripes are not); white things past the
    # bar's ends can add a few more, so only the ticks within the bar's length count
    tick_at = np.array(centers_, np.float64)
    within = int(np.count_nonzero(np.abs(tick_at - red_at) <= 0.75 * ruler))
    if on_grid < MIN_TICKS or on_grid < 0.7 * within:
        return None, f"ticks not evenly spaced ({on_grid} of {within})"
    # Red around the bar: a real bar has only its small mark
    reds, total = 0, 0
    band = min(strip_half, max(2, int(round(0.10 * length))))
    for k in range(-band, band + 1, max(1, band // 5)):
        inside, pixels = _sample(roi, bar_along, normal, k)
        pixels = pixels.astype(np.int16)
        is_red = (pixels[:, 2] > RED_MIN) & (pixels[:, 1] < RED_MAX_OTHER) & (pixels[:, 0] < RED_MAX_OTHER)
        reds += int(np.count_nonzero(inside & is_red))
        total += int(np.count_nonzero(inside))
    if total and reds / total > MAX_RED_SHARE:
        return None, f"too much red around ({reds / total:.2f})"
    # The black line crosses the bar: dark above and below the bar (beyond the red mark and the ticks) and dark on
    # the bar itself too, or red where the red mark is drawn over it. Dark things behind the bar never darken the
    # bar, and they are wider than the thin black line.
    scale = ruler if 0.6 * length <= ruler <= 1.6 * length else length
    sides = np.zeros(len(bar_steps), int)
    for fraction in BLACK_SIDES:
        for sign in (-1, 1):
            inside, pixels = _sample(roi, bar_along, normal, sign * max(1, int(round(fraction * scale))))
            sides += (inside & (pixels.max(axis=1) < BLACK_SIDE_MAX)).astype(int)
    inside, pixels = _sample(roi, bar_along, normal, 0)
    pixels = pixels.astype(np.int16)
    on_bar = pixels.max(axis=1) < BLACK_ON_BAR_MAX
    on_mark = np.abs(bar_steps - red_at) <= 0.045 * scale
    reddish = (pixels[:, 2] >= 90) & (pixels[:, 2] * 2 >= 3 * np.maximum(pixels[:, 1], pixels[:, 0]))
    on_bar |= on_mark & reddish
    widest = max(4.0, BLACK_MAX_WIDTH * scale)
    dark_runs = [(a, b) for a, b in _runs(inside & on_bar & (sides >= 2 * len(BLACK_SIDES) - 1))
                 if bar_steps[b] - bar_steps[a] + 1.0 <= widest]
    middles = [(bar_steps[a] + bar_steps[b]) / 2.0 for a, b in dark_runs]
    blacks = [float((middle_ - start) / length) for middle_ in middles]
    offsets = [float((middle_ - red_at) / ruler) for middle_ in middles]
    t_black = offset = None
    if dark_runs:
        longest = max(range(len(dark_runs)), key=lambda index: dark_runs[index][1] - dark_runs[index][0])
        t_black, offset = blacks[longest], offsets[longest]
    world_unit = np.array([np.cos(angle), np.sin(angle)])
    mark_xy = world + world_unit * red_at
    middle = world + world_unit * (start + end) / 2.0
    corners = [world + world_unit * start, world + world_unit * end]
    pad = int(0.15 * length) + 6
    box = (
        max(0, int(min(c[0] for c in corners)) - pad),
        max(0, int(min(c[1] for c in corners)) - pad),
        min(width, int(max(c[0] for c in corners)) + pad),
        min(height, int(max(c[1] for c in corners)) + pad),
    )
    reading = BarReading(float(t_red), t_black, blacks, float(length), (float(middle[0]), float(middle[1])),
                         len(centers_), box, float(ruler), offsets, offset,
                         (float(world_unit[0]), float(world_unit[1])), (float(mark_xy[0]), float(mark_xy[1])))
    return reading, None


def read_bars(frame, rejected=None, hint=None) -> list:
    """Every bar found on this screen picture (BGR or BGRA). Red marks that are not on a bar go to rejected.
    hint = where the bar's red mark was last seen (its red marks are examined first)."""
    readings = []
    for red in red_candidates(frame, hint):
        reading, why = bar_at(frame, red)
        if reading is not None:
            if all(np.hypot(reading.center[0] - other.center[0], reading.center[1] - other.center[1]) > 5 for other in readings):
                readings.append(reading)
        elif rejected is not None:
            rejected.append((red, why))
    return readings


def is_blackout(frame) -> bool:
    """A hit turns the whole screen almost black for a moment."""
    return float(frame[::16, ::16, :3].mean()) < BLACKOUT_MAX


# =============================================================================
# Logs (debug_bar folder)
# =============================================================================
CSV_FIELDS = ["time_s", "event", "bar", "length", "ruler", "t_red", "offset", "left", "lead_ms", "ping_range", "loop_ms",
              "detail"]
_SESSION_PATTERN = re.compile(r"^(play|observe)_(\d{8}_\d{6})")


class SessionLogger:
    def __init__(self, folder: str, mode: str, start_time: float):
        os.makedirs(folder, exist_ok=True)
        self.folder = folder
        self.start_time = start_time
        self.stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._rotate()
        self.csv_path = os.path.join(folder, f"{mode}_{self.stamp}.csv")
        self.image_dir = os.path.join(folder, f"{mode}_{self.stamp}_images")
        self.images_saved = 0
        self._lock = threading.Lock()
        self._file = open(self.csv_path, "w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._file, fieldnames=CSV_FIELDS)
        self._writer.writeheader()

    def row(self, t: float, event: str, bar=None, **values) -> None:
        record = {"time_s": f"{t - self.start_time:.4f}", "event": event}
        if bar is not None:
            record["bar"] = bar.bid
        for name, value in values.items():
            record[name] = f"{value:.4f}" if isinstance(value, float) else value
        with self._lock:
            if not self._file.closed:
                self._writer.writerow(record)
                self._file.flush()

    def save_image(self, name: str, image) -> bool:
        if self.images_saved >= MAX_DEBUG_IMAGES:
            return False
        os.makedirs(self.image_dir, exist_ok=True)
        ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not ok:
            return False
        try:
            encoded.tofile(os.path.join(self.image_dir, name))
        except OSError:
            return False
        self.images_saved += 1
        return True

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


def crop_picture(frame, box, label: str, marks=()):
    """A picture of one area of the screen with a label (for calibration)."""
    x0, y0, x1, y1 = box
    picture = np.ascontiguousarray(frame[y0:y1, x0:x1, :3]).copy()
    for x, y, color in marks:
        cv2.circle(picture, (int(x - x0), int(y - y0)), 6, color, 1)
    if picture.shape[1] < 360:
        scale = 360.0 / max(1, picture.shape[1])
        picture = cv2.resize(picture, (360, max(1, int(picture.shape[0] * scale))), interpolation=cv2.INTER_NEAREST)
    for thickness, color in ((3, (0, 0, 0)), (1, (255, 255, 255))):
        cv2.putText(picture, label, (4, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.42, color, thickness, cv2.LINE_AA)
    return picture


# =============================================================================
# The macro
# =============================================================================
@dataclass(eq=False)
class Bar:
    """One timing bar, from the first look until it is gone."""

    bid: int
    first_seen: float
    last_seen: float
    length: float
    center: tuple  # the red mark on the screen at the last look
    ruler: float = 0.0  # the bar's real length in pixels, measured with its ticks (smoothed)
    axis: tuple | None = None  # direction of the bar on the screen at the last look (keeps the same side positive)
    reds: list = field(default_factory=list)  # red mark position on the white line at each look (logs only)
    samples: list = field(default_factory=list)  # (time, black line position from the red mark, in bar lengths)
    not_moving_logged: bool = False
    odd_rulers: list = field(default_factory=list)  # rulers of the looks in a row that did not match the bar's
    decided: bool = False
    press_at: float | None = None
    left_at_click: float | None = None
    pressed_actual: float | None = None
    skip_reason: str | None = None
    cancelled: bool = False
    user_click_at: float | None = None
    result: str = ""  # hit, miss or "" (no click)
    outliers: int = 0

    @property
    def red(self) -> float:
        return float(np.median(self.reds[-7:])) if self.reds else 0.0

    def direction(self) -> float:
        """+1 when the black line comes from the negative side of the red mark, -1 from the positive side."""
        first = float(np.median([x for _t, x in self.samples[:3]]))
        return 1.0 if first <= 0.0 else -1.0

    def left_at(self, when: float):
        """Share of the bar the black line still had to go at this moment (from the recorded positions)."""
        if not self.samples:
            return None
        times = [t for t, _x in self.samples]
        places = [x for _t, x in self.samples]
        return -self.direction() * float(np.interp(when, times, places))


class LeftMouseSender:
    """Presses and releases the left mouse button where the mouse is."""

    @staticmethod
    def key_down(_key: str) -> None:
        pydirectinput.mouseDown(button="left")

    @staticmethod
    def key_up(_key: str) -> None:
        pydirectinput.mouseUp(button="left")


class App:
    def __init__(self, mode, ping_index, folder, *, log_dir=None, config_path=None, sender=None,
                 focus_check=None, scheduler=None, watcher=None, seconds=None, clock=time.perf_counter):
        if mode not in ("play", "observe"):
            raise ValueError(f"Unknown mode: {mode}")
        self.mode = mode
        self.ping_index = int(ping_index)
        self.seconds = seconds
        self.clock = clock
        self.config_path = config_path or os.path.join(folder, CONFIG_FILE_NAME)
        self.config = load_config(self.config_path)
        self.start_time = clock()
        self.logger = SessionLogger(log_dir or os.path.join(folder, LOG_DIR_NAME), mode, self.start_time)
        if focus_check is None:
            focus_check = self._roblox_ready if REQUIRE_ROBLOX_FOCUS else (lambda: None)
        self.focus_check = focus_check
        self.scheduler = None
        self.watcher = None
        if mode == "play":
            self.scheduler = scheduler or PressScheduler(
                sender or LeftMouseSender(), CLICK_HOLD_MS / 1000.0, self._click_check, self._on_click_event
            )
        else:
            self.watcher = watcher or ButtonWatcher(self.note_user_click)
        self.paused = False
        self.exit_requested = False
        self.active: Bar | None = None
        self.finished = []
        self.loop_ema = None
        self.loop_times = []
        self.counters = {"bars": 0, "clicked": 0, "skipped": 0, "passed": 0, "not_moving": 0, "hits": 0, "misses": 0,
                         "blackouts": 0}
        self.skip_reasons = collections.Counter()
        self.reject_reasons = collections.Counter()
        self.user_clicks = []
        self._incoming_clicks = collections.deque()
        self._pressed = collections.deque()  # bars clicked by the press thread, waiting for their result
        self._waiting = []  # (bar, click time) waiting for the black screen of a hit
        self._was_dark = False
        self._next_id = 0
        self._next_reject_picture = 0.0
        self._refused_pictures = 0
        self._mark_cells = {}  # screen cell -> (first seen, last seen) of the red marks examined there
        self._region = None
        self._source = "not started"
        self._frame_size = (0, 0)
        self._reset_requested = False

    @property
    def lead_s(self) -> float:
        return lead_seconds(self.ping_index)

    @property
    def trigger_left(self) -> float:
        """Share of the bar still to go when the click is made (what the black line creeps during the ping)."""
        return ALIGN_TOL + CREEP_SPEED * self.lead_s

    # ----------------------------------------------------------------- safety
    def _roblox_ready(self):
        if not foreground_is_roblox():
            return "Roblox is not the active window"
        if not point_inside(self._region, cursor_position()):
            return "the mouse is outside the Roblox window"
        return None

    def _click_check(self, bar: Bar):
        if bar.cancelled or bar is not self.active or self.clock() - bar.last_seen > BAR_STALE_S:
            return BAR_GONE
        return self.focus_check()

    # ----------------------------------------------------------------- frames
    def process_frame(self, frame, t_cap: float, now=None) -> None:
        if now is None:
            now = self.clock()
        dark = is_blackout(frame)
        self._check_results(dark, t_cap)
        if dark:
            return
        rejected = []
        bar = self.active
        # the red marks next to the bar come first while its black line is being followed
        following = bar is not None and bar.samples and t_cap - bar.samples[-1][0] <= BAR_GONE_S
        hint = None
        if following:
            across = None if bar.axis is None else float(np.arctan2(bar.axis[1], bar.axis[0]) + np.pi / 2.0)
            hint = (bar.center[0], bar.center[1], across)
        readings = read_bars(frame, rejected, hint)
        for _red, why in rejected:
            self.reject_reasons[why] += 1
        if rejected and not readings and t_cap >= self._next_reject_picture:
            self._next_reject_picture = t_cap + 0.5
            red, why = rejected[0]
            # pictures only of red marks shaped like the bar's (long and thin), and not too many of them
            marks = [item for item in rejected if len(item[0]) > 2 and item[0][2] is not None]
            if marks and self._refused_pictures < MAX_REFUSED_IMAGES:
                red, why = marks[0]
                half = int(0.2 * frame.shape[0])
                box = (max(0, int(red[0]) - half), max(0, int(red[1]) - half),
                       min(frame.shape[1], int(red[0]) + half), min(frame.shape[0], int(red[1]) + half))
                stamp = f"{t_cap - self.start_time:07.2f}"
                if self.logger.save_image(f"refused_{stamp}.jpg", crop_picture(frame, box, f"refused: {why}",
                                                                              [(red[0], red[1], (255, 0, 255))])):
                    self._refused_pictures += 1
            self.logger.row(t_cap, "refused", detail=why)
        self._note_marks([red[:2] for red, _why in rejected] + [reading.mark for reading in readings], t_cap)
        readings = [reading for reading in readings if not self._is_static(reading.mark, t_cap)]
        self.process_readings(readings, t_cap, now, frame)

    def _note_marks(self, places, t_cap: float) -> None:
        """Remembers since when a red mark has been in each spot of the screen."""
        for x, y in places:
            cell = (int(x // STATIC_CELL_PX), int(y // STATIC_CELL_PX))
            first, last = self._mark_cells.get(cell, (t_cap, t_cap))
            if t_cap - last > STATIC_GAP_S:
                first = t_cap
            self._mark_cells[cell] = (first, t_cap)
        if len(self._mark_cells) > 4000:
            self._mark_cells = {cell: seen for cell, seen in self._mark_cells.items() if t_cap - seen[1] <= 1.0}

    def _is_static(self, place, t_cap: float) -> bool:
        """True for a spot where a red mark has been for STATIC_S without a break (part of the screen)."""
        cx, cy = int(place[0] // STATIC_CELL_PX), int(place[1] // STATIC_CELL_PX)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                seen = self._mark_cells.get((cx + dx, cy + dy))
                if seen and t_cap - seen[1] <= STATIC_GAP_S and seen[1] - seen[0] >= STATIC_S:
                    return True
        return False

    def process_readings(self, readings, t_cap: float, now=None, frame=None) -> None:
        if now is None:
            now = self.clock()
        self._take_user_input(t_cap)
        reading = self._pick(readings, self.active)
        bar = self.active  # _pick may have closed a stale bar for a new one
        if reading is None:
            if bar is not None:
                self._decide(bar, t_cap, now, guessed=True)
                if t_cap - bar.last_seen > BAR_GONE_S:
                    self._finish(bar, t_cap)
            return
        if bar is None:
            self._next_id += 1
            bar = Bar(self._next_id, t_cap, t_cap, reading.length, reading.mark)
            self.active = bar
            self.counters["bars"] += 1
            self.logger.row(t_cap, "bar", bar, length=reading.length, ruler=reading.ruler, t_red=reading.t_red,
                            detail=f"ticks={reading.ticks}")
            if frame is not None:
                self.logger.save_image(f"bar{bar.bid:03d}_seen.jpg",
                                       crop_picture(frame, reading.box, f"bar #{bar.bid} seen | {reading.ruler:.0f}px"))
        offsets, offset, axis = list(reading.offsets), reading.offset, reading.axis
        if bar.axis is not None and axis[0] * bar.axis[0] + axis[1] * bar.axis[1] < 0.0:
            # the same bar measured from its other end (directions are found modulo 180 degrees)
            offsets = [-x for x in offsets]
            offset = None if offset is None else -offset
            axis = (-axis[0], -axis[1])
        if bar.ruler and not 1.0 / RULER_JUMP <= reading.ruler / bar.ruler <= RULER_JUMP:
            bar.outliers += 1  # the ticks were misread (something white and striped next to the bar)
            bar.odd_rulers.append(reading.ruler)
            last = bar.odd_rulers[-3:]
            if len(last) == 3 and max(last) <= RULER_AGREE * min(last):
                # three looks in a row agree with each other: the bar's own ruler was the misread one
                new_ruler = float(np.median(last))
                self.logger.row(t_cap, "ruler_reset", bar, ruler=new_ruler, detail=f"was {bar.ruler:.0f}px")
                bar.samples = [(t, x * bar.ruler / new_ruler) for t, x in bar.samples]
                bar.ruler = new_ruler
                bar.odd_rulers.clear()
            else:
                self._decide(bar, t_cap, now, guessed=True)
                return
        bar.odd_rulers.clear()
        bar.axis = axis
        bar.ruler = reading.ruler if not bar.ruler else 0.6 * bar.ruler + 0.4 * reading.ruler
        bar.reds.append(reading.t_red)
        bar.last_seen = t_cap
        bar.length, bar.center = reading.length, reading.mark
        if offsets:
            if bar.samples:
                previous_t, previous = bar.samples[-1]
                black = min(offsets, key=lambda x: abs(x - previous))
                if abs(black - previous) > MAX_JUMP + MAX_LINE_SPEED * (t_cap - previous_t):
                    black = None
            else:
                black = offsets[0] if len(offsets) == 1 else (offset if offset is not None else offsets[0])
            if black is not None:
                bar.samples.append((t_cap, black))
                self.logger.row(t_cap, "look", bar, length=reading.length, ruler=reading.ruler, t_red=reading.t_red,
                                offset=black, left=self._left(bar),
                                loop_ms=self.loop_ema * 1000.0 if self.loop_ema else "")
                self._decide(bar, t_cap, now, frame, reading)
                return
        self._decide(bar, t_cap, now, guessed=True)  # the bar is there but not its black line

    def _left(self, bar: Bar):
        if len(bar.samples) < FIT_MIN_SAMPLES:
            return ""
        return -bar.direction() * bar.samples[-1][1]

    def _pick(self, readings, bar):
        if not readings:
            return None
        if bar is None:
            moving = [reading for reading in readings if reading.offset is not None]
            return max(moving or readings, key=lambda reading: reading.ruler)
        size = bar.ruler or bar.length
        limit = max(30.0, 0.6 * size)
        near = [reading for reading in readings
                if np.hypot(reading.mark[0] - bar.center[0], reading.mark[1] - bar.center[1]) < limit
                and 0.5 < reading.ruler / size < 2.0]
        stale = not bar.samples or self.clock() - bar.samples[-1][0] > BAR_GONE_S
        moving = [reading for reading in readings if reading.offset is not None and reading not in near]
        if stale and moving and not any(reading.offset is not None for reading in near):
            # a bar with a black line elsewhere beats one whose black line is not seen (often not a bar at all)
            self._finish(bar, bar.last_seen)
            return max(moving, key=lambda reading: reading.ruler)
        if near:
            return min(near, key=lambda reading: np.hypot(reading.mark[0] - bar.center[0], reading.mark[1] - bar.center[1]))
        return None

    def _guessed_left(self, bar: Bar, t_cap: float) -> float:
        """What the black line has left to go now, at the speed of its last looks (it never speeds up at the end)."""
        direction = bar.direction()
        (before_t, before), (last_t, last) = bar.samples[-2], bar.samples[-1]
        left = -direction * last
        if last_t > before_t:
            speed = direction * (last - before) / (last_t - before_t)  # the line slows down at the end: last speed
            if speed > 0:
                left -= speed * (t_cap - last_t)
        return left

    def _decide(self, bar: Bar, t_cap: float, now: float, frame=None, reading=None, guessed: bool = False) -> None:
        """The black line comes fast, then creeps into the red mark: click when what is left is what it
        creeps during your ping (plus ALIGN_TOL), and only while it is still coming closer. guessed = no look
        this time: the black line's place comes from its speed (last chance when the bar vanishes at the mark)."""
        if bar.decided or len(bar.samples) < FIT_MIN_SAMPLES:
            return
        if guessed and t_cap - bar.samples[-1][0] > LAST_CHANCE_S:
            return
        direction = bar.direction()
        measured = -direction * bar.samples[-1][1]
        left = self._guessed_left(bar, t_cap) if guessed else measured
        if guessed and (measured > LAST_CHANCE_LEFT or left < -LAST_CHANCE_LEFT):
            return  # only when the line was already close; long gone past the mark is too late
        if left > self.trigger_left:
            return
        if left < -MISSED_BY and not guessed:
            bar.decided = True
            self.counters["passed"] += 1
            self.logger.row(now, "passed", bar, left=left, detail="the black line passed the red mark before the macro saw it close")
            return
        recent = [x for t, x in bar.samples if t >= bar.samples[-1][0] - APPROACH_WINDOW_S]
        came_closer = -direction * recent[0] - measured
        if came_closer < MIN_APPROACH:
            if not bar.not_moving_logged:  # a bar frozen after a click, or one only seen at its very end
                bar.not_moving_logged = True
                self.counters["not_moving"] += 1
                self.logger.row(now, "not_moving", bar, left=left,
                                detail=f"the black line came only {came_closer:.3f} closer in {APPROACH_WINDOW_S:.1f} s")
            return
        bar.decided = True
        bar.press_at = now
        bar.left_at_click = left
        values = {"left": left, "lead_ms": self.lead_s * 1000.0, "ping_range": ping_range_label(self.ping_index)}
        if self.mode == "play":
            self.scheduler.schedule_press(bar.press_at, CLICK_KEY, bar)
            how = " (guessed: the bar vanished at the mark)" if guessed else ""
            self.logger.row(now, "scheduled", bar, detail=f"click at {left:.3f} of the bar to go{how}", **values)
        else:
            self.logger.row(now, "would_click", bar, detail=f"at {left:.3f} of the bar to go", **values)
        if frame is not None and reading is not None:
            label = f"bar #{bar.bid} {'click' if self.mode == 'play' else 'would click'} | left {left:.3f} | {reading.ruler:.0f}px"
            self.logger.save_image(f"bar{bar.bid:03d}_click.jpg", crop_picture(frame, reading.box, label))

    def _finish(self, bar: Bar, t_cap: float) -> None:
        bar.cancelled = True
        if self.active is bar:
            self.active = None
        if self.mode == "observe" and bar.user_click_at is None:
            clicks = [t for t in self.user_clicks if bar.first_seen <= t <= bar.last_seen + 0.1]
            if clicks:
                bar.user_click_at = clicks[0]
        self.finished.append(bar)
        detail = [f"looks={len(bar.samples)}", f"outliers={bar.outliers}", f"ruler={bar.ruler:.0f}", f"red={bar.red:.3f}"]
        if bar.samples:
            direction = bar.direction()
            detail.append(f"left={-direction * bar.samples[0][1]:.2f}->{-direction * bar.samples[-1][1]:.2f}")
        self.logger.row(t_cap, "bar_end", bar, detail="; ".join(detail))

    def _on_click_event(self, event, key, bar: Bar, planned, actual, reason=None) -> None:
        if event == "pressed":
            bar.pressed_actual = actual
            self.counters["clicked"] += 1
            self._pressed.append(bar)
            self.logger.row(actual, "clicked", bar, detail=f"timer_error_ms={(actual - planned) * 1000.0:.2f}")
        elif event == "skipped":
            bar.skip_reason = reason
            self.counters["skipped"] += 1
            self.skip_reasons[reason] += 1
            self.logger.row(planned, "skipped", bar, detail=reason)
            print(f"[skip] bar #{bar.bid}: no click ({reason})")
        else:
            self.logger.row(planned, "click_error", bar, detail="the click failed")

    # ----------------------------------------------------------------- hits and misses
    def _check_results(self, dark: bool, t_cap: float) -> None:
        while self._pressed:
            bar = self._pressed.popleft()
            self._waiting.append((bar, bar.pressed_actual))
        starts_dark = dark and not self._was_dark
        self._was_dark = dark
        if starts_dark:
            self.counters["blackouts"] += 1
            self.logger.row(t_cap, "black_screen")
        still = []
        for bar, clicked in self._waiting:
            if starts_dark and clicked <= t_cap <= clicked + RESULT_WAIT_S:
                self._result(bar, "hit", t_cap, clicked)
            elif t_cap > clicked + RESULT_WAIT_S:
                self._result(bar, "miss", t_cap, clicked)
            else:
                still.append((bar, clicked))
        self._waiting = still

    def _result(self, bar: Bar, result: str, t_cap: float, clicked: float) -> None:
        bar.result = result
        self.counters["hits" if result == "hit" else "misses"] += 1
        left = bar.left_at(clicked)
        who = "you" if self.mode == "observe" else "macro"
        where = "" if left is None else f", clicked with {left:.3f} of the bar to go"
        self.logger.row(t_cap, result, bar, left=left if left is not None else "", detail=f"{who}{where}")
        print(f"[{result}] bar #{bar.bid} ({bar.ruler:.0f}px{where})")

    # ----------------------------------------------------------------- your own clicks (observe mode)
    def note_user_click(self, when: float) -> None:
        self._incoming_clicks.append(when)

    def _take_user_input(self, t_cap: float) -> None:
        while self._incoming_clicks:
            when = self._incoming_clicks.popleft()
            self.user_clicks.append(when)
            bar = self.active
            if bar is None and self.finished and when - self.finished[-1].last_seen <= 0.3:
                bar = self.finished[-1]
            self.logger.row(when, "your_click", bar)
            if bar is not None and bar.user_click_at is None:
                bar.user_click_at = when
                self._waiting.append((bar, when))

    # ----------------------------------------------------------------- hotkeys
    def _register_hotkeys(self) -> None:
        try:
            keyboard.add_hotkey("f8", self._toggle_pause)
            keyboard.add_hotkey("f9", self._request_exit)
            keyboard.add_hotkey("f6", lambda: self._change_ping(-1))
            keyboard.add_hotkey("f7", lambda: self._change_ping(1))
        except Exception as error:
            print(f"Warning: hotkeys are not available ({error}). Close this window to stop the macro.")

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
        print(f"Ping range: {ping_range_label(new_index)} -> click with {self.trigger_left:.3f} of the bar to go")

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
        self._source = source
        self._frame_size = (region["width"], region["height"])

    def _print_status(self) -> None:
        counters = self.counters
        parts = [f"[{self.mode}]", f"ping {ping_range_label(self.ping_index)}"]
        if self.loop_ema:
            parts.append(f"{1.0 / self.loop_ema:.0f} checks/s")
        parts.append(self._source)
        parts.append(f"bars {counters['bars']} (hits {counters['hits']}, misses {counters['misses']})")
        if self.loop_ema and self.loop_ema * 1000.0 > SLOW_LOOP_WARNING_MS:
            parts.append("WARNING: PC too slow for precise timing")
        if self.mode == "play":
            reason = self.focus_check()
            if reason:
                parts.append(f"{reason}: clicks are blocked")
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
                            self._finish(self.active, now)
                        self._reset_requested = False
                    if self.paused:
                        time.sleep(0.05)
                        continue
                    before = self.clock()
                    try:
                        frame = np.asarray(sct.grab(self._region))
                    except Exception as error:
                        print(f"Screen capture failed ({error}); trying again...")
                        time.sleep(0.5)
                        next_window = 0.0
                        continue
                    after = self.clock()
                    self.process_frame(frame, (before + after) / 2.0)
                    loop = self.clock() - before
                    self.loop_ema = loop if self.loop_ema is None else 0.9 * self.loop_ema + 0.1 * loop
                    if len(self.loop_times) < 100000:
                        self.loop_times.append(loop)
                    if now >= next_status:
                        self._print_status()
                        next_status = now + STATUS_EVERY_S
                    if self.active is None and not self._waiting:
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
                self._finish(self.active, self.clock())
            self._check_results(False, self.clock() + RESULT_WAIT_S + 1.0)
            self.logger.close()
            lines = self.summary_lines()
            self.logger.write_summary(self.mode, lines)
            print()
            print("\n".join(lines))
            print(f"\nLogs saved in: {self.logger.folder}")

    # ----------------------------------------------------------------- summary
    def summary_lines(self) -> list:
        bars = list(self.finished) + ([self.active] if self.active is not None else [])
        tracked = [bar for bar in bars if len(bar.samples) >= FIT_MIN_SAMPLES]
        counters = self.counters
        width, height = self._frame_size
        lines = [
            f"Nanami macro v{VERSION} - {self.mode} summary ({self.logger.stamp})",
            f"Capture: {self._source}, {width}x{height}",
            f"Ping range: {ping_range_label(self.ping_index)} -> click with {self.trigger_left:.3f} of the bar to go",
        ]
        if self.loop_times:
            loops = np.array(self.loop_times) * 1000.0
            lines.append(f"Loop time: median {np.median(loops):.1f} ms, 95% under {np.percentile(loops, 95):.1f} ms")
        sizes = [bar.ruler for bar in tracked]
        size_text = f" (length {min(sizes):.0f}-{max(sizes):.0f}px)" if sizes else ""
        lines.append(f"Bars followed: {len(tracked)}{size_text} | short sightings: {len(bars) - len(tracked)}")
        lines.append(f"Hits (black screen): {counters['hits']} | misses: {counters['misses']} | black screens in total: {counters['blackouts']}")
        if self.mode == "play":
            lines.append(f"Clicks: {counters['clicked']} | not made: {counters['skipped']} | black line already past the mark: "
                         f"{counters['passed']} | black line not moving (frozen bar): {counters['not_moving']}")
            for reason, count in self.skip_reasons.most_common():
                lines.append(f"   not made because {reason}: {count}")
        else:
            lines.append(f"Your left-clicks: {len(self.user_clicks)} (on a bar: {sum(1 for bar in bars if bar.user_click_at is not None)})")
        for result in ("hit", "miss"):
            lefts = [bar.left_at(bar.pressed_actual if self.mode == "play" else bar.user_click_at)
                     for bar in bars if bar.result == result]
            lefts = [value for value in lefts if value is not None]
            if lefts:
                shown = ", ".join(f"{value:.3f}" for value in sorted(lefts)[:15])
                lines.append(f"Bar left to go at the click, {result}s: {shown}")
        if self.reject_reasons:
            top = ", ".join(f"{why} ({count})" for why, count in self.reject_reasons.most_common(4))
            lines.append(f"Red marks that were not a bar: {top}")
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
    parser = argparse.ArgumentParser(description="Nanami timing bar macro for Anime Battle Arena (ping-aware).")
    parser.add_argument("--mode", choices=("play", "observe"), help="skip the mode question")
    parser.add_argument("--ping", type=int, choices=range(1, len(PING_RANGES_MS) + 1), metavar="1-6",
                        help="skip the ping question (1 = 0-50 ms ... 6 = 250-300 ms)")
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
    print(f" Nanami Timing Bar Macro for Anime Battle Arena - v{VERSION} (ping-aware, beta)")
    print("=" * 64)
    if args.mode:
        mode = args.mode
    else:
        choice = ask_choice("Mode:", ["Play (left-clicks for you)", "Observe only (no clicks, saves a log for calibration)"], 0)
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
    trigger = ALIGN_TOL + CREEP_SPEED * lead_seconds(ping_index)
    print()
    print(f"Mode: {mode.upper()} | ping {ping_range_label(ping_index)} -> click with {trigger:.3f} of the bar to go")
    print("Hotkeys: F8 pause/resume | F9 exit | F6 lower ping range | F7 higher ping range")
    if mode == "observe":
        print("Observe mode: the macro clicks nothing. Use the move that shows the bar and left-click yourself")
        print("when the black line reaches the red mark, then press F9.")
    else:
        print("Left-clicks only while Roblox is the active window and the mouse is inside it.")
        print("Keep the bar on screen (do not turn the camera away from it).")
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
