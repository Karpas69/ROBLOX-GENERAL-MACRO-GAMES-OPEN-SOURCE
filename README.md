# Roblox Vision Macros & QTE Bots

> **Made by Karpas & AI (Gemini)** — A public personal/portfolio archive of external Python Computer Vision macros and Quick Time Event (QTE) automation scripts for Roblox games.

- **100% AI-Made ("Vibe Coded"):** Every script in this repository was built entirely using Artificial Intelligence (Gemini) as a hobby and portfolio showcase.
- **100% External & Safe:** All bots operate strictly outside the game using real-time screen capture (`mss` + `OpenCV` + `NumPy`) and OS-level simulated input (`pydirectinput` / Win32 `SendInput`). They **never** inject DLLs, read or write game memory, or modify game files, and contain zero compiled or obfuscated binaries.
- **100% Open Source:** Every line of Python code is plain-text, readable, and open for anyone to inspect, study, fork, or customize.

---

## Repository Structure

```text
ABA-MIKU-MACRO/
├── MIKU MACRO_ABA/
│   ├── ritmo_aleatorio1.py   # Anime Battle Arena (ABA) — Miku Skill 1 rhythm QTE macro
│   ├── ritmo_aleatorio.py    # Anime Battle Arena (ABA) — Miku Skill 3 rhythm QTE macro
│   ├── numero1.png           # Reference template for digit "1"
│   └── numero3.png           # Reference template for digit "3"
├── ASTD/
│   └── AUTOPLAYCLIC.PY       # All Star Tower Defense — Auto Battle & 20-Gem Confirm macro
├── STAND OUT/
│   └── QTE_STAND_OUT.py      # Stand Out — Highlighted Letter QTE bot (with CLI & learning mode)
└── README.md
```

### Quick Overview

| Folder | Target Game | What It Does | Hotkeys |
| :--- | :--- | :--- | :--- |
| **`MIKU MACRO_ABA/`** | Anime Battle Arena (ABA) | Detects Miku QTE circles (`1` / `3`) and presses the key when the cyan ring hits the trigger radius | `F8` Pause/Resume · `F9` Exit |
| **`ASTD/`** | All Star Tower Defense | Auto-clicks the `Auto Battle` toggle (red dot) and confirms the `20 Gems` continue popup | `F8` Pause/Resume · `F9` Exit |
| **`STAND OUT/`** | Stand Out | Detects yellow highlighted QTE letters (`E, R, T, Q, W, F, S, A`, etc.) and presses the matching key | `F6` Pause/Resume · `F7` Exit |

---

## Requirements & Installation

- **OS:** Windows (required by `pydirectinput`, `keyboard`, and Win32 `ctypes` `SendInput` / `GetAsyncKeyState`)
- **Python:** 3.8+

Install all dependencies with one command:

```bash
pip install opencv-python numpy mss pydirectinput keyboard
```

> **Tip:** Run Command Prompt or PowerShell **as Administrator** so global hotkeys (`F6`–`F9`) and simulated inputs register reliably while the Roblox window is in focus. Keep the game on your **primary monitor (`Monitor 1`)** unless specified otherwise.

---

## Project Breakdown & Usage

### 1. `MIKU MACRO_ABA/` — Anime Battle Arena (Hatsune Miku Rhythm QTE Macro)

Automates the random on-screen rhythm Quick Time Event circles for **Hatsune Miku** in Anime Battle Arena.

- **`ritmo_aleatorio1.py`** *(uses `numero1.png`)* — Automates **Skill `1`** QTE circles.
- **`ritmo_aleatorio.py`** *(uses `numero3.png`)* — Automates **Skill `3`** QTE circles.

