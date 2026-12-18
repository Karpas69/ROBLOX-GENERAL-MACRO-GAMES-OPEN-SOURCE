"""
QTE Bot - aperta sozinho a letra destacada (brilhante) dos Quick Time Events.

Como funciona:
  1. Tira prints da tela (so da regiao central, onde as letras aparecem).
  2. Procura a letra AMARELA brilhante (a letra "ativa").
  3. Descobre qual letra e (Q, E, R...) comparando a forma com modelos.
  4. Aperta a tecla e espera o destaque mudar de lugar.

Instalar (uma vez):
    pip install mss opencv-python numpy

Usar:
    python qte_bot.py                 -> roda o bot (deixe o Roblox em foco)
    python qte_bot.py --testar print.png   -> testa a deteccao em um print
    python qte_bot.py --aprender F    -> ensina uma letra nova (veja o README no final)

Atalhos enquanto roda:  F6 = pausar/continuar   |   F7 = sair
"""
import argparse
import ctypes
import json
import os
import random
import sys
import time

import cv2
import numpy as np

SIZE = 32
HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_FILE = os.path.join(HERE, "qte_templates.json")
DEBUG_DIR = os.path.join(HERE, "qte_debug")

# Regiao da tela (fracoes da tela) onde ficam as caixinhas das letras.
ROI_FRAC = (0.20, 0.25, 0.80, 0.82)  # esquerda, topo, direita, baixo

# Cor da letra destacada (amarelo vivo) em HSV do OpenCV.
YELLOW_LO = (18, 120, 190)
YELLOW_HI = (34, 255, 255)

# Modelos de letras ja incluidos (extraidos do seu print: Q, E, R).
# Letras usadas: E R T Q W F S A
BUILTIN_TEMPLATES = {
    "E": ["fffffffffffffffffffffffffffffffffffffffcfe000000fe000000fe000000fe000000fe0000003e0000003e0000003e0000003e0000003ffffffc3ffffff83ffffff83ffe7ff83e0000003e0000003e0000003e0000003e0000003e0000003e0000003e0000003e000000fffffffffffffffffffffffffffffffffffffffc"],
    "R": ["3fff80003ffffc003fffff803fffff803fffffe03e001ff83e0003fc3e0001fc3e0000fc3e00007c3e00007c3e0000fc3e0000fc7e0001fcfe0003f0fe001fe03e0fff803fffff00fffffc00fffffc00ffffff00fe01ff80fe003fe0fe000fe0fe0007e0fe0003f8fe0000fcfe0000fcfe00007ffe00003ffe00001c20000018"],
    "Q": ["0007f000007ffe0000ffff8000ffffc007ffffe007f007f00f8001f01f0000f81f0000f83e00007c7e00007e7e00007ef800007ef800001ef800001ef800003ef800007ef800007ef800007ef8000078780000f87c01f0f87e03f0f83e03fff01f00ffe01f807fe00ff9fff007fffff800fffcff00fff8ff001f807e0000000e"],
}

