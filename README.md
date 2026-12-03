# ABA-MIKU-MACRO
Anime Battle Arena QTE Bot MADE BY ~~~KARPAS~~~ * GEMINI *
An external Quick Time Event (QTE) rhythm macro for **Hatsune Miku** in **Anime Battle Arena (ABA)**.

- **100% AI-Made:** Entirely "vibe coded" and built by Artificial Intelligence.
- **100% Safe:** Operates strictly outside the game using standard screen capture (`mss` + OpenCV) and simulated keyboard presses (`pydirectinput`). It **never** injects DLLs, reads/writes game memory, or modifies game files, and contains zero compiled/obfuscated binaries.
- **100% Open Source:** Every line of Python code is readable, lightweight, and open for anyone to inspect or customize.

---

## How It Works

The script captures your primary monitor in real time, locates the on-screen QTE button numbers (`1` or `3`) using template matching, and watches 8 points around each circle for the shrinking cyan ring. As soon as the ring reaches the target radius, the macro presses the corresponding skill key (`1` or `3`) automatically.

### Included Files

| File | Description |
| :--- | :--- |
| `ritmo_aleatorio1.py` | Macro script for **Skill `1`** (uses `numero1.png`) |
| `ritmo_aleatorio.py` | Macro script for **Skill `3`** (uses `numero3.png`) |
| `numero1.png` / `numero3.png` | Reference templates required in the same folder as the scripts |

---

## Requirements

- **Windows** OS
- **Python 3.8+**

Install the required Python packages:

```bash
pip install opencv-python numpy mss pydirectinput keyboard
```

---

## How to Use

1. Clone or download this repository and keep the `.png` template images in the **same folder** as the `.py` scripts.
2. Open **Command Prompt** or **PowerShell as Administrator** *(recommended so global hotkeys and `pydirectinput` register properly in-game)*.
3. Navigate to the project folder and run the macro you want to use:

   - **For Key `1`:**
     ```bash
     python ritmo_aleatorio1.py
     ```
   - **For Key `3`:**
     ```bash
     python ritmo_aleatorio.py
     ```
   *(Tip: You can run both scripts at the same time in two separate terminal windows to automate both skills simultaneously.)*

4. Enter the game on your **primary monitor** (`Monitor 1`). The macro automatically scales its detection and trigger radius to your screen height.

---

## Controls

| Hotkey | Action |
| :---: | :--- |
| **`F8`** | **Toggle ON / PAUSE** *(starts enabled by default)* |
| **`F9`** | **Exit** and close the macro |

---

## Timing Adjustment (Optional)

If your FPS or latency causes the macro to press slightly too early or too late, open the `.py` file in any text editor and tweak `RAIO_GATILHO_PCT` (default `0.085`):

- **Pressing too early?** Decrease it slightly (e.g., `0.082`).
- **Pressing too late?** Increase it slightly (e.g., `0.089`).

---

## License

This project is **Open Source** — feel free to inspect, fork, and modify it however you like.

if for some reason its doesnt work for you, i play at 8 ping and 180 hz monitor with 1920x1080 resolution, maybe you need to adjust the timing settings
