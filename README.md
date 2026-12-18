# Roblox Vision Macros & QTE Bots

> **Made by Karpas & AI (Gemini, Claude)** — A public personal/portfolio archive of external Python Computer Vision macros and Quick Time Event (QTE) automation scripts for Roblox games.

- **100% AI-Made ("Vibe Coded"):** Every script in this repository was built entirely using Artificial Intelligence (Gemini; Claude rewrote the Miku macro v8 and the ASTD helper v2 and made the Kokushibo and Nanami macros) as a hobby and portfolio showcase.
- **100% External & Safe:** All bots operate strictly outside the game using real-time screen capture (`mss` + `OpenCV` + `NumPy`) and OS-level simulated input (`pydirectinput` / Win32 `SendInput`). They **never** inject DLLs, read or write game memory, or modify game files, and contain zero compiled or obfuscated binaries.
- **100% Open Source:** Every line of Python code is plain-text, readable, and open for anyone to inspect, study, fork, or customize.

---

## Repository Structure

```text
ROBLOX-GENERAL-MACRO-GAMES-OPEN-SOURCE/
├── ABA/                          # Anime Battle Arena (ABA) macros
│   ├── MIKU MACRO_ABA/
│   │   ├── miku_macro.py         # Miku rhythm QTE macro (keys 1 and 3, ping-aware)
│   │   ├── INICIAR_MIKU.bat      # Double-click launcher for miku_macro.py
│   │   ├── numero1.png           # Reference template for digit "1"
│   │   └── numero3.png           # Reference template for digit "3"
│   ├── KOKUSHIBO MACRO_ABA/
│   │   ├── kokushibo_macro.py    # Kokushibo moon QTE macro (right-click, ping-aware)
│   │   └── INICIAR_KOKUSHIBO.bat # Double-click launcher for kokushibo_macro.py
│   └── NANAMI MACRO_ABA/
│       ├── nanami_macro.py       # Nanami timing bar macro (left-click, ping-aware, beta)
│       └── INICIAR_NANAMI.bat    # Double-click launcher for nanami_macro.py
├── ASTD/
│   ├── AUTOPLAYCLIC.PY       # All Star Tower Defense — AFK helper (Auto Battle, gem limit, anti-idle, auto-reconnect)
│   └── INICIAR_ASTD.bat      # Double-click launcher for AUTOPLAYCLIC.PY
├── STAND OUT/
│   └── QTE_STAND_OUT.py      # Stand Out — Highlighted Letter QTE bot (with CLI & learning mode)
├── skills/roblox-vision-macros/  # How these macros were built (workflow + lessons), for AI agents and people
├── skills/hub-architecture-based-on-source/  # Skill based on source: how a big Lua script hub is organized
└── README.md
```

### Quick Overview

| Folder | Target Game | What It Does | Hotkeys |
| :--- | :--- | :--- | :--- |
| **`ABA/MIKU MACRO_ABA/`** | Anime Battle Arena (ABA) | Detects Miku QTE circles (`1` / `3`), predicts when the closing cyan ring touches the button and presses early enough for your ping | `F8` Pause/Resume · `F9` Exit · `F6`/`F7` Ping range |
| **`ABA/KOKUSHIBO MACRO_ABA/`** | Anime Battle Arena (ABA) | Detects Kokushibo's yellow moon QTE on the sides of the screen, right-clicks (`M2`) once per wave at the right moment for your ping and counts hits (the moons turn blue) | `F8` Pause/Resume · `F9` Exit · `F6`/`F7` Ping range |
| **`ABA/NANAMI MACRO_ABA/`** (beta) | Anime Battle Arena (ABA) | Finds Nanami's timing bar on the target at any angle and size, left-clicks when the black line reaches the red mark (earlier for your ping) and counts hits (the screen flashes black) | `F8` Pause/Resume · `F9` Exit · `F6`/`F7` Ping range |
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

> **Tip:** Run Command Prompt or PowerShell **as Administrator** so global hotkeys (`F6`–`F10`) and simulated inputs register reliably while the Roblox window is in focus. The Miku, Kokushibo and ASTD macros find the Roblox window on any monitor (fullscreen or windowed); Stand Out uses its `--monitor` option.