# Formas geradas de fontes comuns (reforco para letras que ainda nao foram aprendidas).
SEED_TEMPLATES = {
    "E": [
        "fffffffefffffffefffffffefffffffefffffffefffffffeff800000ff800000ff800000ff800000ff800000ff800000ff800000fffffff8fffffff8fffffff8fffffff8fffffff8ff800000ff800000ff800000ff800000ff800000ff800000ff800000ff800000ffffffffffffffffffffffffffffffffffffffffffffffff",
        "fffffffefffffffefffffffefffffffefffffffeff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000fffffff8fffffff8fffffff8fffffff8fffffff8ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ffffffffffffffffffffffffffffffffffffffff",
        "fffffffffffffffefffffffefffffffefffffffcffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000fffffff0fffffff0fffffff0fffffff0fffffff0ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffffffffffffffffffffffffffffffffffffffff",
        "ffffffffffffffffffffffffffffffffffffffffffc00000ffc00000ffc00000ffc00000ffc00000ffc00000ffc00000ffc00000ffe00000ffffffe0ffffffe0ffffffe0ffffffe0ffe00000ffc00000ffc00000ffc00000ffc00000ffc00000ffc00000ffc00000ffc00000ffffffffffffffffffffffffffffffffffffffff",
        "3ffffffc7fffffff7fffffff7fffffff7ffffffe7ffffffc7f8000007f8000007f8000007f000000ff000000ffffffe0fffffff0fffffff8fffffff8fffffff8ffffffe0ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ffffffe0fffffff8fffffffcfffffffcfffffffc7ffffff8",
    ],
    "R": [
        "ffffff80fffffff0fffffff8fffffffcfffffffcfffffffeff0003feff0001ffff0001ffff0001ffff0001feff0001feff0001feff0007fcfffffff8fffffff0ffffffc0ffffffe0fffffff8ff801ff8ff0007fcff0003fcff0003fcff0003fcff0003fcff0003fcff0003fcff0003fcff0003fcff0003feff0001ffff0001ff",
        "fffffe00ffffff80ffffffe0fffffff0fffffff8fe000ffcfe0003fcfe0003fcfe0001fcfe0001fcfe0001fcfe0001fcfe0003fcfe0007f8ff007ff8fffffff0ffffffe0ffffff80fffffe00fffffe00fe00ff00fe007f80fe003fc0fe003fc0fe001fe0fe000ff0fe000ff0fe0007f8fe0003fcfe0003fcfe0001fefe0001ff",
        "fffff000ffffff00ffffffc0ffffffe0fffffff0ff003ff8ff000ff8ff0007f8ff0007f8ff0007f8ff0007f8ff0007f8ff000ff8ff001ff0ff80fff0ffffffc0ffffff80fffffe00fffff800ff07fc00ff03fe00ff01ff00ff00ff00ff00ff80ff007fc0ff003fe0ff003ff0ff001ff8ff000ff8ff0007fcff0007feff0003ff",
        "ffffe000fffffc00ffffff80ffffffc0ffffffe0ff003ff0ff001ff0ff000ff0ff000ff8ff0007f8ff000ff8ff000ff0ff000ff0ff001fe0ff007fe0ffffffc0ffffff80fffffe00fffff000fffffc00ff07fe00ff03ff00ff01ff00ff00ff80ff007fc0ff007fe0ff003ff0ff001ff8ff000ff8ff0007fcff0003feff0001ff",
        "3ffff0007ffffe007fffff807fffffc07fffffe07f80fff07f801ff87f8007f87f8007fc7f8003fc7f8007fc7f8007fc7f801ff87f807ff87ffffff07fffffe0ffffff80fffffe00fffff000fffff800ff3ffc00ff0ffe00ff07ff80ff03ffe0ff00fff0ff007ff8ff003ffeff000fffff0007ffff0001ff7f0000fe7c000018",
    ],
    "T": [
        "ffffffffffffffffffffffffffffffffffffffffffffffff000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000",
        "ffffffffffffffffffffffffffffffffffffffff000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000",
        "fffffffffffffffffffffffefffffffefffffffe000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000",
        "ffffffffffffffffffffffffffffffffffffffff000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000000ff000",
        "3ffffffcffffffffffffffffffffffff7fffffff3ffffffc0007f0000007f0000007f0000007f0000007f0000007f0000007f0000007f0000007f0000007f0000007f0000007f0000007f000000fe000000fe000000fe000000fe000000fe000000fe000000fe000000fe000000fe000000fe000000fe0000007e0000003c000",
    ],
    "Q": [
        "001ff80000ffff0001ffff8007ffffe00ffffff01ff81ff81fe007f83fc003fc7f8001fe7f0000fe7f0000fefe00007ffe00007ffe00007ffe00007ffe00007ffe00007ffe00007ffe00007ffe00187f7f003cfe7f007efe7f807ffe3fc03ffc1fe01ff81ff81ff80ffffff807fffffc01fffffe007ffe7f000ff03c00000018",
        "001ff80001ffff8007ffffe00ffffff01ff00ff83fc003fc7f8001fe7f0000fe7f0000fffe00007ffe00007ffe00007ffe00007ffe00007ffe00007ffe00007f7e00007f7f0000fe7f8001fe3fc003fc1fe007f80ffffff007ffffe001ffff80007ffc000003f8000003f8000001fe000001fff80000fff800003ff800000ff8",
        "003ff00001fffe0003ffff800fffffc01fe01fe01fc00ff03f8007f07f0003f87f0001f87e0001fcfe0001fcfe0001fcfe0001fcfe0001fcfe0001fcfe0001fcfe0001fcfe0001fc7f0001fc7f0003f87f0003f83f8007f01fc00fe01ff03fc00fffff8003fffe0000fffff0000ffffe000007ff000000fe0000007c00000018",
        "001fe00000fffc0003ffff0007ffff800ff8ffc01fc01fe03f8007f03f0003f07e0003f87e0001f8fe0001f8fc0001fcfc0001fcfc0001fcfc0001fcfc0001fcfe0001f87e0001f87e0001f87f0003f03f8007f01fc00fe01ff07fc007ffffc003ffff8001ffffc0003fffe000000fe0000003f8000003fc000001fe0000007f",
        "0003fe00003fffc000fffff001fffff803fffffc07fe03fc0ff800fe1fe0007e1fc0007f3f80003f7f00003f7f00003f7e00003ffe00003ffc00003ffc00007ffc00007efc01c0fefc03e0fefc07f9fcfe07fffc7f03fff87f81fff03fe0fff01fffffe00ffffff007fffff801fffffc007ffbfc000001fe0000007e0000003c",
    ],
    "W": [
        "fc07e03ffc07e03ffc07e03e7c07e03e7c07e03e7c0fe07e7c0fe07e3e0ff07c3e0ff07c3e0ef07c3e0ef07c3e1e70f81e1e78f81f1e78f81f1e78f81f1c78f80f1c78f00f3c38f00f3c3df00fbc3df00fbc3de007b83de007b81fe007f81fe007f81fc003f81fc003f81fc003f81fc003f01fc003f00f8001f00f8001f00f80",
        "f807e01ff807e01f7807e01f7c07f01e7c07f03e7c0ff03e7c0ff03e7c0ff03e3c0ff03c3e0ff03c3e0ff87c3e1e787c3e1e787c1e1e78781e1e78781f1e7c781f1c3cf81f3c3cf80f3c3cf80f3c3cf00f3c3cf00f3c3cf00fbc1ef00ff81ff007f81fe007f81fe007f81fe007f81fe007f00fe003f00fc003f00fc003f00fc0",
        "f807e01ff807e01ffc07e01f7c07e01f7c07f01e7c0ff03e7c0ff03e7c0ff03e7c0ff03e7c0ff03e3e0e783c3e1e783c3e1e787c3e1e787c3e1e787c3e1c387c1e1c3c7c1f3c3c781f3c3c781f3c3cf81f3c3cf81f383cf80f381ef80f781ef00f781ef00ff81ef00ff81ff00ff01ff00ff00ff007f00fe007f00fe007f00fe0",
        "f803c01ff803c01ff803e01f7c07e01e7c07e03e7c07e03e7c07e03e7c07f03c3e0ff03c3e0ff07c3e0ff07c3e0ff07c1e1e78781e1e78781f1e78781f1e78f81f1c3cf80f3c3cf00f3c3cf00fbc3cf00fb81df00fb81fe007f81fe007f81fe007f81fe007f00fe003f00fc003f00fc003f00fc003e00fc003e0078001e00780",
        "7001c00ef803c00ff803e01ff807e01ff807e01ff807e01f7c07f01f7c0ff03e7c0ff03e7c0ff03e3e0ff83e3e1ff87c3e1ff87c3e1ff87c1f1ffc7c1f3f7cf81f3e7cf81f3e7cf80fbe7cf80fbe3ff00ffc3ff00ffc3ff007fc3ff007fc1fe007f81fe007f81fe007f81fe003f80fc003f00fc003f00fc001f0078001e00380",
    ],
    "F": [
        "ffffffffffffffffffffffffffffffffffffffffffffffffff800000ff800000ff800000ff800000ff800000ff800000ffc00000fffffff8fffffff8fffffff8fffffff8fffffff8ffc00000ff800000ff800000ff800000ff800000ff800000ff800000ff800000ff800000ff800000ff800000ff800000ff800000ff800000",
        "ffffffffffffffffffffffffffffffffffffffffff800000ff800000ff800000ff800000ff800000ff800000ff800000ff800000ff800000ff800000fffffffefffffffefffffffefffffffefffffffeff800000ff800000ff800000ff800000ff800000ff800000ff800000ff800000ff800000ff800000ff800000ff800000",
        "fffffffffffffffefffffffefffffffefffffffcffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000fffffff0fffffff0fffffff0fffffff0fffffff0ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000",
        "ffffffffffffffffffffffffffffffffffffffffffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000fffffff0fffffff8fffffff8fffffff8fffffff8ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000ffe00000",
        "1ffffffc7fffffff7fffffff7fffffff7ffffffe7ffffff87f8000007f8000007f8000007f8000007f8000007fffffc0fffffff0fffffff8fffffff8fffffff8ffffffe0ff800000ff800000ff800000ff800000ff800000ff800000ff800000ff000000ff000000ff000000ff000000ff000000ff000000ff0000003c000000",
    ],
    "S": [
        "007ff80003ffff800fffffc01ffffff03ffffff87fe01ff87f8007fc7f0003fcff0001fcff0001fe7f8000007fe000007ffe00003ffffc001fffffc00ffffff001fffffc000ffffe00003ffe000003ff000001ff000000ffff0000ffff0000ffff8000ff7fc001fe7ff007fe3ffffffc1ffffff807fffff003ffffc0003ffc00",
        "003ffe0001ffffc007fffff00ffffff81ffffffc3fe007fc3fc003fe3f8001fe7f8000807f8000003fc000003ff000001fff00001ffff8000fffff8003fffff000fffff8000ffffc00003ffe000007ff000001ff000000ff000000ff7f0000ffff0000ffffc001ff7ff007fe3ffffffc1ffffffc0ffffff003ffffc0003ffe00",
        "001ffe0000ffffc003fffff80ffffffc1ffffffc1ff001f83fe000303fc000003fc000003fe000003ff000003ffc00001fffc0000ffffc0007ffff8000ffffe0003ffff80003fffc00003ffe000007ff000003ff000001ff000000ff000000ff000001ff1c0003fe3f0007fe7ffffffc7ffffff81fffffe007ffff80007ffc00",
        "000fff00007fffe003fffffc07fffffe0ffffffc1ffc03f81ff000703fe000003fe000003fe000003ff000001ffc00001fffc0001ffffc0007ffff8003fffff000fffff8000ffffc00007ffe00000fff000003ff000001ff000001ff000001ff1e0003fe3fc007fe7ff83ffcfffffffc7ffffff01fffffe003ffff80003ffc00",
        "0003ff00003fffe000fffff803fffffc07fffffc0ffe0ffc1ff000701fe000003fc000003fc000003fc000003fc000003fe000001fffff801ffffff00ffffff803fffffc00fffffe00000ffe000000ff0000007f0000007f0000007f000000ff7c0001feff0007fefff0fffc7ffffff87ffffff01fffffc007ffff0000fff000",
    ],
    "A": [
        "000ff000000ff800001ff800001ffc00001ffc00003ffc00003ffe00007ffe00007ffe00007e7f0000fe7f0000fe7f0000fc3f8001fc3f8001fc1fc003f81fc003f81fc003f80fe007f00fe007f00fe00ffffff00ffffff00ffffff81ffffff81ffffff81ffffffc3f8001fc3f8001fc7f8000fe7f0000fe7f0000ffff00007f",
        "000ff000001ff800001ff800001ffc00003ffc00003ffc00003f7e00007e7e00007e7e00007e3f0000fc3f0000fc3f8001fc1f8001f81f8001f81fc003f80fc003f00fc007f00fe007f007e007ffffe00ffffff00ffffff00ffffff81ffffff81fc001f83f8001fc3f8001fc3f8000fc7f0000fe7f0000fe7e00007ffe00007f",
        "001ff800001ff800001ff800003ffc00003ffc00003ffc00007efe00007e7e0000fe7f0000fc7f0000fc3f0001fc3f8001f83f8003f81f8003f81fc003f01fc007f00fe007f00fe007e00fe00fe007f00ffffff00ffffff01ffffff81ffffff83ffffff83f8003fc3f8001fc7f8001fe7f0001fe7f0000feff0000fffe0000ff",
        "000ff000000ff000000ff800001ff800001ff800001ffc00003ffc00003f7e00007e7e00007e7e00007e3f0000fc3f0000fc1f8001fc1f8001f81f8001f80fc003f00fc003f00fe007f007e007f007e007fffff00ffffff00ffffff01ffffff81fc001f81f8001fc3f8001fc3f8000fc7f0000fe7f0000fe7f00007ffe00007f",
        "0003c0000007e000000ff000001ff800001ff800003ff800003ffc00007ffc00007ffe00007ffe0000ffff0000fe7f0001fe7f8001fc3f8003fc3fc003fc3fc007ffffe007ffffe00fffffe00ffffff01ffffff01ffffff81fc003f83fc003fc3f8001fc7f8001fe7f0000feff0000fffe00007ffe00007ffc00003e7800001c",
    ],
}