#### How It Works
1. Captures the primary monitor in real time and isolates pure-white pixels (`B, G, R > 220`) to strip away the glowing cyan background around the digit.
2. Downscales the frame to half resolution for fast multi-scale OpenCV template matching (`cv2.matchTemplate`), locating up to 6 simultaneous QTE buttons on screen.
3. Checks 8 radial angles (`0°` to `315°`) around each detected circle at `RAIO_GATILHO_PCT = 0.085` (8.5% of screen height).
4. As soon as at least **5 out of 8** points detect the shrinking cyan ring, it presses key `1` or `3` via `pydirectinput` and records a `0.45s` per-circle cooldown (`COOLDOWN_MESMO_BOTAO`) so the same circle is not double-pressed.

#### How to Run
> **Important:** `cd` into `MIKU MACRO_ABA` before running so `cv2.imread` can find `numero1.png` and `numero3.png` in the current working directory.

```bash
cd "MIKU MACRO_ABA"
python ritmo_aleatorio1.py
```

In a second terminal (if automating both skills simultaneously):

```bash
cd "MIKU MACRO_ABA"
python ritmo_aleatorio.py
```

- **Hotkeys:** `F8` = Toggle ON / PAUSE *(starts active)* · `F9` = Exit.
- **Timing Calibration:** Originally tuned on a **1920x1080**, **180Hz** monitor at **~8ms ping**. If your FPS or latency causes presses to fire slightly early or late, edit `RAIO_GATILHO_PCT` (`0.085` default):
  - **Too early?** Lower slightly (e.g., `0.082`).
  - **Too late?** Raise slightly (e.g., `0.089`).

---

### 2. `ASTD/` — All Star Tower Defense (`AUTOPLAYCLIC.PY`)

An AFK helper macro for **All Star Tower Defense** that keeps Auto Battle active and handles the 20-gem retry/continue prompt automatically.

#### How It Works
Scans the primary monitor every `0.25s` (`INTERVALO_CHECAGEM`) using OpenCV color masks and contour detection (`cv2.findContours`) with two prioritized checks:

1. **20 Gems Confirm Popup (`achar_botao_confirm` — Priority 1):** Scans the center of the screen for the dark popup modal containing purple gem pixels, locates the green **Confirm** button contour, waits `DELAY_CONFIRM` (`5.0s` default), and clicks it.
2. **Auto Battle Red Dot (`achar_auto_battle_vermelho` — Priority 2):** Watches the bottom-left UI region for the red circular indicator next to white `"Auto Battle"` text pixels (meaning Auto Battle is currently off), waits `DELAY_AUTO_BATTLE` (`5.0s` default), and clicks it.

Clicks use a custom `clicar_roblox(x, y)` helper that performs a `1px` relative nudge (`moveRel(1, 0)`) before clicking so Roblox's UI reliably registers mouse hover.

#### How to Run

```bash
cd ASTD
python AUTOPLAYCLIC.PY
```

- **Hotkeys:** `F8` = Toggle ON / PAUSE *(starts active)* · `F9` = Exit.
- **Optional Constants (top of file):** `DELAY_AUTO_BATTLE` (`5.0s`), `DELAY_CONFIRM` (`5.0s`), `INTERVALO_CHECAGEM` (`0.25s`), and `SALVAR_DEBUG` (`False` — set `True` to save `debug_confirm.png` / `debug_autobattle.png`).

---

### 3. `STAND OUT/` — Stand Out (`QTE_STAND_OUT.py`)

A computer-vision QTE bot for **Stand Out** that detects highlighted yellow keyboard prompts on screen and presses the corresponding physical key scancode.

#### How It Works
1. Captures only the central screen Region of Interest (`ROI_FRAC = (0.20, 0.25, 0.80, 0.82)`).
2. Filters vivid **yellow** pixels in HSV color space (`YELLOW_LO` to `YELLOW_HI`) and extracts connected components to locate active QTE letters.
3. Normalizes each detected character mask to `32x32` and classifies it via Intersection-over-Union (IoU) against built-in and seed bitpacked hex templates for **`E, R, T, Q, W, F, S, A`** (plus any custom letters learned and saved to `qte_templates.json`).
4. Sends hardware keyboard scancodes using Windows `SendInput` (`ctypes.windll.user32.SendInput`) with a slight randomized delay/hold, and tracks recently pressed positions so keys aren't spammed while a prompt fades (with an automatic `--retry` timeout if it stays lit).

