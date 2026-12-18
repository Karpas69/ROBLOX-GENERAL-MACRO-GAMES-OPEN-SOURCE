"""
Miku Rhythm Macro for Anime Battle Arena (Roblox), ping-aware version (v8).

What it does
    Watches the screen for Hatsune Miku's rhythm QTE circles (keys 1 and 3),
    measures the cyan ring while it closes, predicts the moment it touches the
    button and presses the key that much earlier, based on your ping range.

How to run
    Double-click INICIAR_MIKU.bat, or:  python miku_macro.py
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
import math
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

VERSION = "8.1"

# =============================================================================
# SETTINGS (safe to tweak)
# =============================================================================
PING_RANGES_MS = ((0, 50), (50, 100), (100, 150), (150, 200), (200, 250), (250, 300))
DEFAULT_PING_INDEX = 2  # 100-150 ms

# How much earlier the key is pressed:
#     PING_FACTOR x (middle of your ping range) + BASE_LEAD_MS
# Roblox shows the ping as a round trip (your PC -> server -> your PC).
PING_FACTOR = 1.0
BASE_LEAD_MS = 15.0

# Miku's ring is visible for only about 0.3 s (measured in game) and the macro needs about 3 checks
# to know its speed, so it can rarely press more than this early. Higher ping ranges get a warning.
MAX_RELIABLE_LEAD_MS = 150.0

KEY_HOLD_MS = 35.0  # 15 ms can be shorter than one frame when the game runs at 60 FPS
REQUIRE_ROBLOX_FOCUS = True  # never type 1/3 into Discord, the browser, etc.

# =============================================================================
# DETECTION (measured on the original 1920x1080 setup; change with care)
# =============================================================================
TEMPLATE_FILES = {"1": "numero1.png", "3": "numero3.png"}
MATCH_THRESHOLD = 0.75  # while the button size is still being searched
LOCKED_MATCH_THRESHOLD = 0.80  # real buttons score 0.85+, the character and effects 0.75 or less
VOTE_MATCH_THRESHOLD = 0.75  # a detection must be this good to help find the button size
MAX_BUTTONS = 8

# Sizes in pixels on the original 1920x1080 screen (scale 1.0). They are multiplied
# by the detected screen scale, so they also work on other resolutions.
BORDER_RADIUS_PX = 84.2  # button border (7.8% of 1080): the ring touches the button here
RING_MIN_PX = 88.0  # anything closer to the center belongs to the button itself
RING_MAX_PX = 175.0  # farthest ring radius searched (the real ring appears at about 140)
LEGACY_TRIGGER_PX = 91.8  # where the old macro pressed (8.5% of 1080)
SAME_CIRCLE_PX = 52.0  # two detections closer than this are the same button
RING_RAYS = 32
MIN_RAY_AGREEMENT = 0.4  # share of rays that must see the ring (the skill bar can hide part of it)

# Colors (BGR thresholds, same as the old macro)
CYAN_MIN_BLUE = 190
CYAN_MIN_GREEN = 190
CYAN_MAX_RED = 135
WHITE_MIN = 220

# Screen scale search (1.0 = the original 1920x1080 screen). Until the button size is
# found, each screenshot tries the likely sizes plus a few others from this list.
SCALE_SEARCH = (0.40, 2.20, 17)  # from, to, steps
SCALE_SEARCH_PER_FRAME = 2
SCALE_LOCK_VOTES = 2

# Tracking and prediction (pixels at scale 1.0)
LOST_AFTER_S = 0.25
FIT_MIN_SAMPLES = 3
FIT_MIN_SPAN_S = 0.04
FIT_WINDOW_S = 0.40
FIT_MAX_SAMPLES = 12
MIN_RING_SPEED_PX = 20.0  # per second
MAX_FIT_RESIDUAL_PX = 3.0
MOVING_RING_PX = 3.0
RING_REBOUND_PX = 4.0  # a "ring" growing again after closing is the hit effect: ignored
DEFAULT_HORIZON_S = 0.03
SPIN_WINDOW_S = 0.003

SLOW_LOOP_WARNING_MS = 60.0
STATUS_EVERY_S = 5.0
WINDOW_REFRESH_S = 1.0
MAX_DEBUG_IMAGES = 150
MAX_FULL_FRAMES = 3
MAX_LOG_SESSIONS = 10

CONFIG_FILE_NAME = "miku_config.json"
LOG_DIR_NAME = "debug_miku"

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


def lead_seconds(index: int) -> float:
    return (PING_FACTOR * ping_range_middle_ms(index) + BASE_LEAD_MS) / 1000.0


def ping_range_warning(index: int):
    """A warning when this ping range needs the key earlier than the short ring allows, else None."""
    if lead_seconds(index) * 1000.0 <= MAX_RELIABLE_LEAD_MS:
        return None
    return (
        "WARNING: Miku's rings last only about 0.3 s. With ping this high the macro often cannot press "
        "early enough, so some presses will be late."
    )


# =============================================================================
# Windows helpers (Roblox window, focus, timer precision)
# =============================================================================
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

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


def read_image(path):
    """cv2.imread that also works with accents and other special characters in the path."""
    try:
        data = np.fromfile(path, dtype=np.uint8)
    except OSError:
        return None
    if data.size == 0:
        return None
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def write_image(path, image, quality: int = 85) -> bool:
    ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        return False
    try:
        encoded.tofile(path)
    except OSError:
        return False
    return True


def white_mask(image):
    """Pure white pixels (the number on the button) as a 0/255 image (BGR or BGRA input)."""
    extra = image.shape[2] - 3
    lower = (WHITE_MIN + 1,) * 3 + (0,) * extra
    upper = (255,) * (3 + extra)
    return cv2.inRange(image, lower, upper)


def cyan_mask(image):
    """Bright cyan pixels (the closing ring) as a 0/255 image (BGR or BGRA input)."""
    extra = image.shape[2] - 3
    lower = (CYAN_MIN_BLUE + 1, CYAN_MIN_GREEN + 1, 0) + (0,) * extra
    upper = (255, 255, CYAN_MAX_RED - 1) + (255,) * extra
    return cv2.inRange(image, lower, upper)


def load_templates(folder: str) -> dict:
    """The number images (BGR), checked to contain a white number."""
    templates = {}
    for key, name in TEMPLATE_FILES.items():
        path = os.path.join(folder, name)
        image = read_image(path)
        if image is None:
            raise FileNotFoundError(f"Template image not found: {path}")
        if not white_mask(image).any():
            raise ValueError(f"Template image has no white number: {path}")
        templates[key] = image
    return templates


# =============================================================================
# Data
# =============================================================================
@dataclass(eq=False)
class Detection:
    key: str
    cx: float
    cy: float
    scale: float
    score: float


@dataclass(eq=False)
class RingMeasurement:
    radius: float  # pixels on the captured image
    agreement: float  # share of rays that saw the ring


@dataclass(eq=False)
class Circle:
    cid: int
    key: str
    cx: float
    cy: float
    scale: float
    score: float
    first_seen: float
    last_seen: float
    detections: int = 1
    samples: list = field(default_factory=list)  # (time, radius px, agreement)
    last_ring: RingMeasurement | None = None
    prediction: tuple | None = None  # (hit time, speed px/s)
    press_at: float | None = None  # planned key-down time
    press_reason: str = ""
    late_ms: float = 0.0
    lead_ms: float = 0.0
    pressed_actual: float | None = None  # real key-down time (play mode)
    press_skipped: bool = False
    user_pressed_at: float | None = None  # when you pressed this key yourself (observe mode)
    user_hit_in_ms: float | None = None  # how long before the ring touched the button you pressed
    image_tags: set = field(default_factory=set)


# =============================================================================
# Finding the buttons
# =============================================================================
class DigitDetector:
    """Finds the 1 and 3 buttons with template matching on a half-size white mask."""

    def __init__(self, templates: dict):
        self.templates = templates  # key -> number image (BGR) as captured at scale 1.0
        self.lock = None  # (width, height, scale)
        self.on_lock = None  # callback(width, height, scale)
        self._votes = []
        self._vote_size = None
        self._cache = {}
        self._next_search = 0
        start, stop, steps = SCALE_SEARCH
        self._search_scales = tuple(float(s) for s in np.geomspace(start, stop, steps))

    def set_lock(self, width, height, scale) -> None:
        self.lock = (int(width), int(height), float(scale))
        self._votes.clear()

    def locked_scale(self, width, height):
        if self.lock and self.lock[0] == width and self.lock[1] == height:
            return self.lock[2]
        return None

    def _scales(self, width, height):
        """The locked size, or the likely sizes plus a few others while searching."""
        scale = self.locked_scale(width, height)
        if scale is not None:
            return (scale,)
        likely = [1.0]  # the game draws the buttons with a fixed size
        if abs(height / 1080.0 - 1.0) > 0.03:
            likely.append(height / 1080.0)  # the game scales the buttons with the window
        others = [s for s in self._search_scales if all(abs(s / known - 1.0) > 0.06 for known in likely)]
        picked = []
        for step in range(SCALE_SEARCH_PER_FRAME):
            picked.append(others[(self._next_search + step) % len(others)])
        self._next_search = (self._next_search + SCALE_SEARCH_PER_FRAME) % len(others)
        return tuple(likely + picked)

    def template_mask(self, key, scale, half):
        """White mask of the number at this scale, made the same way as the screenshot mask."""
        base = self.templates[key]
        height_px = max(8, int(round(base.shape[0] * scale)))
        cache_key = (key, height_px, half)
        mask = self._cache.get(cache_key)
        if mask is None:
            width_px = max(6, int(round(height_px * base.shape[1] / base.shape[0])))
            method = cv2.INTER_AREA if height_px < base.shape[0] else cv2.INTER_LINEAR
            image = cv2.resize(base, (width_px, height_px), interpolation=method)
            if half:
                image = cv2.resize(image, (max(4, width_px // 2), max(4, height_px // 2)), interpolation=cv2.INTER_NEAREST)
            mask = white_mask(image)
            if len(self._cache) > 512:
                self._cache.clear()
            self._cache[cache_key] = mask
        return mask

    def detect(self, frame) -> list:
        height, width = frame.shape[:2]
        half = cv2.resize(frame, (width // 2, height // 2), interpolation=cv2.INTER_NEAREST)
        mask = white_mask(half)
        candidates = []
        threshold = MATCH_THRESHOLD if self.locked_scale(width, height) is None else LOCKED_MATCH_THRESHOLD
        for scale in self._scales(width, height):
            for key in self.templates:
                template = self.template_mask(key, scale, True)
                th, tw = template.shape
                if th >= mask.shape[0] or tw >= mask.shape[1] or not template.any():
                    continue
                result = cv2.matchTemplate(mask, template, cv2.TM_CCOEFF_NORMED)
                ys, xs = np.nonzero(result >= threshold)
                if xs.size == 0:
                    continue
                scores = result[ys, xs]
                if scores.size > 300:
                    keep = np.argpartition(scores, -300)[-300:]
                    ys, xs, scores = ys[keep], xs[keep], scores[keep]
                for y, x, score in zip(ys.tolist(), xs.tolist(), scores.tolist()):
                    candidates.append((score, key, (x + tw / 2.0) * 2.0, (y + th / 2.0) * 2.0, scale))
        candidates.sort(key=lambda item: item[0], reverse=True)
        found = []
        for score, key, cx, cy, scale in candidates:
            if any(
                math.hypot(cx - other.cx, cy - other.cy) < SAME_CIRCLE_PX * max(scale, other.scale)
                for other in found
            ):
                continue
            found.append(Detection(key, cx, cy, scale, score))
            if len(found) >= MAX_BUTTONS:
                break
        return found

    def vote_lock(self, frame, circle: Circle) -> None:
        """Locks the screen scale after a few real buttons (with a ring) were seen."""
        height, width = frame.shape[:2]
        if self.locked_scale(width, height) is not None:
            return
        if self._vote_size != (width, height):
            self._votes.clear()
            self._vote_size = (width, height)
        self._votes.append(circle.scale)
        if len(self._votes) < SCALE_LOCK_VOTES:
            return
        scale = self._refine_scale(frame, circle, float(np.median(self._votes)))
        self.set_lock(width, height, scale)
        if self.on_lock is not None:
            self.on_lock(width, height, scale)

    def _refine_scale(self, frame, circle: Circle, scale: float) -> float:
        """Finds the exact scale with full-size matching around one button."""
        base_height = self.templates[circle.key].shape[0]
        biggest = int(round(base_height * scale * 1.15)) + 4
        height, width = frame.shape[:2]
        x0, x1 = max(0, int(circle.cx) - biggest), min(width, int(circle.cx) + biggest)
        y0, y1 = max(0, int(circle.cy) - biggest), min(height, int(circle.cy) + biggest)
        region = white_mask(np.ascontiguousarray(frame[y0:y1, x0:x1]))
        best_scale, best_score = scale, -1.0
        tried = set()
        for factor in np.linspace(0.85, 1.15, 31):
            height_px = int(round(base_height * scale * float(factor)))
            if height_px in tried:
                continue
            tried.add(height_px)
            template = self.template_mask(circle.key, height_px / base_height, False)
            th, tw = template.shape
            if th < 8 or th >= region.shape[0] or tw >= region.shape[1] or not template.any():
                continue
            score = float(cv2.matchTemplate(region, template, cv2.TM_CCOEFF_NORMED).max())
            if score > best_score:
                best_scale, best_score = height_px / base_height, score
        return best_scale


# =============================================================================
# Measuring the ring
# =============================================================================
_ANGLES = np.linspace(0.0, 2.0 * math.pi, RING_RAYS, endpoint=False)
_COS = np.cos(_ANGLES)[:, None]
_SIN = np.sin(_ANGLES)[:, None]
_DILATE_KERNEL = np.ones((3, 3), np.uint8)


def measure_ring(frame, cx: float, cy: float, scale: float):
    """Measures the radius of the cyan ring around a button, or None if there is no ring.

    32 rays leave the center. The ring is the outermost radius where at least half of
    the rays see cyan, so a cyan object on one side (hair, effects) does not count.
    The cyan image is widened by 1 pixel, so a thin ring is never missed.
    """
    height, width = frame.shape[:2]
    radii = np.arange(RING_MIN_PX * scale, RING_MAX_PX * scale, 1.0)
    if radii.size < 3:
        return None
    reach = int(radii[-1]) + 2
    x0, x1 = max(0, int(cx) - reach), min(width, int(cx) + reach + 1)
    y0, y1 = max(0, int(cy) - reach), min(height, int(cy) + reach + 1)
    if x1 - x0 < 3 or y1 - y0 < 3:
        return None
    cyan = cv2.dilate(cyan_mask(frame[y0:y1, x0:x1]), _DILATE_KERNEL)
    xs = np.rint(cx - x0 + radii[None, :] * _COS).astype(np.int32)
    ys = np.rint(cy - y0 + radii[None, :] * _SIN).astype(np.int32)
    valid = (xs >= 0) & (xs < cyan.shape[1]) & (ys >= 0) & (ys < cyan.shape[0])
    hits = np.zeros(valid.shape, dtype=bool)
    hits[valid] = cyan[ys[valid], xs[valid]] > 0
    valid_rays = valid.sum(axis=0)
    share = hits.sum(axis=0) / np.maximum(valid_rays, 1)
    share[valid_rays < RING_RAYS // 4] = 0.0
    above = share >= MIN_RAY_AGREEMENT
    indexes = np.flatnonzero(above)
    if indexes.size == 0:
        return None
    end = int(indexes[-1])
    start = end
    while start > 0 and above[start - 1]:
        start -= 1
    band = slice(start, end + 1)
    weights = share[band]
    radius = float(np.sum(radii[band] * weights) / np.sum(weights))
    refined = _fit_ring(hits[:, band], radii[band])
    if refined is not None:
        fitted_radius, offset = refined
        if offset < 0.15 * BORDER_RADIUS_PX * scale and abs(fitted_radius - radius) < 0.15 * BORDER_RADIUS_PX * scale:
            radius = fitted_radius
    return RingMeasurement(radius=radius, agreement=float(weights.max()))


def _fit_ring(band_hits, band_radii):
    """Circle fit on the ring points; tolerates a button center that is a few pixels off."""
    counts = band_hits.sum(axis=1)
    rays = np.flatnonzero(counts)
    if rays.size < RING_RAYS // 2:
        return None
    mean_r = (band_hits[rays] * band_radii[None, :]).sum(axis=1) / counts[rays]
    xs = mean_r * _COS[rays, 0]
    ys = mean_r * _SIN[rays, 0]
    matrix = np.column_stack((xs, ys, np.ones_like(xs)))
    target = -(xs * xs + ys * ys)
    try:
        solution, *_ = np.linalg.lstsq(matrix, target, rcond=None)
    except np.linalg.LinAlgError:
        return None
    d, e, f = (float(value) for value in solution)
    xc, yc = -d / 2.0, -e / 2.0
    squared = xc * xc + yc * yc - f
    if squared <= 0:
        return None
    return math.sqrt(squared), math.hypot(xc, yc)


# =============================================================================
# Following the buttons and predicting the hit
# =============================================================================
class Tracker:
    def __init__(self):
        self.circles = []
        self._next_id = 1

    def update(self, detections, frame, t_cap: float, locked_scale=None):
        """Matches detections to known buttons, measures every ring, returns (new, lost)."""
        new = []
        for detection in detections:
            circle = self._match(detection)
            if circle is None:
                circle = Circle(
                    cid=self._next_id,
                    key=detection.key,
                    cx=detection.cx,
                    cy=detection.cy,
                    scale=detection.scale,
                    score=detection.score,
                    first_seen=t_cap,
                    last_seen=t_cap,
                )
                self._next_id += 1
                self.circles.append(circle)
                new.append(circle)
            else:
                circle.last_seen = t_cap
                if circle.detections < 5:
                    count = circle.detections
                    circle.cx = (circle.cx * count + detection.cx) / (count + 1)
                    circle.cy = (circle.cy * count + detection.cy) / (count + 1)
                    circle.detections += 1
                circle.score = max(circle.score, detection.score)
                circle.scale = detection.scale
        lost = [circle for circle in self.circles if t_cap - circle.last_seen > LOST_AFTER_S]
        if lost:
            self.circles = [circle for circle in self.circles if t_cap - circle.last_seen <= LOST_AFTER_S]
        for circle in self.circles:
            if locked_scale is not None:
                circle.scale = locked_scale
            ring = measure_ring(frame, circle.cx, circle.cy, circle.scale)
            circle.last_ring = ring
            if ring is not None and ring_is_closing(circle):
                smallest = min(sample[1] for sample in circle.samples)
                if ring.radius > smallest + RING_REBOUND_PX * circle.scale:
                    ring = None  # the hit effect after the ring touched the button
                    circle.last_ring = None
            if ring is not None:
                circle.samples.append((t_cap, ring.radius, ring.agreement))
                if len(circle.samples) > 80:
                    del circle.samples[:-80]
        return new, lost

    def _match(self, detection):
        best, best_distance = None, None
        for circle in self.circles:
            if circle.key != detection.key:
                continue
            distance = math.hypot(circle.cx - detection.cx, circle.cy - detection.cy)
            limit = SAME_CIRCLE_PX * max(circle.scale, detection.scale)
            if distance <= limit and (best_distance is None or distance < best_distance):
                best, best_distance = circle, distance
        return best


def line_fit(points):
    """Least squares line through (time, radius). Returns (speed, mean_t, mean_r, rms) or None."""
    times = np.array([point[0] for point in points], dtype=np.float64)
    radii = np.array([point[1] for point in points], dtype=np.float64)
    if times.size < 2 or times[-1] - times[0] < FIT_MIN_SPAN_S:
        return None
    mean_t, mean_r = float(times.mean()), float(radii.mean())
    centered = times - mean_t
    denominator = float(np.dot(centered, centered))
    if denominator <= 0.0:
        return None
    speed = float(np.dot(centered, radii - mean_r) / denominator)
    residual = radii - (mean_r + speed * centered)
    return speed, mean_t, mean_r, float(np.sqrt(np.mean(residual * residual)))


def predict_hit(samples, target_radius: float, scale: float):
    """Predicts when the ring reaches target_radius. Returns (hit_time, speed px/s) or None."""
    if len(samples) < FIT_MIN_SAMPLES:
        return None
    last_time = samples[-1][0]
    floor = target_radius + 1.3 * scale
    usable = [(t, r) for t, r, _agreement in samples if last_time - t <= FIT_WINDOW_S and r > floor]
    usable = usable[-FIT_MAX_SAMPLES:]
    if len(usable) < FIT_MIN_SAMPLES:
        return None
    limit = MAX_FIT_RESIDUAL_PX * scale
    fit = line_fit(usable)
    if fit is None or fit[3] > limit:
        fit = line_fit(usable[-FIT_MIN_SAMPLES:])
        if fit is None or fit[3] > limit:
            return None
    speed, mean_t, mean_r, _rms = fit
    if speed > -MIN_RING_SPEED_PX * scale:
        return None
    return mean_t + (target_radius - mean_r) / speed, speed


def ring_is_closing(circle: Circle) -> bool:
    """True once the ring got smaller: a real rhythm ring, not a cyan background or effect."""
    samples = circle.samples
    return len(samples) >= 2 and samples[-1][1] < samples[0][1] - MOVING_RING_PX * circle.scale


def decide_press(circle: Circle, prediction, now: float, lead_s: float, horizon_s: float):
    """Returns (press_time, reason, late_ms) when the key must be scheduled now, else None."""
    if circle.press_at is not None:
        return None
    if prediction is not None:
        hit_time, _speed = prediction
        press_time = hit_time - lead_s
        if press_time <= now + horizon_s:
            late_ms = max(0.0, (now - press_time) * 1000.0)
            return max(press_time, now), "predicted", late_ms
        return None
    if ring_is_closing(circle) and circle.samples[-1][1] <= LEGACY_TRIGGER_PX * circle.scale:
        return now, "fallback", 0.0
    return None


# =============================================================================
# Pressing the keys at the exact moment
# =============================================================================
class DirectInputSender:
    @staticmethod
    def key_down(key: str) -> None:
        pydirectinput.keyDown(key)

    @staticmethod
    def key_up(key: str) -> None:
        pydirectinput.keyUp(key)


class PressScheduler:
    """Presses keys at exact moments on its own thread, so slow frames never delay a press."""

    def __init__(self, sender, hold_s: float, focus_check, on_event):
        self._sender = sender
        self._hold_s = hold_s
        self._focus_check = focus_check
        self._on_event = on_event
        self._queue = []
        self._seq = 0
        self._cond = threading.Condition()
        self._stopping = False
        self._held = {}  # key -> token of the press holding it
        self._thread = threading.Thread(target=self._run, name="miku-presser", daemon=True)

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
                if self._focus_check is not None and not self._focus_check():
                    self._notify("skipped", key, info, when, None)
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

    def _notify(self, event, key, info, planned, actual) -> None:
        try:
            self._on_event(event, key, info, planned, actual)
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


# =============================================================================
# Logs (debug_miku folder)
# =============================================================================
CSV_FIELDS = [
    "time_s",
    "event",
    "circle",
    "key",
    "cx",
    "cy",
    "scale",
    "ring_px",
    "ring_ref",
    "agreement",
    "speed_ref_s",
    "hit_in_ms",
    "press_in_ms",
    "lead_ms",
    "ping_range",
    "loop_ms",
    "late_ms",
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
        if self.image_dir:
            os.makedirs(self.image_dir, exist_ok=True)
        self.images_saved = 0
        self._lock = threading.Lock()
        self._file = open(self.csv_path, "w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._file, fieldnames=CSV_FIELDS)
        self._writer.writeheader()

    def row(self, t: float, event: str, circle: Circle | None = None, **values) -> None:
        record = {"time_s": f"{t - self.start_time:.4f}", "event": event}
        if circle is not None:
            record.update(
                circle=circle.cid,
                key=circle.key,
                cx=f"{circle.cx:.1f}",
                cy=f"{circle.cy:.1f}",
                scale=f"{circle.scale:.4f}",
            )
        for name, value in values.items():
            record[name] = f"{value:.3f}" if isinstance(value, float) else value
        with self._lock:
            if not self._file.closed:
                self._writer.writerow(record)

    def save_image(self, name: str, image) -> bool:
        if self.image_dir is None or self.images_saved >= MAX_DEBUG_IMAGES:
            return False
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


def annotate_circle(frame, circle: Circle, label: str):
    """Crop around a button with the measured ring drawn on top (for calibration)."""
    scale = circle.scale
    half = int(RING_MAX_PX * scale) + 4
    height, width = frame.shape[:2]
    x0, x1 = max(0, int(circle.cx) - half), min(width, int(circle.cx) + half)
    y0, y1 = max(0, int(circle.cy) - half), min(height, int(circle.cy) + half)
    crop = np.ascontiguousarray(frame[y0:y1, x0:x1, :3]).copy()
    center = (int(round(circle.cx - x0)), int(round(circle.cy - y0)))
    cv2.circle(crop, center, int(round(BORDER_RADIUS_PX * scale)), (0, 255, 0), 1)
    cv2.circle(crop, center, int(round(LEGACY_TRIGGER_PX * scale)), (0, 255, 255), 1)
    ring_text = "no ring"
    if circle.last_ring is not None:
        cv2.circle(crop, center, int(round(circle.last_ring.radius)), (255, 0, 255), 1)
        ring_text = f"ring {circle.last_ring.radius / scale:.1f}"
    cv2.drawMarker(crop, center, (0, 0, 255), cv2.MARKER_CROSS, 10, 1)
    cv2.putText(
        crop,
        f"#{circle.cid} key {circle.key} {label} {ring_text}",
        (4, 14),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.4,
        (255, 255, 255),
        1,
        cv2.LINE_AA,
    )
    biggest = max(crop.shape[:2])
    if biggest > 420:
        factor = 420.0 / biggest
        crop = cv2.resize(crop, (int(crop.shape[1] * factor), int(crop.shape[0] * factor)), interpolation=cv2.INTER_AREA)
    return crop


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
        self.detector = DigitDetector(load_templates(folder))
        lock = self.config.get("scale_lock")
        if isinstance(lock, dict):
            try:
                self.detector.set_lock(lock["width"], lock["height"], lock["scale"])
            except (KeyError, TypeError, ValueError):
                pass
        self.detector.on_lock = self._on_scale_lock
        self.tracker = Tracker()
        self.start_time = clock()
        self.logger = SessionLogger(log_dir or os.path.join(folder, LOG_DIR_NAME), mode, mode == "observe", self.start_time)
        self.scheduler = None
        if mode == "play":
            if focus_check is None and REQUIRE_ROBLOX_FOCUS:
                focus_check = foreground_is_roblox
            self.scheduler = scheduler or PressScheduler(
                sender or DirectInputSender(), KEY_HOLD_MS / 1000.0, focus_check, self._on_press_event
            )
        self.paused = False
        self.exit_requested = False
        self.loop_ema = None
        self.loop_times = []
        self.finished = []
        self.counters = {
            "circles": 0,
            "decisions": 0,
            "fallback": 0,
            "late": 0,
            "pressed": 0,
            "skipped": 0,
            "user_presses": 0,
            "user_matched": 0,
        }
        self._user_presses = collections.deque()  # (time, key) of your own presses, from the keyboard thread
        self._user_keys_down = set()
        self.full_frames_saved = 0
        self._region = None
        self._source = "not started"
        self._frame_size = (0, 0)
        self._reset_requested = False

    @property
    def lead_s(self) -> float:
        return lead_seconds(self.ping_index)

    # ----------------------------------------------------------------- frames
    def process_frame(self, frame, t_cap: float, now: float | None = None) -> list:
        """Runs detection, ring tracking and press decisions for one screenshot."""
        height, width = frame.shape[:2]
        self._frame_size = (width, height)
        if self.mode == "observe":
            self._match_user_presses()
        detections = self.detector.detect(frame)
        locked = self.detector.locked_scale(width, height)
        new, lost = self.tracker.update(detections, frame, t_cap, locked)
        for circle in new:
            self.counters["circles"] += 1
            self.logger.row(t_cap, "new", circle, detail=f"score={circle.score:.2f}")
        for circle in lost:
            self._finish(circle, t_cap)
        if locked is None:
            for circle in self.tracker.circles:
                if circle.score >= VOTE_MATCH_THRESHOLD and ring_is_closing(circle):
                    self.detector.vote_lock(frame, circle)
                    break
        if now is None:
            now = self.clock()
        lead = self.lead_s
        horizon = self.loop_ema if self.loop_ema is not None else DEFAULT_HORIZON_S
        loop_ms = self.loop_ema * 1000.0 if self.loop_ema is not None else 0.0
        decisions = []
        for circle in self.tracker.circles:
            target = BORDER_RADIUS_PX * circle.scale
            circle.prediction = predict_hit(circle.samples, target, circle.scale)
            if self.mode == "observe" and circle.last_ring is not None:
                self._log_ring(circle, t_cap, loop_ms)
            decision = decide_press(circle, circle.prediction, now, lead, horizon)
            if decision is None:
                self._maybe_save_ring_image(frame, circle, t_cap)
                continue
            press_time, reason, late_ms = decision
            circle.press_at = press_time
            circle.press_reason = reason
            circle.late_ms = late_ms
            circle.lead_ms = lead * 1000.0
            decisions.append((circle, press_time, reason, late_ms))
            self._on_decision(circle, press_time, reason, late_ms, t_cap, now)
            self._save_circle_image(frame, circle, t_cap, "decision")
        return decisions

    def _on_decision(self, circle, press_time, reason, late_ms, t_cap, now) -> None:
        self.counters["decisions"] += 1
        if reason == "fallback":
            self.counters["fallback"] += 1
        if late_ms > 0.5:
            self.counters["late"] += 1
        hit_in_ms = (circle.prediction[0] - now) * 1000.0 if circle.prediction else ""
        ring = circle.last_ring
        values = {
            "ring_px": ring.radius if ring else "",
            "ring_ref": ring.radius / circle.scale if ring else "",
            "hit_in_ms": hit_in_ms,
            "press_in_ms": (press_time - now) * 1000.0,
            "lead_ms": circle.lead_ms,
            "ping_range": ping_range_label(self.ping_index),
            "late_ms": late_ms,
            "detail": reason,
        }
        if self.mode == "play":
            self.logger.row(t_cap, "scheduled", circle, **values)
            self.scheduler.schedule_press(press_time, circle.key, circle)
            return
        self.logger.row(t_cap, "would_press", circle, **values)
        speed = ""
        if circle.prediction:
            speed = f", ring closing at {-circle.prediction[1] / circle.scale:.0f} px/s"
        late = f", {late_ms:.0f} ms late" if late_ms > 0.5 else ""
        print(
            f"[observe] circle #{circle.cid} key {circle.key}: would press in "
            f"{(press_time - now) * 1000.0:.0f} ms ({reason}{speed}{late})"
        )

    def _on_press_event(self, event, key, circle, planned, actual) -> None:
        """Called by the press thread."""
        if event == "pressed":
            circle.pressed_actual = actual
            self.counters["pressed"] += 1
            self.logger.row(
                actual,
                "pressed",
                circle,
                lead_ms=circle.lead_ms,
                late_ms=circle.late_ms,
                detail=f"{circle.press_reason}; timer_error_ms={(actual - planned) * 1000.0:.2f}",
            )
            late = f", {circle.late_ms:.0f} ms late" if circle.late_ms > 0.5 else ""
            print(f"[press] key {key} ({circle.press_reason}, {circle.lead_ms:.0f} ms early{late})")
        elif event == "skipped":
            circle.press_skipped = True
            self.counters["skipped"] += 1
            self.logger.row(planned, "skipped", circle, detail="Roblox was not the active window")
            print(f"[skip] key {key} not pressed: Roblox is not the active window")
        else:
            self.logger.row(planned, "press_error", circle, detail="key press failed")

    def _finish(self, circle: Circle, t_cap: float) -> None:
        self.finished.append(circle)
        detail = [f"samples={len(circle.samples)}"]
        if circle.samples:
            first, last = circle.samples[0], circle.samples[-1]
            detail.append(f"ring_ref={first[1] / circle.scale:.1f}->{last[1] / circle.scale:.1f}")
            detail.append(f"ring_seen_ms={(last[0] - first[0]) * 1000.0:.0f}")
        if circle.pressed_actual is not None:
            detail.append(f"vanished_after_press_ms={(circle.last_seen - circle.pressed_actual) * 1000.0:.0f}")
        elif circle.press_at is not None:
            detail.append(f"vanished_after_planned_press_ms={(circle.last_seen - circle.press_at) * 1000.0:.0f}")
        if circle.user_pressed_at is not None:
            detail.append(f"vanished_after_your_press_ms={(circle.last_seen - circle.user_pressed_at) * 1000.0:.0f}")
        self.logger.row(t_cap, "lost", circle, detail="; ".join(detail))

    # ----------------------------------------------------------------- your own presses (observe mode)
    def note_user_key(self, key: str, is_down: bool, when: float | None = None) -> None:
        """Keyboard thread: remembers when you pressed 1 or 3 yourself (observe mode)."""
        if not is_down:
            self._user_keys_down.discard(key)
            return
        if key in self._user_keys_down:
            return  # Windows repeats a held key; only the first press counts
        self._user_keys_down.add(key)
        self._user_presses.append((self.clock() if when is None else when, key))

    def _match_user_presses(self) -> None:
        """Links each of your presses to the button it was meant for and logs your timing."""
        while self._user_presses:
            pressed_at, key = self._user_presses.popleft()
            self.counters["user_presses"] += 1
            circle = self._circle_for_user_press(key, pressed_at)
            if circle is None:
                self.logger.row(pressed_at, "your_press", key=key, detail="no rhythm button with this number")
                continue
            circle.user_pressed_at = pressed_at
            self.counters["user_matched"] += 1
            values = {"ping_range": ping_range_label(self.ping_index), "detail": "your press"}
            if circle.prediction is not None:
                hit_time, speed = circle.prediction
                ring_px = BORDER_RADIUS_PX * circle.scale + speed * (pressed_at - hit_time)
                circle.user_hit_in_ms = (hit_time - pressed_at) * 1000.0
                values.update(
                    ring_px=ring_px,
                    ring_ref=ring_px / circle.scale,
                    speed_ref_s=speed / circle.scale,
                    hit_in_ms=circle.user_hit_in_ms,
                )
                side = "before" if circle.user_hit_in_ms >= 0 else "after"
                print(
                    f"[you] circle #{circle.cid} key {key}: you pressed "
                    f"{abs(circle.user_hit_in_ms):.0f} ms {side} the ring touched the button"
                )
            else:
                radius = circle.samples[-1][1]
                values.update(ring_px=radius, ring_ref=radius / circle.scale, detail="your press (ring speed not known yet)")
            self.logger.row(pressed_at, "your_press", circle, **values)

    def _circle_for_user_press(self, key: str, pressed_at: float):
        """The button with this number whose ring touches it closest to the moment you pressed."""
        best, best_rank = None, None
        for circle in self.tracker.circles:
            if circle.key != key or circle.user_pressed_at is not None or not ring_is_closing(circle):
                continue
            if circle.prediction is not None:
                rank = (0, abs(circle.prediction[0] - pressed_at))
            else:
                rank = (1, circle.samples[-1][1] / circle.scale)
            if best is None or rank < best_rank:
                best, best_rank = circle, rank
        return best

    def _log_ring(self, circle: Circle, t_cap: float, loop_ms: float) -> None:
        ring = circle.last_ring
        prediction = circle.prediction
        self.logger.row(
            t_cap,
            "ring",
            circle,
            ring_px=ring.radius,
            ring_ref=ring.radius / circle.scale,
            agreement=ring.agreement,
            speed_ref_s=prediction[1] / circle.scale if prediction else "",
            hit_in_ms=(prediction[0] - t_cap) * 1000.0 if prediction else "",
            ping_range=ping_range_label(self.ping_index),
            loop_ms=loop_ms,
        )

    # ----------------------------------------------------------------- images
    def _maybe_save_ring_image(self, frame, circle: Circle, t_cap: float) -> None:
        if self.mode != "observe" or circle.last_ring is None or not ring_is_closing(circle):
            return
        if "first" not in circle.image_tags:
            self._save_circle_image(frame, circle, t_cap, "first")
            self._maybe_save_full_frame(frame, t_cap)
        elif "near" not in circle.image_tags and circle.last_ring.radius < 120.0 * circle.scale:
            self._save_circle_image(frame, circle, t_cap, "near")

    def _save_circle_image(self, frame, circle: Circle, t_cap: float, tag: str) -> None:
        if self.mode != "observe" or tag in circle.image_tags:
            return
        name = f"c{circle.cid:04d}_key{circle.key}_{tag}_{int((t_cap - self.start_time) * 1000):08d}ms.jpg"
        if self.logger.save_image(name, annotate_circle(frame, circle, tag)):
            circle.image_tags.add(tag)

    def _maybe_save_full_frame(self, frame, t_cap: float) -> None:
        if self.mode != "observe" or self.full_frames_saved >= MAX_FULL_FRAMES:
            return
        image = np.ascontiguousarray(frame[:, :, :3])
        factor = 960.0 / image.shape[1]
        if factor < 1.0:
            image = cv2.resize(image, (960, int(image.shape[0] * factor)), interpolation=cv2.INTER_AREA)
        name = f"screen_{int((t_cap - self.start_time) * 1000):08d}ms.jpg"
        if self.logger.save_image(name, image):
            self.full_frames_saved += 1

    # ----------------------------------------------------------------- hotkeys
    def _register_hotkeys(self) -> None:
        try:
            keyboard.add_hotkey("f8", self._toggle_pause)
            keyboard.add_hotkey("f9", self._request_exit)
            keyboard.add_hotkey("f6", lambda: self._change_ping(-1))
            keyboard.add_hotkey("f7", lambda: self._change_ping(1))
        except Exception as error:
            print(f"Warning: hotkeys are not available ({error}). Close this window to stop the macro.")
        if self.mode != "observe":
            return
        try:
            for key in TEMPLATE_FILES:
                keyboard.hook_key(key, lambda event, key=key: self.note_user_key(key, event.event_type == "down"))
        except Exception as error:
            print(f"Note: your own presses of 1 and 3 will not be logged ({error}).")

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
        print(f"Ping range: {ping_range_label(new_index)} -> pressing {self.lead_s * 1000.0:.0f} ms early")
        warning = ping_range_warning(new_index)
        if warning:
            print(warning)

    def _on_scale_lock(self, width, height, scale) -> None:
        self.config["scale_lock"] = {"width": int(width), "height": int(height), "scale": round(float(scale), 5)}
        save_config(self.config_path, self.config)
        self.logger.row(self.clock(), "scale_lock", detail=f"{width}x{height} scale={scale:.4f}")
        print(f"Button size found and saved (screen scale {scale:.3f} on {width}x{height}).")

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

    def _print_status(self) -> None:
        parts = [
            f"[{self.mode}]",
            f"ping {ping_range_label(self.ping_index)} (pressing {self.lead_s * 1000.0:.0f} ms early)",
        ]
        if self.loop_ema:
            parts.append(f"{1.0 / self.loop_ema:.0f} checks/s")
        parts.append(self._source)
        width, height = self._frame_size
        if self.detector.locked_scale(width, height) is None:
            parts.append("looking for the button size (only the first time; use a Miku rhythm move)")
        elif self.loop_ema and self.loop_ema * 1000.0 > SLOW_LOOP_WARNING_MS:
            parts.append("WARNING: PC too slow for precise timing (close other programs or lower graphics)")
        if self.mode == "play" and REQUIRE_ROBLOX_FOCUS and not foreground_is_roblox():
            parts.append("Roblox is not the active window: keys are blocked")
        print(" | ".join(parts))

    def run(self) -> None:
        self._register_hotkeys()
        if self.scheduler is not None:
            self.scheduler.start()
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
                        self.tracker.circles.clear()
                        self._reset_requested = False
                    if self.paused:
                        time.sleep(0.05)
                        continue
                    before = self.clock()
                    try:
                        shot = sct.grab(self._region)
                    except Exception as error:
                        print(f"Screen capture failed ({error}); trying again...")
                        time.sleep(0.5)
                        next_window = 0.0
                        continue
                    after = self.clock()
                    self.process_frame(np.asarray(shot), (before + after) / 2.0)
                    loop = self.clock() - before
                    self.loop_ema = loop if self.loop_ema is None else 0.9 * self.loop_ema + 0.1 * loop
                    if len(self.loop_times) < 50000:
                        self.loop_times.append(loop)
                    if now >= next_status:
                        self._print_status()
                        next_status = now + STATUS_EVERY_S
                    if not self.tracker.circles:
                        time.sleep(0.001)
        finally:
            try:
                keyboard.unhook_all()
            except Exception:
                pass
            if self.scheduler is not None:
                self.scheduler.stop()
            self.logger.close()
            lines = self.summary_lines()
            self.logger.write_summary(self.mode, lines)
            print()
            print("\n".join(lines))
            print(f"\nLogs saved in: {self.logger.folder}")

    # ----------------------------------------------------------------- summary
    def summary_lines(self) -> list:
        circles = self.finished + list(self.tracker.circles)
        measured = [circle for circle in circles if len(circle.samples) >= FIT_MIN_SAMPLES and ring_is_closing(circle)]
        width, height = self._frame_size
        lines = [
            f"Miku macro v{VERSION} - {self.mode} summary ({self.logger.stamp})",
            f"Capture: {self._source}, {width}x{height}",
            f"Ping range: {ping_range_label(self.ping_index)} (pressing {self.lead_s * 1000.0:.0f} ms early)",
            f"Rhythm buttons with a ring: {len(measured)} "
            f"(other white shapes ignored: {len(circles) - len(measured)})",
        ]
        lock = self.detector.locked_scale(width, height)
        lines.append(f"Screen scale: {lock:.4f} (locked)" if lock else "Screen scale: not locked yet")
        if self.loop_times:
            loops = np.array(self.loop_times) * 1000.0
            lines.append(f"Loop time: median {np.median(loops):.1f} ms, 95% under {np.percentile(loops, 95):.1f} ms")
        speeds, seen_ms, first_ref, end_ratio = [], [], [], []
        for circle in measured:
            times = np.array([sample[0] for sample in circle.samples])
            radii = np.array([sample[1] for sample in circle.samples]) / circle.scale
            fit = line_fit(list(zip(times.tolist(), radii.tolist())))
            if fit is not None:
                speeds.append(-fit[0])
            seen_ms.append((times[-1] - times[0]) * 1000.0)
            first_ref.append(radii[0])
            if times.size >= 6 and times[-1] - times[0] >= 0.15:
                coefficients = np.polyfit(times - times[0], radii, 2)
                start_speed = coefficients[1]
                end_speed = coefficients[1] + 2.0 * coefficients[0] * (times[-1] - times[0])
                if start_speed < 0:
                    end_ratio.append(end_speed / start_speed)
        if speeds:
            lines.append(f"Ring speed: median {np.median(speeds):.0f} px/s at scale 1.0 (min {min(speeds):.0f}, max {max(speeds):.0f})")
        if seen_ms:
            lines.append(f"Ring seen for: median {np.median(seen_ms):.0f} ms | first seen at radius {np.median(first_ref):.0f} px (scale 1.0)")
        if end_ratio:
            lines.append(
                f"End speed / start speed: median {np.median(end_ratio):.2f} "
                "(1.00 = constant speed, below 0.80 = slows down near the end)"
            )
        counters = self.counters
        if self.mode == "observe":
            lines.append(
                f"Would press: {counters['decisions']} (fallback {counters['fallback']}, late {counters['late']})"
            )
            if counters["user_presses"]:
                lines.append(
                    f"Your own presses of 1/3: {counters['user_presses']} "
                    f"(on a rhythm button: {counters['user_matched']})"
                )
                timing = [circle.user_hit_in_ms for circle in circles if circle.user_hit_in_ms is not None]
                if timing:
                    lines.append(
                        f"You pressed: median {np.median(timing):.0f} ms before the ring touched the button "
                        "(negative = after)"
                    )
                vanish = [
                    (circle.last_seen - circle.user_pressed_at) * 1000.0
                    for circle in self.finished
                    if circle.user_pressed_at is not None
                ]
                if vanish:
                    lines.append(f"Button disappeared after your press: median {np.median(vanish):.0f} ms")
        else:
            lines.append(
                f"Pressed: {counters['pressed']} | fallback {counters['fallback']} | late {counters['late']} "
                f"| skipped (Roblox not active) {counters['skipped']}"
            )
            vanish = [
                (circle.last_seen - circle.pressed_actual) * 1000.0
                for circle in self.finished
                if circle.pressed_actual is not None
            ]
            if vanish:
                lines.append(f"Button disappeared after the press: median {np.median(vanish):.0f} ms")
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
    parser = argparse.ArgumentParser(description="Miku rhythm macro for Anime Battle Arena (ping-aware).")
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
    print(f" Miku Rhythm Macro for Anime Battle Arena - v{VERSION} (ping-aware)")
    print("=" * 64)
    if args.mode:
        mode = args.mode
    else:
        choice = ask_choice(
            "Mode:",
            ["Play (presses 1 and 3 for you)", "Observe only (no key presses, saves a log for calibration)"],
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
    print(f"Mode: {mode.upper()} | ping {ping_range_label(ping_index)} -> pressing {lead_seconds(ping_index) * 1000.0:.0f} ms early")
    warning = ping_range_warning(ping_index)
    if warning:
        print(warning)
    print("Hotkeys: F8 pause/resume | F9 exit | F6 lower ping range | F7 higher ping range")
    if mode == "observe":
        print("Observe mode: the macro presses nothing. Play normally (press 1 and 3 yourself),")
        print("use Miku's rhythm moves a few times, then press F9.")
    else:
        print("Keys are only pressed while Roblox is the active window.")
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