# Scancodes (teclado US) -> o jogo enxerga como tecla fisica.
SCANCODES = {}
for _row, _start in (("qwertyuiop", 0x10), ("asdfghjkl", 0x1E), ("zxcvbnm", 0x2C)):
    for _i, _ch in enumerate(_row):
        SCANCODES[_ch] = _start + _i
for _i, _ch in enumerate("1234567890"):
    SCANCODES[_ch] = 0x02 + _i
SCANCODES["space"] = 0x39

IS_WIN = os.name == "nt"


# ----------------------------------------------------------------------------
# Teclado (SendInput com scancode - funciona em jogos, inclusive Roblox)
# ----------------------------------------------------------------------------
if IS_WIN:
    PUL = ctypes.POINTER(ctypes.c_ulong)

    class KeyBdInput(ctypes.Structure):
        _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
                    ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong),
                    ("dwExtraInfo", PUL)]

    class HardwareInput(ctypes.Structure):
        _fields_ = [("uMsg", ctypes.c_ulong), ("wParamL", ctypes.c_short),
                    ("wParamH", ctypes.c_ushort)]

    class MouseInput(ctypes.Structure):
        _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                    ("mouseData", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
                    ("time", ctypes.c_ulong), ("dwExtraInfo", PUL)]

    class InputI(ctypes.Union):
        _fields_ = [("ki", KeyBdInput), ("mi", MouseInput), ("hi", HardwareInput)]

    class Input(ctypes.Structure):
        _fields_ = [("type", ctypes.c_ulong), ("ii", InputI)]

    def _send(scan, up):
        extra = ctypes.c_ulong(0)
        ii = InputI()
        flags = 0x0008 | (0x0002 if up else 0)  # SCANCODE | KEYUP
        ii.ki = KeyBdInput(0, scan, flags, 0, ctypes.pointer(extra))
        cmd = Input(ctypes.c_ulong(1), ii)
        ctypes.windll.user32.SendInput(1, ctypes.pointer(cmd), ctypes.sizeof(cmd))

    def press_key(ch, hold=0.04):
        scan = SCANCODES[ch.lower()]
        _send(scan, False)
        time.sleep(hold)
        _send(scan, True)

    def hotkey_down(vk):
        return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