#### How to Run & CLI Modes

```bash
cd "STAND OUT"
python QTE_STAND_OUT.py
```

Additional CLI utilities built into `QTE_STAND_OUT.py`:
- **Test detection on a screenshot** *(saves an annotated `qte_teste_resultado.png`)*:
  ```bash
  python QTE_STAND_OUT.py --testar screenshot.png
  ```
- **Teach/learn a new letter live** *(saves the captured shape into `qte_templates.json`)*:
  ```bash
  python QTE_STAND_OUT.py --aprender F
  ```

#### CLI Options

| Flag | Default | Description |
| :--- | :---: | :--- |
| `--monitor` | `1` | Target monitor index (`1` = primary) |
| `--atraso` | `0.02` | Delay in seconds before pressing the key (with small random jitter) |
| `--confirmacoes` | `1` | Consecutive frames required to confirm a letter |
| `--confianca` | `0.55` | Minimum IoU match score (`0`–`1`) |
| `--margem` | `0.03` | Minimum score gap between top-1 and top-2 candidate letters |
| `--retry` | `0.8` | Re-presses the key if the same letter stays highlighted after `X` seconds |
| `--debug` | `False` | Saves uncertain letter crops to `qte_debug/` |

- **Hotkeys:** `F6` = Pause / Resume · `F7` = Exit *(note that this script uses `F6`/`F7` instead of `F8`/`F9`)*.

---

<details>
<summary>🇧🇷 Resumo em Português (PT-BR)</summary>

Este repositório público reúne **macros e bots de QTE (Quick Time Event) feitos 100% com Inteligência Artificial (Gemini)** por **Karpas**, publicados como projeto pessoal/portfólio em **código aberto (Open Source)**.

- **100% Seguro e Externo:** Todos os scripts funcionam apenas capturando a tela em tempo real (`mss` + `OpenCV` + `NumPy`) e simulando entradas de teclado/mouse (`pydirectinput` / `SendInput` do Windows). Não há injeção de DLL, leitura/escrita de memória nem arquivos compilados ou ofuscados.

### O que cada pasta faz
1. **`MIKU MACRO_ABA/` (`ritmo_aleatorio1.py` e `ritmo_aleatorio.py`):** Macro para os círculos de ritmo da **Hatsune Miku** no *Anime Battle Arena (ABA)*. Reconhece os números `1` e `3` na tela usando `numero1.png` / `numero3.png`, monitora 8 pontos ao redor de cada botão para detectar o anel ciano fechando e pressiona a tecla automaticamente. Atalhos: `F8` (Pausar/Retomar) e `F9` (Sair).
2. **`ASTD/` (`AUTOPLAYCLIC.PY`):** Macro para *All Star Tower Defense*. Procura na tela a bolinha vermelha do **Auto Battle** (canto inferior esquerdo) e o popup escuro de confirmação de **20 Gemas** (botão verde *Confirm*), aguardando o delay configurado antes de clicar automaticamente. Atalhos: `F8` (Pausar/Retomar) e `F9` (Sair).
3. **`STAND OUT/` (`QTE_STAND_OUT.py`):** Bot de QTE para *Stand Out*. Recorta a região central da tela, detecta a letra amarela destacada em HSV, compara o formato `32x32` com modelos de letras (`E, R, T, Q, W, F, S, A` e letras extras aprendidas em `qte_templates.json`) e envia a tecla via `SendInput` do Windows. Possui modos `--testar` (testar em print) e `--aprender` (ensinar nova letra). Atalhos: `F6` (Pausar/Retomar) e `F7` (Sair).

</details>

---

## Disclaimer & License

This repository is **Open Source** and provided as-is for educational, archival, and portfolio purposes. Feel free to inspect, fork, and modify the code however you like.
