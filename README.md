# Dota 2 Helper - The Ultimate Timers & Cooldown Tracker

**Repository:** [https://github.com/Lobotuerk/dota2-helper](https://github.com/Lobotuerk/dota2-helper)

A modern, lightweight in-game assistant for Dota 2. Combines real-time **Game State Integration (GSI)** with an unobtrusive, translucent, draggable **HUD overlay**, high-quality audio alerts, and automated tracking of critical game timings, big enemy ultimates, and items.

---

## Key Features

### 1. In-Game Floating HUD Overlay
- **Frameless & Translucent:** Beautiful dark HUD with glowing indicators (`rgba(16, 20, 27, 0.90)`).
- **Draggable & Lockable:** Drag it anywhere on your screen. Click the lock icon or press `Ctrl + L` to enable **click-through mode** so mouse clicks pass straight into Dota 2.
- **Show/Hide Hotkey:** Press `Home` (configurable) to instantly toggle overlay visibility.

### 2. Live Game State Integration (GSI)
- Automatically synchronizes with Dota 2 game time, game state (pre-game, in-game, paused), daytime cycle, and ward purchase timers.
- Built-in multi-threaded HTTP server (zero external web framework dependencies).

### 3. Phased Roshan & Aegis Tracker
- **Single-Click / Hotkey (`Insert`):** Mark Roshan as slain at the exact match clock time.
- **Phase 1: Aegis Active (0:00 - 5:00):** Visual golden countdown. Audio warning at 4:30 ("Aegis Expiring Soon").
- **Phase 2: Dead Phase (5:00 - 8:00):** Visual red progress bar displaying time remaining until the respawn window opens.
- **Phase 3: Respawn Window (8:00 - 11:00):** Flashing warning indicator showing Roshan can spawn at any second.
- **Phase 4: Guaranteed Respawn (11:00+):** Clear visual confirmation that Roshan has 100% respawned.
- **Team Chat Announcer (`F22` or "Chat" Button):** Automatically sends calculated death, aegis expiration, and respawn window times to team chat (e.g., `Rosh dead: 18:30 | Aegis exp: 23:30 | Rosh respawn: 26:30 - 29:30`).

### 4. Tormentor Tracking
- Independent tracking for **Radiant Tormentor** and **Dire Tormentor**.
- Respawns 10 minutes (600s) after kill, with a 1-minute audio reminder ahead of respawn.

### 5. Big Enemy Ultimates & BKB Tracking
- **Auto-Detection via GSI Draft:** Automatically detects the 5 enemy heroes from the match draft, with manual fallback via the Settings GUI.
- **Big Ultimates Dashboard:** One-click cooldown initiation for game-changing spells (Black Hole, Ravage, Chronosphere, Global Silence, Reverse Polarity, Doom, Chaotic Offering, etc.).
- **BKB (Black King Bar) Intelligence:** Automatically tracks activation duration (9s -> 8s -> 7s -> 6s) with a golden pulse, transitioning to the 90s cooldown timer.
- **Buyback Tracking:** 8-minute cooldown tracker for enemy buybacks.

### 6. Configurable Objective Timers
- Pre-configured with official Dota 2 objective timings and TTS voice cues:
  - **Lotus Pool:** Every 3 minutes (remind at :40 before spawn).
  - **Wisdom Rune:** Every 7 minutes (remind at 45s before spawn).
  - **Power Rune:** Every 2 minutes starting at 6:00 (remind at 15s before spawn).
  - **Bounty Rune:** Every 3 minutes.
  - **Camp Stacking:** Reminder at :43 of every minute.
  - **Neutral Item Tokens:** Tier 1 (7m), Tier 2 (17m), Tier 3 (27m), Tier 4 (37m), Tier 5 (60m).
- Customize alert lead times, audio files, or disable specific timers in the Settings GUI.

---

## Installation & Setup

### Requirements
- Python 3.8+ (supports Python 3.8 through 3.13+)
- Windows or Linux

### Install Dependencies
```bash
pip install -r requirements.txt
```

### Configure Dota 2 Game State Integration
1. Launch Dota 2 Helper and open **Settings** (`⚙` icon on the overlay, or run with `--settings`).
2. Navigate to the **Audio & GSI** tab and click **"Generate & Install GSI Config File"**.
3. Alternatively, copy `gamestate_integration_d2helper.cfg` (or the generated `gamestate_integration_dota2helper.cfg`) into your Dota 2 configuration folder:
   ```
   <Steam-Library>\steamapps\common\dota 2 beta\game\dota\cfg\gamestate_integration\
   ```

---

## Usage

### Launching
- **Windows:** Double-click `run.bat` or run:
  ```cmd
  python src\main.py
  ```
- **Linux:** Run:
  ```bash
  ./run.sh
  ```
- **Open Settings on startup:**
  ```bash
  python src/main.py --settings
  ```

### Default Keybinds
| Action | Default Hotkey | Configurable |
|---|---|---|
| Roshan Death / Reset | `Insert` | Yes |
| Announce Rosh Times in Chat | `F22` | Yes |
| Radiant Tormentor Kill | `F13` | Yes |
| Dire Tormentor Kill | `F14` | Yes |
| Toggle Mute Sounds | `M` | Yes |
| Show / Hide Overlay | `Home` | Yes |
| Lock Overlay (Click-Through) | `Ctrl + L` | Yes |

---

## Architecture & Code Structure

```
Dota2Helper/
├── src/
│   ├── main.py            # Master coordinator and Qt event loop
│   ├── overlay.py         # Frameless in-game HUD overlay widget
│   ├── settings_ui.py     # Settings and configuration GUI
│   ├── timer_engine.py    # Math engine for intervals, Roshan, and cooldowns
│   ├── gsi_server.py      # Threaded GSI HTTP receiver
│   ├── hero_database.py   # Dota 2 heroes and ability cooldown database
│   ├── audio_manager.py   # Sound alert player (pygame.mixer)
│   └── config_manager.py  # JSON configuration manager
├── data/
│   └── heroes.json        # Database of 40+ heroes, ultimates, cooldowns, and items
├── audio/                 # Text-to-speech audio alerts for objectives
├── tests/                 # Automated test suite (9 unit & integration tests)
├── requirements.txt       # Python dependencies
├── run.bat                # Windows launcher script
└── run.sh                 # Linux launcher script
```

---

## Running Automated Tests

Run the full pytest suite:
```bash
python3 -m pytest tests/
```

All 9 unit and integration tests verify:
- Threaded GSI HTTP server lifecycle & payload parsing.
- Real-time interval math and alert lead times.
- Multi-phase Roshan (Aegis -> Dead -> Spawn Window -> Respawn).
- Tormentor and BKB tier reduction mechanics.
- Hero database lookups and ability cooldown calculations.
- End-to-end integration and signal pipelines.