else:
    def press_key(ch, hold=0.04):
        print(f"   (simulado) apertaria '{ch}'")

    def hotkey_down(vk):
        return False

VK_F6, VK_F7 = 0x75, 0x76


# ----------------------------------------------------------------------------
# Janela do Roblox (so aperta tecla com o Roblox na frente)
# ----------------------------------------------------------------------------
if IS_WIN:
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _user32.GetForegroundWindow.restype = wintypes.HWND
    _user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    _user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    _kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    def _nome_do_processo(hwnd):
        pid = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = _kernel32.OpenProcess(0x1000, False, pid.value) if pid.value else None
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

    def roblox_em_foco():
        """True quando a janela da frente e o Roblox (o jogo, nunca o Roblox Studio).
        Assim o bot nunca digita letras no Discord, no navegador etc."""
        hwnd = _user32.GetForegroundWindow()
        if not hwnd:
            return False
        nome = _nome_do_processo(hwnd)
        if "studio" in nome:
            return False
        if nome.startswith("robloxplayer"):
            return True
        tamanho = _user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(tamanho + 1)
        _user32.GetWindowTextW(hwnd, buffer, tamanho + 1)
        return buffer.value == "Roblox"
else:
    def roblox_em_foco():
        return True


def abrir_captura():
    """Abre a captura de tela: mss.MSS nas versoes novas da biblioteca, mss.mss nas antigas
    (o mss.mss esta marcado para ser removido)."""
    import mss
    fabrica = getattr(mss, "MSS", None) or mss.mss
    return fabrica()


