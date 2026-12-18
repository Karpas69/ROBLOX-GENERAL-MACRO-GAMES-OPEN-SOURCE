# Roblox Vision Macros & QTE Bots

> **Made by Karpas & AI (Gemini, Claude)** — A public personal/portfolio archive of external Python Computer Vision macros and Quick Time Event (QTE) automation scripts for Roblox games.

- **100% AI-Made ("Vibe Coded"):** Every script in this repository was built entirely using Artificial Intelligence (Gemini; the Miku macro v8 and the ASTD helper v2 were rewritten with Claude) as a hobby and portfolio showcase.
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
│   ├── AUTOPLAYCLIC.PY       # All Star Tower Defense — AFK helper (Auto Battle, gem limit, anti-idle, auto-reconnect)
│   └── INICIAR_ASTD.bat      # Double-click launcher for AUTOPLAYCLIC.PY
├── STAND OUT/
│   └── QTE_STAND_OUT.py      # Stand Out — Highlighted Letter QTE bot (with CLI & learning mode)
└── README.md
```

### Quick Overview

| Folder | Target Game | What It Does | Hotkeys |
| :--- | :--- | :--- | :--- |
| **`MIKU MACRO_ABA/`** | Anime Battle Arena (ABA) | Detects Miku QTE circles (`1` / `3`), predicts when the closing cyan ring touches the button and presses early enough for your ping | `F8` Pause/Resume · `F9` Exit · `F6`/`F7` Ping range |
| **`ASTD/`** | All Star Tower Defense | Turns `Auto Battle` back on, confirms the `20 Gems` continue popup (with a per-session limit), anti-idle nudge and optional auto-reconnect | `F8` Pause/Resume · `F9` Exit · `F10` Teach Reconnect |
| **`STAND OUT/`** | Stand Out | Detects yellow highlighted QTE letters (`E, R, T, Q, W, F, S, A`, etc.) and presses the matching key | `F6` Pause/Resume · `F7` Exit |

---

## Requirements & Installation

- **OS:** Windows (required by `pydirectinput`, `keyboard`, and Win32 `ctypes` `SendInput` / `GetAsyncKeyState`)
- **Python:** 3.8+

Install all dependencies with one command:

```bash
pip install opencv-python numpy mss pydirectinput keyboard
```

> **Tip:** Run Command Prompt or PowerShell **as Administrator** so global hotkeys (`F6`–`F10`) and simulated inputs register reliably while the Roblox window is in focus. The Miku and ASTD macros find the Roblox window on any monitor (fullscreen or windowed); Stand Out uses its `--monitor` option.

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

An AFK helper for **All Star Tower Defense**: keeps Auto Battle on, handles the 20-gem continue popup with a spending limit, keeps Roblox from kicking you for being idle and can reconnect by itself.

#### How It Works
Every `0.25s` (`CHECK_INTERVAL`) it captures the Roblox window and checks, in this order:

1. **Auto-reconnect (optional):** after you teach it the Reconnect button once (`F10`), OpenCV template matching (`cv2.matchTemplate`) finds Roblox's disconnect screen and clicks **Reconnect** after `DELAY_RECONNECT` (`5s`), at most `MAX_RECONNECTS` (`5`) times per session.
2. **20 Gems Confirm Popup:** finds the dark popup with purple gem pixels, waits `DELAY_CONFIRM` (`5s`) and clicks the green **Confirm** button (color masks + `cv2.findContours`). **Gem protection:** at most `MAX_GEM_CONFIRMS` (`10` = 200 gems) per session; after that it stops confirming and warns you.
3. **Auto Battle Red Dot:** watches the bottom-left UI for the red dot next to the white `"Auto Battle"` text (Auto Battle is off), waits `DELAY_AUTO_BATTLE` (`5s`) and clicks it.
4. **Anti-idle:** Roblox kicks players after 20 minutes without mouse or keyboard input. When nothing was clicked for `ANTI_IDLE_MINUTES` (`10`), it sends a tiny 1-pixel mouse nudge (set `ANTI_IDLE_KEY = "space"` if you still get kicked).

It clicks **only while Roblox is the active window** and works fullscreen or windowed on any monitor and resolution (all positions are shares of the Roblox window). Clicks take the same steps as v1: a real mouse move to the button (Windows `SendInput`, now over all monitors), a 1-pixel move so Roblox registers the hover, then the click.

#### How to Run
Double-click **`INICIAR_ASTD.bat`**, or:

```bash
cd ASTD
python AUTOPLAYCLIC.PY
```

- **Hotkeys:** `F8` = Pause / Resume · `F9` = Exit (prints a session summary: Auto Battle clicks, gems spent, nudges, reconnects) · `F10` = Teach the Reconnect button.
- **Teach auto-reconnect (once):** when Roblox shows the disconnect screen, put the mouse over **Reconnect** and press `F10`. The button picture is saved in `astd_reconnect_button.png` (only on your PC). After a reconnect the game may put you back in the lobby: start a stage again.
- **Options:** `--max-confirms N` (gem popups per session, `0` = never), `--no-anti-idle`, `--forget-reconnect` (delete the saved button) and `--seconds N` (stop automatically).
- **Other settings (top of file):** `DELAY_AUTO_BATTLE`, `DELAY_CONFIRM`, `CHECK_INTERVAL`, `ANTI_IDLE_MINUTES`, `ANTI_IDLE_KEY`, `MAX_RECONNECTS` and `SAVE_DEBUG` (`False`; set `True` to save a `debug_*.png` picture of each click).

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

Este repositório público reúne **macros e bots de QTE (Quick Time Event) feitos 100% com Inteligência Artificial (Gemini; o macro da Miku v8 e o ajudante do ASTD v2 foram refeitos com o Claude)** por **Karpas**, publicados como projeto pessoal/portfólio em **código aberto (Open Source)**.

- **Risco de banimento:** usar macros em jogos do Roblox pode violar os Termos de Uso e as regras de cada jogo, principalmente em PvP, e a conta pode ser banida. Use por sua conta e risco.
- **100% Seguro e Externo:** Todos os scripts funcionam apenas capturando a tela em tempo real (`mss` + `OpenCV` + `NumPy`) e simulando entradas de teclado/mouse (`pydirectinput` / `SendInput` do Windows). Não há injeção de DLL, leitura/escrita de memória nem arquivos compilados ou ofuscados.

### O que cada pasta faz
1. **`MIKU MACRO_ABA/` (`miku_macro.py`):** Macro para os círculos de ritmo da **Hatsune Miku** no *Anime Battle Arena (ABA)*, com as teclas `1` e `3` num programa só. Acha a janela do Roblox, reconhece os números usando `numero1.png` / `numero3.png`, mede o anel ciano fechando, calcula o momento em que ele encosta no botão e aperta **antes**, conforme a sua faixa de ping (escolhida ao abrir; o modo *Observe* não aperta nada e só grava um registro para calibrar). Funciona em qualquer resolução e só aperta com o Roblox em primeiro plano. Para abrir: dois cliques em `INICIAR_MIKU.bat`. Atalhos: `F8` (Pausar/Retomar), `F9` (Sair), `F6`/`F7` (faixa de ping menor/maior). Com ping acima de ~150 ms o anel é curto demais e alguns apertos saem atrasados.
2. **`ASTD/` (`AUTOPLAYCLIC.PY`):** Ajudante de AFK para *All Star Tower Defense*. Religa o **Auto Battle** quando ele desliga (bolinha vermelha) e confirma o popup de **20 Gemas**, mas **no máximo 10 vezes por sessão** (200 gemas), para proteger as suas gemas. Só clica com o Roblox em primeiro plano, funciona em janela ou tela cheia em qualquer monitor, dá um toque leve no mouse depois de 10 minutos sem cliques para o Roblox não te expulsar por inatividade e pode **reconectar sozinho**: quando cair, coloque o mouse em cima do botão *Reconnect* e aperte `F10` uma vez para ensinar. Para abrir: dois cliques em `INICIAR_ASTD.bat`. Atalhos: `F8` (Pausar/Retomar), `F9` (Sair, com um resumo da sessão) e `F10` (ensinar o Reconnect).
3. **`STAND OUT/` (`QTE_STAND_OUT.py`):** Bot de QTE para *Stand Out*. Recorta a região central da tela, detecta a letra amarela destacada em HSV, compara o formato `32x32` com modelos de letras (`E, R, T, Q, W, F, S, A` e letras extras aprendidas em `qte_templates.json`) e envia a tecla via `SendInput` do Windows. Possui modos `--testar` (testar em print) e `--aprender` (ensinar nova letra). Atalhos: `F6` (Pausar/Retomar) e `F7` (Sair).

</details>

---

## Disclaimer & License

This repository is **Open Source** and provided as-is for educational, archival, and portfolio purposes. Feel free to inspect, fork, and modify the code however you like.

> **Ban risk:** Using macros or automation in Roblox games can break Roblox's Terms of Use and the rules of each game, especially in PvP. Accounts can be banned. Use at your own risk.
