# Roblox Vision Macros & QTE Bots

> **Made by Karpas & AI (Gemini, Claude)** — A public personal/portfolio archive of external Python Computer Vision macros and Quick Time Event (QTE) automation scripts for Roblox games.

- **100% AI-Made ("Vibe Coded"):** Every script in this repository was built entirely using Artificial Intelligence (Gemini; the Miku macro v8 was rewritten with Claude) as a hobby and portfolio showcase.
- **100% External & Safe:** All bots operate strictly outside the game using real-time screen capture (`mss` + `OpenCV` + `NumPy`) and OS-level simulated input (`pydirectinput` / Win32 `SendInput`). They **never** inject DLLs, read or write game memory, or modify game files, and contain zero compiled or obfuscated binaries.
- **100% Open Source:** Every line of Python code is plain-text, readable, and open for anyone to inspect, study, fork, or customize.

---

## Repository Structure

```text
ROBLOX-GENERAL-MACRO-GAMES-OPEN-SOURCE/
├── MIKU MACRO_ABA/
│   ├── miku_macro.py         # Anime Battle Arena (ABA) — Miku rhythm QTE macro (keys 1 and 3, ping-aware)
│   ├── INICIAR_MIKU.bat      # Double-click launcher for miku_macro.py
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
| **`MIKU MACRO_ABA/`** | Anime Battle Arena (ABA) | Detects Miku QTE circles (`1` / `3`), predicts when the closing cyan ring touches the button and presses early enough for your ping | `F8` Pause/Resume · `F9` Exit · `F6`/`F7` Ping range |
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

Automates the on-screen rhythm Quick Time Event circles of **Hatsune Miku** in Anime Battle Arena. One program, **`miku_macro.py`**, handles both keys **`1`** and **`3`**.

#### How It Works
1. Finds the Roblox window (fullscreen or windowed, on any monitor; falls back to the primary monitor) and captures it in real time.
2. Locates the `1` and `3` buttons with OpenCV template matching (`numero1.png` / `numero3.png`) on a pure-white pixel mask. The button size is detected on the first rhythm move and saved, so it works on any resolution.
3. On every screenshot, measures the radius of the closing cyan ring with 32 rays around the button, then fits a line through radius over time to predict the exact moment the ring touches the button.
4. Presses the key **earlier than that moment, based on your ping**: `lead = middle of your ping range + 15 ms`. Roblox shows ping as a round trip, so with high ping a press that looks on time on your screen reaches the game late.
5. Key presses run on their own thread with ~1 ms precision, hold the key ~35 ms (so a 60 FPS game still sees it) and are only sent while Roblox is the active window (never into Discord or the browser).

#### How to Run
Double-click **`INICIAR_MIKU.bat`**, or:

```bash
cd "MIKU MACRO_ABA"
python miku_macro.py
```

The program asks two questions and remembers your ping range for next time:
- **Mode:** `1` Play (presses the keys) or `2` Observe only (presses nothing and saves a log in `debug_miku/` for calibration, including when you press `1` or `3` yourself).
- **Ping range:** `0-50`, `50-100`, `100-150`, `150-200`, `200-250` or `250-300 ms` (use the last one for higher ping). To see your ping in Roblox: Esc > Settings > Performance Stats = On (or press `Shift+F3`).

Optional flags: `--mode play|observe`, `--ping 1-6` and `--seconds N` (stop automatically).

- **Hotkeys:** `F8` = Pause / Resume · `F9` = Exit · `F6` = Lower ping range · `F7` = Higher ping range (saved).
- **High ping:** Miku's rings are visible for only about 0.3 s, so the macro can rarely press more than ~150 ms early. The ranges above that show a warning: some presses will be late.
- **Tuning:** if presses land too early, pick the lower ping range (`F6`); too late, the higher one (`F7`). Advanced: `PING_FACTOR` (`1.0`) and `BASE_LEAD_MS` (`15`) at the top of `miku_macro.py`.
- **Tested in game:** 1920x1080, ~36 ms ping (range `0-50`): 172 presses in 5 minutes, 171 of them timed by the ring prediction.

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

Este repositório público reúne **macros e bots de QTE (Quick Time Event) feitos 100% com Inteligência Artificial (Gemini; o macro da Miku v8 foi refeito com o Claude)** por **Karpas**, publicados como projeto pessoal/portfólio em **código aberto (Open Source)**.

- **Risco de banimento:** usar macros em jogos do Roblox pode violar os Termos de Uso e as regras de cada jogo, principalmente em PvP, e a conta pode ser banida. Use por sua conta e risco.
- **100% Seguro e Externo:** Todos os scripts funcionam apenas capturando a tela em tempo real (`mss` + `OpenCV` + `NumPy`) e simulando entradas de teclado/mouse (`pydirectinput` / `SendInput` do Windows). Não há injeção de DLL, leitura/escrita de memória nem arquivos compilados ou ofuscados.

### O que cada pasta faz
1. **`MIKU MACRO_ABA/` (`miku_macro.py`):** Macro para os círculos de ritmo da **Hatsune Miku** no *Anime Battle Arena (ABA)*, com as teclas `1` e `3` num programa só. Acha a janela do Roblox, reconhece os números usando `numero1.png` / `numero3.png`, mede o anel ciano fechando, calcula o momento em que ele encosta no botão e aperta **antes**, conforme a sua faixa de ping (escolhida ao abrir; o modo *Observe* não aperta nada e só grava um registro para calibrar). Funciona em qualquer resolução e só aperta com o Roblox em primeiro plano. Para abrir: dois cliques em `INICIAR_MIKU.bat`. Atalhos: `F8` (Pausar/Retomar), `F9` (Sair), `F6`/`F7` (faixa de ping menor/maior). Com ping acima de ~150 ms o anel é curto demais e alguns apertos saem atrasados.
2. **`ASTD/` (`AUTOPLAYCLIC.PY`):** Macro para *All Star Tower Defense*. Procura na tela a bolinha vermelha do **Auto Battle** (canto inferior esquerdo) e o popup escuro de confirmação de **20 Gemas** (botão verde *Confirm*), aguardando o delay configurado antes de clicar automaticamente. Atalhos: `F8` (Pausar/Retomar) e `F9` (Sair).
3. **`STAND OUT/` (`QTE_STAND_OUT.py`):** Bot de QTE para *Stand Out*. Recorta a região central da tela, detecta a letra amarela destacada em HSV, compara o formato `32x32` com modelos de letras (`E, R, T, Q, W, F, S, A` e letras extras aprendidas em `qte_templates.json`) e envia a tecla via `SendInput` do Windows. Possui modos `--testar` (testar em print) e `--aprender` (ensinar nova letra). Atalhos: `F6` (Pausar/Retomar) e `F7` (Sair).

</details>

---

## Disclaimer & License

This repository is **Open Source** and provided as-is for educational, archival, and portfolio purposes. Feel free to inspect, fork, and modify the code however you like.

> **Ban risk:** Using macros or automation in Roblox games can break Roblox's Terms of Use and the rules of each game, especially in PvP. Accounts can be banned. Use at your own risk.