# ----------------------------------------------------------------------------
# Reconhecimento das letras
# ----------------------------------------------------------------------------
def normalize(mask):
    """Recorta a letra, estica para 32x32 e devolve uma matriz booleana."""
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    crop = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    small = cv2.resize(crop, (SIZE, SIZE), interpolation=cv2.INTER_AREA)
    return small > 127


def to_hex(arr):
    return np.packbits(arr.flatten()).tobytes().hex()


def from_hex(h):
    bits = np.unpackbits(np.frombuffer(bytes.fromhex(h), dtype=np.uint8))
    return bits[:SIZE * SIZE].reshape(SIZE, SIZE).astype(bool)


def load_templates():
    data = {k: list(v) for k, v in BUILTIN_TEMPLATES.items()}
    for k, v in SEED_TEMPLATES.items():
        data.setdefault(k, []).extend(v)
    if os.path.exists(TEMPLATES_FILE):
        with open(TEMPLATES_FILE, "r", encoding="utf-8") as f:
            for k, v in json.load(f).items():
                data.setdefault(k.upper(), []).extend(v)
    return {k: [from_hex(h) for h in v] for k, v in data.items()}


def classify(letter_mask, templates):
    """Devolve (letra, nota 0..1, nota da segunda melhor)."""
    n = normalize(letter_mask)
    if n is None:
        return None, 0.0, 0.0
    best = {}
    for letter, tpls in templates.items():
        s = 0.0
        for t in tpls:
            inter = np.logical_and(n, t).sum()
            union = np.logical_or(n, t).sum()
            s = max(s, inter / union if union else 0.0)
        best[letter] = s
    ranked = sorted(best.items(), key=lambda kv: kv[1], reverse=True)
    top = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0.0
    return top[0], top[1], second