---

## Project Breakdown & Usage

### 1. `ABA/MIKU MACRO_ABA/` — Anime Battle Arena (Hatsune Miku Rhythm QTE Macro)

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
cd "ABA/MIKU MACRO_ABA"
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

### 2. `ABA/KOKUSHIBO MACRO_ABA/` — Anime Battle Arena (Kokushibo Moon QTE Macro)

Some of **Kokushibo**'s moves in Anime Battle Arena show yellow crescent moons on the sides of the screen. A right-click (`M2`) at the right moment turns them blue and adds an extra attack, and only the first right-click on each wave counts. **`kokushibo_macro.py`** makes that right-click for you.

#### How It Works
1. Finds the Roblox window (fullscreen or windowed, on any monitor) and captures only its left and right 30%, about 40 times per second.
2. Finds the moons by color (OpenCV HSV masks) and shape: a crescent fills about a quarter of its box, while the yellow training dummies are solid blocks. A wave needs at least 8 moons covering enough area, so the small yellow moons of the slash effects are ignored.
3. Right-clicks **once per wave**, at the best moment minus your ping: `PERFECT_DELAY_MS` (`310`) minus (middle of your ping range + 15 ms) after the moons appear, e.g. 270 ms with ping `0-50`. A click that comes too early ruins the wave, so the macro waits for the right moment instead of clicking at once.
4. Gives the 3rd Form's second wave its own click (new yellow moons while the first ones are still blue, or on top of them) and never clicks after the moons are gone, so `M2` never fires Blood Demon Art by accident.
5. Counts hits (the moons turned blue) and misses, and right-clicks only while Roblox is the active window and the mouse is inside it.

#### How to Run
Double-click **`INICIAR_KOKUSHIBO.bat`**, or:

```bash
cd "ABA/KOKUSHIBO MACRO_ABA"
python kokushibo_macro.py
```

It asks the same two questions as the Miku macro (mode and ping range) and remembers the ping range:
- **Play** right-clicks for you. Do not right-click the moons yourself: only the first click on a wave counts.
- **Observe** clicks nothing and logs the moons, your own right-clicks and the move keys (`1`-`4`) in `debug_kokushibo/`. Its summary suggests a `PERFECT_DELAY_MS` from your clicks that turned the moons blue, useful if a game update changes the timing.

Optional flags: `--mode play|observe`, `--ping 1-6` and `--seconds N` (stop automatically).

- **Hotkeys:** `F8` = Pause / Resume · `F9` = Exit (prints the hits and misses) · `F6` = Lower ping range · `F7` = Higher ping range (saved).
- **Timing (measured):** with ping `0-50`, right-clicks 190-349 ms after the moons appeared turned them blue; 147 ms was too early and 438 ms or more too late.
- **Tested in game:** 1920x1080, ping range `0-50`: 39 waves of moons with all four moves, 39 hits (100%).

---

### 3. `ABA/NANAMI MACRO_ABA/` — Anime Battle Arena (Nanami Timing Bar Macro, beta)

After one of **Nanami**'s moves, a white bar with ticks, a red mark and a sliding black line appears on the other player. Left-clicking when the black line reaches the red mark is the timing hit. **`nanami_macro.py`** makes that click for you.

#### How It Works
1. Captures the Roblox window and looks for small pure-red marks with white right next to them.
2. Finds the direction of the bright line through each mark, straightens a strip along it (`cv2.warpAffine`) and checks the bar's signature: regular white ticks about every 10% of its length and almost no red around. The bar is attached to the target, so it works at any angle, near or far; all sizes are shares of the bar's own length.
3. Follows the black line: it comes fast, then slows down into the red mark. The macro left-clicks when the share of the bar still to go is `0.02 + 0.12 × your ping lead` (0.025 with ping `0-50`), measured from real hits.
4. Counts hits (a hit flashes the screen black for a moment) and misses, and saves pictures of each click and of red marks it refused, with the reason, in `debug_bar/`.

#### How to Run
Double-click **`INICIAR_NANAMI.bat`**, or:

```bash
cd "ABA/NANAMI MACRO_ABA"
python nanami_macro.py
```

