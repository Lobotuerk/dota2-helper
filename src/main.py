"""
Main Entry Point for Dota 2 Helper.
Orchestrates GSI Server, Timer Engine, Overlay HUD, Settings GUI, Audio, and Global Hotkeys.
"""

import os
import sys

# Ensure project root is in sys.path regardless of execution method
_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)
import argparse
import logging
import os
import sys
from time import sleep

from PyQt5 import QtCore, QtWidgets
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QApplication, QSystemTrayIcon, QMenu, QAction

from src.config_manager import ConfigManager
from src.hero_database import HeroDatabase
from src.audio_manager import AudioManager
from src.timer_engine import TimerEngine
from src.gsi_server import GSIServer
from src.overlay import OverlayWindow
from src.settings_ui import SettingsWindow
from src.deward_advisor import DewardAdvisor

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("Dota2Helper.Main")


class Dota2HelperApp:
    """Master application coordinator."""

    def __init__(self, show_settings_on_start: bool = False):
        self.app = QApplication.instance()
        if self.app is None:
            self.app = QApplication(sys.argv)
        if hasattr(self.app, "setQuitOnLastWindowClosed"):
            self.app.setQuitOnLastWindowClosed(False)

        # 1. Initialize core systems
        self.cfg_mgr = ConfigManager()
        self.config = self.cfg_mgr.config
        self.hero_db = HeroDatabase()
        self.audio = AudioManager(
            volume_percent=self.config.volume_percent,
            muted=self.config.muted
        )
        self.engine = TimerEngine(self.config)
        self.deward_advisor = DewardAdvisor()

        # 2. Initialize UI
        self.overlay = OverlayWindow(self.cfg_mgr, self.engine, self.hero_db)
        self.settings_win = SettingsWindow(self.cfg_mgr, self.hero_db, self.audio)

        # 3. Initialize GSI Server
        self.gsi_server = GSIServer(
            host=self.config.gsi_host,
            port=self.config.gsi_port
        )

        # 4. Wire signals
        self._wire_signals()

        # 5. Setup Hotkeys
        self._setup_hotkeys()

        # 6. Setup Tray Icon
        self._setup_tray()

        # 7. Start services and display
        self.gsi_server.start()
        if self.config.overlay_visible:
            self.overlay.show()

        if show_settings_on_start:
            self.settings_win.show()

    def _wire_signals(self) -> None:
        # GSI Server -> Timer Engine & Overlay
        self.gsi_server.signals.clock_time_updated.connect(self._on_clock_time_updated)
        self.gsi_server.signals.game_state_changed.connect(self._on_game_state_changed)
        self.gsi_server.signals.enemy_heroes_detected.connect(self._on_enemy_heroes_detected)
        self.gsi_server.signals.data_received.connect(self._on_gsi_data_received)

        # Timer Engine -> Audio Alerts
        self.engine.signals.audio_alert.connect(self._on_audio_alert)

        # Overlay requests
        self.overlay.open_settings_requested.connect(self.show_settings)
        self.overlay.chat_announcement_requested.connect(self.send_chat_message)

        # Settings Window updates
        self.settings_win.config_changed.connect(self._on_config_changed)
        self.settings_win.enemy_heroes_updated.connect(self.overlay.update_enemy_heroes)

    def _setup_hotkeys(self) -> None:
        """Register global hotkeys via keyboard module if available."""
        try:
            import keyboard

            # Clear any previously registered hotkeys
            keyboard.unhook_all()

            if self.config.hotkey_rosh:
                keyboard.add_hotkey(self.config.hotkey_rosh, lambda: QtCore.QMetaObject.invokeMethod(
                    self.overlay, "show", QtCore.Qt.QueuedConnection
                ) or self.engine.trigger_roshan_death())

            if self.config.hotkey_radiant_torm:
                keyboard.add_hotkey(self.config.hotkey_radiant_torm, lambda: self.engine.trigger_tormentor_death("radiant"))

            if self.config.hotkey_dire_torm:
                keyboard.add_hotkey(self.config.hotkey_dire_torm, lambda: self.engine.trigger_tormentor_death("dire"))

            if self.config.hotkey_mute:
                keyboard.add_hotkey(self.config.hotkey_mute, self._toggle_mute)

            if self.config.hotkey_show_hide:
                keyboard.add_hotkey(self.config.hotkey_show_hide, self._toggle_overlay_visibility)

            if self.config.hotkey_chat_announce:
                keyboard.add_hotkey(self.config.hotkey_chat_announce, lambda: self.send_chat_message(
                    self.engine.format_roshan_chat_announcement()
                ))

            if self.config.hotkey_lock_overlay:
                keyboard.add_hotkey(self.config.hotkey_lock_overlay, self.overlay.toggle_click_through)

            logger.info("Global hotkeys successfully registered.")
        except Exception as e:
            logger.warning(f"Could not hook global hotkeys (requires permissions or running without root): {e}")

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return

        self.tray = QSystemTrayIcon(self.overlay)
        # Use default application icon
        self.tray.setIcon(self.app.style().standardIcon(QtWidgets.QStyle.SP_ComputerIcon))
        self.tray.setToolTip("Dota 2 Helper")

        menu = QMenu()
        act_toggle = menu.addAction("Toggle Overlay")
        act_toggle.triggered.connect(self._toggle_overlay_visibility)

        act_settings = menu.addAction("Settings...")
        act_settings.triggered.connect(self.show_settings)

        menu.addSeparator()
        act_quit = menu.addAction("Exit Dota 2 Helper")
        act_quit.triggered.connect(self.quit)

        self.tray.setContextMenu(menu)
        self.tray.show()

    def _on_gsi_data_received(self, data: dict) -> None:
        try:
            advice = self.deward_advisor.evaluate_gsi_payload(data)
            self.overlay.update_deward_advice(advice)
        except Exception as e:
            logger.debug(f"Error processing deward advice: {e}")

    def _on_clock_time_updated(self, clock_time: int, daytime: bool, nightstalker: bool) -> None:
        self.overlay.set_gsi_status(True)
        self.overlay.update_clock_time(clock_time)
        self.engine.process_clock_time(clock_time)

    def _on_game_state_changed(self, state: str, paused: bool) -> None:
        self.engine.on_game_state_changed(state, paused)

    def _on_enemy_heroes_detected(self, enemies: list) -> None:
        if enemies and len(enemies) == 5:
            logger.info(f"Auto-detected enemy draft from GSI: {enemies}")
            self.overlay.update_enemy_heroes(enemies)

    def _on_audio_alert(self, name: str, audio_file: str, visual_alert: bool) -> None:
        if audio_file:
            self.audio.play(audio_file)

    def _on_config_changed(self, new_config) -> None:
        self.config = new_config
        self.engine.update_config(new_config)
        self.audio.set_volume(new_config.volume_percent)
        self.audio.set_muted(new_config.muted)
        self._setup_hotkeys()

    def _toggle_mute(self) -> None:
        muted = self.audio.toggle_muted()
        self.config.muted = muted
        self.cfg_mgr.save()
        self.overlay.btn_mute.setText("🔇" if muted else "🔊")

    def _toggle_overlay_visibility(self) -> None:
        if self.overlay.isVisible():
            self.overlay.hide()
            self.config.overlay_visible = False
        else:
            self.overlay.show()
            self.config.overlay_visible = True
        self.cfg_mgr.save()

    def show_settings(self) -> None:
        self.settings_win.show()
        self.settings_win.raise_()
        self.settings_win.activateWindow()

    def send_chat_message(self, message: str) -> None:
        """Type message into Dota 2 team chat."""
        try:
            import keyboard
            keyboard.press_and_release("enter")
            sleep(0.08)
            keyboard.write(f" {message}")
            sleep(0.08)
            keyboard.press_and_release("enter")
            logger.info(f"Sent chat message: {message}")
        except Exception as e:
            logger.warning(f"Could not send chat message via keyboard: {e}")

    def quit(self) -> None:
        """Clean shutdown."""
        logger.info("Exiting Dota 2 Helper...")
        self.gsi_server.stop()
        try:
            import keyboard
            keyboard.unhook_all()
        except Exception:
            pass
        self.app.quit()

    def run(self) -> int:
        return self.app.exec_()


def main():
    parser = argparse.ArgumentParser(description="Dota 2 Helper - Timers and Cooldown Overlay")
    parser.add_argument("--settings", action="store_true", help="Open Settings window on startup")
    parser.add_argument("--port", type=int, default=None, help="Override GSI listening port")
    args = parser.parse_args()

    helper = Dota2HelperApp(show_settings_on_start=args.settings)
    if args.port:
        helper.config.gsi_port = args.port
        helper.gsi_server.port = args.port

    sys.exit(helper.run())


if __name__ == "__main__":
    main()