def find_highlights(frame_bgr, scale):
    """Acha TODAS as letras amarelas. Devolve lista de (mask_da_letra, (cx, cy))."""
    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, YELLOW_LO, YELLOW_HI)
    joined = cv2.dilate(mask, np.ones((5, 5), np.uint8))  # junta pedacos da mesma letra
    n, labels, stats, cents = cv2.connectedComponentsWithStats(joined, 8)
    found = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if not (16 * scale <= h <= 64 * scale and 10 * scale <= w <= 64 * scale):
            continue
        letter = mask[y:y + h, x:x + w]
        if letter.sum() / 255 < 60 * scale * scale:  # pouco amarelo = ruido
            continue
        found.append((area, letter, (x + w // 2, y + h // 2)))
    found.sort(key=lambda f: f[0], reverse=True)
    return [(m, c) for _, m, c in found]


def find_highlight(frame_bgr, scale):
    """Versao simples: so a maior letra amarela (ou None)."""
    found = find_highlights(frame_bgr, scale)
    return found[0] if found else None


def roi_of(mon):
    l, t, r, b = ROI_FRAC
    return {
        "left": mon["left"] + int(mon["width"] * l),
        "top": mon["top"] + int(mon["height"] * t),
        "width": int(mon["width"] * (r - l)),
        "height": int(mon["height"] * (b - t)),
    }


# ----------------------------------------------------------------------------
# Modos
# ----------------------------------------------------------------------------
def mode_test(path, args):
    img = cv2.imread(path)
    if img is None:
        sys.exit(f"Nao consegui abrir {path}")
    H, W = img.shape[:2]
    l, t, r, b = ROI_FRAC
    x0, y0, x1, y1 = int(W * l), int(H * t), int(W * r), int(H * b)
    det = find_highlight(img[y0:y1, x0:x1], H / 1080)
    if det is None:
        print("Nenhuma letra destacada encontrada.")
        return
    mask, (cx, cy) = det
    letter, score, second = classify(mask, load_templates())
    print(f"Letra destacada: {letter}  (confianca {score:.2f}, 2o lugar {second:.2f}) "
          f"na posicao ({cx + x0}, {cy + y0})")
    cv2.rectangle(img, (x0, y0), (x1, y1), (0, 255, 0), 2)
    cv2.circle(img, (cx + x0, cy + y0), 40, (0, 0, 255), 3)
    out = os.path.join(HERE, "qte_teste_resultado.png")
    cv2.imwrite(out, img)
    print(f"Imagem anotada salva em {out}")


def wait_hotkeys(state):
    if hotkey_down(VK_F7):
        print("F7 -> saindo.")
        return False
    if hotkey_down(VK_F6):
        state["paused"] = not state["paused"]
        print("PAUSADO" if state["paused"] else "RODANDO")
        time.sleep(0.4)
    return True


def mode_learn(letter, args):
    letter = letter.upper()
    print(f"Aprendendo a letra {letter}. Faca aparecer um QTE com a letra {letter} destacada...")
    print("(F7 para cancelar)")
    state = {"paused": False}
    with abrir_captura() as sct:
        mon = sct.monitors[args.monitor]
        roi = roi_of(mon)
        scale = mon["height"] / 1080
        while wait_hotkeys(state):
            frame = np.array(sct.grab(roi))[:, :, :3]
            det = find_highlight(frame, scale)
            if det is not None:
                mask, _ = det
                n = normalize(mask)
                data = {}
                if os.path.exists(TEMPLATES_FILE):
                    with open(TEMPLATES_FILE, "r", encoding="utf-8") as f:
                        data = json.load(f)
                data.setdefault(letter, []).append(to_hex(n))
                with open(TEMPLATES_FILE, "w", encoding="utf-8") as f:
                    json.dump(data, f)
                print(f"Letra {letter} salva em {TEMPLATES_FILE}")
                return
            time.sleep(0.02)


def mode_run(args):
    templates = load_templates()
    print("Letras conhecidas:", ", ".join(sorted(templates)))
    print("F6 = pausar/continuar | F7 = sair")
    print("Deixe o Roblox em foco (com outra janela na frente, nenhuma tecla e apertada). Esperando QTE...")
    state = {"paused": False}
    blocked = []   # [(x, y, hora)] letras ja apertadas que ainda estao acesas
    seen = {}      # confirmacao por posicao: chave -> contagem de frames
    pressed = 0
    if args.debug:
        os.makedirs(DEBUG_DIR, exist_ok=True)

    def near(a, b, d=30):
        return abs(a[0] - b[0]) + abs(a[1] - b[1]) <= d

    with abrir_captura() as sct:
        mon = sct.monitors[args.monitor]
        roi = roi_of(mon)
        scale = mon["height"] / 1080
        while wait_hotkeys(state):
            if state["paused"]:
                time.sleep(0.05)
                continue
            frame = np.array(sct.grab(roi))[:, :, :3]
            cands = find_highlights(frame, scale)
            centers = [c for _, c in cands]
            now = time.time()

            # solta as letras que apagaram; tenta de novo as que ficaram acesas por muito tempo
            blocked = [b for b in blocked if any(near(b, c) for c in centers)]
            blocked = [b for b in blocked if now - b[2] < args.retry]

            target = None
            for mask, (cx, cy) in cands:
                if any(near((cx, cy), b) for b in blocked):
                    continue  # essa ja foi apertada, espera apagar
                letter, score, second = classify(mask, templates)
                if letter is None or score < args.confianca or (score - second) < args.margem:
                    if args.debug:
                        cv2.imwrite(os.path.join(DEBUG_DIR, f"duvida_{int(now*1000)}.png"), mask)
                        print(f"   duvida: {letter} {score:.2f} (2o {second:.2f})")
                    continue
                target = (letter, score, cx, cy)
                break

            if target is None:
                seen = {}
                continue

            letter, score, cx, cy = target
            key = (letter, cx // 25, cy // 25)
            seen = {key: seen.get(key, 0) + 1}
            if seen[key] < args.confirmacoes:
                continue  # sem sleep: ja pega o proximo frame

            if args.atraso > 0:
                time.sleep(max(0.0, args.atraso + random.uniform(-0.01, 0.015)))
            if not roblox_em_foco():
                if not state.get("aviso_foco"):
                    print("Roblox nao esta na frente: nenhuma tecla apertada ate voce voltar para o Roblox.")
                    state["aviso_foco"] = True
                seen = {}
                continue
            state["aviso_foco"] = False
            press_key(letter.lower(), hold=random.uniform(0.025, 0.045))
            pressed += 1
            print(f"[{pressed}] apertou {letter}  (confianca {score:.2f})")
            blocked.append((cx, cy, time.time()))
            seen = {}


def main():
    ap = argparse.ArgumentParser(description="Bot de Quick Time Event")
    ap.add_argument("--testar", metavar="IMAGEM", help="testa a deteccao em um print")
    ap.add_argument("--aprender", metavar="LETRA", help="ensina uma letra nova")
    ap.add_argument("--monitor", type=int, default=1, help="numero do monitor (1 = principal)")
    ap.add_argument("--atraso", type=float, default=0.02, help="espera antes de apertar (s)")
    ap.add_argument("--confirmacoes", type=int, default=1, help="frames seguidos para confirmar")
    ap.add_argument("--confianca", type=float, default=0.55, help="nota minima da letra (0-1)")
    ap.add_argument("--margem", type=float, default=0.03, help="diferenca minima pro 2o lugar")
    ap.add_argument("--retry", type=float, default=0.8, help="reaperta a mesma letra se continuar acesa apos X s")
    ap.add_argument("--debug", action="store_true", help="salva recortes quando ficar em duvida")
    args = ap.parse_args()

    if args.testar:
        mode_test(args.testar, args)
    elif args.aprender:
        mode_learn(args.aprender, args)
    else:
        mode_run(args)


if __name__ == "__main__":
    main()