Same questions, hotkeys and options as the other ABA macros (`--mode play|observe`, `--ping 1-6`, `--seconds N`). Keep the bar on screen and the mouse inside the Roblox window.

- **Beta:** tested on recorded gameplay (all 8 real hits of the video got the click 2-7 frames before the hit), not yet in many live sessions. Very small bars (under ~100 px) may still be missed. If it fails, the summary and the pictures in `debug_bar/` show why.

---

### 4. `ASTD/` — All Star Tower Defense (`AUTOPLAYCLIC.PY`)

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

### 5. `STAND OUT/` — Stand Out (`QTE_STAND_OUT.py`)

A computer-vision QTE bot for **Stand Out** that detects highlighted yellow keyboard prompts on screen and presses the corresponding physical key scancode.

#### How It Works
1. Captures only the central screen Region of Interest (`ROI_FRAC = (0.20, 0.25, 0.80, 0.82)`).
2. Filters vivid **yellow** pixels in HSV color space (`YELLOW_LO` to `YELLOW_HI`) and extracts connected components to locate active QTE letters.
3. Normalizes each detected character mask to `32x32` and classifies it via Intersection-over-Union (IoU) against built-in and seed bitpacked hex templates for **`E, R, T, Q, W, F, S, A`** (plus any custom letters learned and saved to `qte_templates.json`).
4. Sends hardware keyboard scancodes using Windows `SendInput` (`ctypes.windll.user32.SendInput`), **only while Roblox is the active window** (never into Discord or the browser), with a slight randomized delay/hold, and tracks recently pressed positions so keys aren't spammed while a prompt fades (with an automatic `--retry` timeout if it stays lit).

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

Este repositório público reúne **macros e bots de QTE (Quick Time Event) feitos 100% com Inteligência Artificial (Gemini; o Claude refez o macro da Miku v8 e o ajudante do ASTD v2 e fez os macros do Kokushibo e do Nanami)** por **Karpas**, publicados como projeto pessoal/portfólio em **código aberto (Open Source)**.

- **Risco de banimento:** usar macros em jogos do Roblox pode violar os Termos de Uso e as regras de cada jogo, principalmente em PvP, e a conta pode ser banida. Use por sua conta e risco.
- **100% Seguro e Externo:** Todos os scripts funcionam apenas capturando a tela em tempo real (`mss` + `OpenCV` + `NumPy`) e simulando entradas de teclado/mouse (`pydirectinput` / `SendInput` do Windows). Não há injeção de DLL, leitura/escrita de memória nem arquivos compilados ou ofuscados.

### O que cada pasta faz
1. **`ABA/MIKU MACRO_ABA/` (`miku_macro.py`):** Macro para os círculos de ritmo da **Hatsune Miku** no *Anime Battle Arena (ABA)*, com as teclas `1` e `3` num programa só. Acha a janela do Roblox, reconhece os números usando `numero1.png` / `numero3.png`, mede o anel ciano fechando, calcula o momento em que ele encosta no botão e aperta **antes**, conforme a sua faixa de ping (escolhida ao abrir; o modo *Observe* não aperta nada e só grava um registro para calibrar). Funciona em qualquer resolução e só aperta com o Roblox em primeiro plano. Para abrir: dois cliques em `INICIAR_MIKU.bat`. Atalhos: `F8` (Pausar/Retomar), `F9` (Sair), `F6`/`F7` (faixa de ping menor/maior). Com ping acima de ~150 ms o anel é curto demais e alguns apertos saem atrasados.
2. **`ABA/KOKUSHIBO MACRO_ABA/` (`kokushibo_macro.py`):** Macro para as luas amarelas do **Kokushibo** no *Anime Battle Arena (ABA)*. Quando as luas aparecem nas laterais da tela, ele clica com o **botão direito (M2)** uma vez por leva, no momento certo, adiantado conforme a sua faixa de ping (com ping 0-50, 270 ms depois que as luas aparecem). Ignora os efeitos amarelos dos cortes, clica também na segunda leva de luas da 3ª Forma, nunca clica depois que as luas somem (para não soltar o Blood Demon Art sem querer) e conta os acertos (luas azuis) e os erros. Só clica com o Roblox em primeiro plano e o mouse dentro da janela. Para abrir: dois cliques em `INICIAR_KOKUSHIBO.bat`. Atalhos: `F8` (Pausar/Retomar), `F9` (Sair, com o placar), `F6`/`F7` (faixa de ping menor/maior). Testado no jogo: 39 acertos em 39 levas de luas.
3. **`ABA/NANAMI MACRO_ABA/` (`nanami_macro.py`, beta):** Macro para a barrinha de tempo do **Nanami** no *Anime Battle Arena (ABA)*. Acha a barra branca com risquinhos em cima do outro jogador (torta, perto ou longe), acompanha a linha preta e clica com o **botão esquerdo** quando ela encosta na marca vermelha, adiantado conforme a sua faixa de ping. Conta os acertos (a tela pisca preta) e guarda fotos para diagnóstico em `debug_bar/`. Para abrir: dois cliques em `INICIAR_NANAMI.bat`. Atalhos iguais aos outros macros do ABA. Ainda em teste: testado num vídeo do jogo (8 acertos em 8), falta mais teste ao vivo.
4. **`ASTD/` (`AUTOPLAYCLIC.PY`):** Ajudante de AFK para *All Star Tower Defense*. Religa o **Auto Battle** quando ele desliga (bolinha vermelha) e confirma o popup de **20 Gemas**, mas **no máximo 10 vezes por sessão** (200 gemas), para proteger as suas gemas. Só clica com o Roblox em primeiro plano, funciona em janela ou tela cheia em qualquer monitor, dá um toque leve no mouse depois de 10 minutos sem cliques para o Roblox não te expulsar por inatividade e pode **reconectar sozinho**: quando cair, coloque o mouse em cima do botão *Reconnect* e aperte `F10` uma vez para ensinar. Para abrir: dois cliques em `INICIAR_ASTD.bat`. Atalhos: `F8` (Pausar/Retomar), `F9` (Sair, com um resumo da sessão) e `F10` (ensinar o Reconnect).
5. **`STAND OUT/` (`QTE_STAND_OUT.py`):** Bot de QTE para *Stand Out*. Recorta a região central da tela, detecta a letra amarela destacada em HSV, compara o formato `32x32` com modelos de letras (`E, R, T, Q, W, F, S, A` e letras extras aprendidas em `qte_templates.json`) e envia a tecla via `SendInput` do Windows, só com o Roblox em primeiro plano (nunca digita no Discord ou no navegador). Possui modos `--testar` (testar em print) e `--aprender` (ensinar nova letra). Atalhos: `F6` (Pausar/Retomar) e `F7` (Sair).

</details>

---

## How These Macros Were Built (skill)

[`skills/roblox-vision-macros/SKILL.md`](skills/roblox-vision-macros/SKILL.md) (in Portuguese) describes the workflow behind these macros: measure the game with screenshots and videos first, observe mode, calibration from logs, replaying recorded sessions and videos through the code before asking for a new test, the detection rules that worked and the mistakes made along the way. It is written as a Claude Code skill, so an AI agent can follow it, but people can read it too. `exemplos/` has two replay scripts.


---

## Skill Based on Source (Lua hub architecture)

[`skills/hub-architecture-based-on-source/SKILL.md`](skills/hub-architecture-based-on-source/SKILL.md) (in Portuguese) is an engineering study of the source code of Aztup Hub, one of the biggest Roblox script hubs: how the files are organized, the build step that bundles many modules into one script, the boot order, Maid/Signal/Services, and the whole declarative UI library (tabs, sections, options, flags, callbacks, keybinds, saved configs, theme, unload). It also lists the bugs and risks found and how to apply the same design in your own legitimate projects (a game, a Studio plugin, a tool). The cheat logic and the protection/licensing parts are left out on purpose.
---

## Disclaimer & License

This repository is **Open Source** and provided as-is for educational, archival, and portfolio purposes. Feel free to inspect, fork, and modify the code however you like.

> **Ban risk:** Using macros or automation in Roblox games can break Roblox's Terms of Use and the rules of each game, especially in PvP. Accounts can be banned. Use at your own risk.
