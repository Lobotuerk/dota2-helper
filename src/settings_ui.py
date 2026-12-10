"""
Settings & Configuration Window for Dota 2 Helper.
Allows full customization of Timers, Enemy Hero Draft, Hotkeys, Audio, and GSI Config.
"""

import logging
import os
from typing import List, Dict, Any, Optional

from PyQt5 import QtCore, QtWidgets
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QWidget, QMainWindow, QTabWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QLabel, QPushButton, QCheckBox, QSlider,
    QComboBox, QSpinBox, QTableWidget, QTableWidgetItem,
    QHeaderView, QGroupBox, QMessageBox, QLineEdit
)

from src.config_manager import AppConfig, ConfigManager, TimerConfig, get_default_timers
from src.hero_database import HeroDatabase
from src.audio_manager import AudioManager

logger = logging.getLogger("Dota2Helper.SettingsUI")


class SettingsWindow(QMainWindow):
    """Configuration GUI for Dota 2 Helper."""

    config_changed = pyqtSignal(AppConfig)
    enemy_heroes_updated = pyqtSignal(list)

    def __init__(
        self,
        config_manager: ConfigManager,
        hero_db: HeroDatabase,
        audio_manager: AudioManager
    ):
        super().__init__()
        self.cfg_mgr = config_manager
        self.config = config_manager.config
        self.hero_db = hero_db
        self.audio = audio_manager

        self.setWindowTitle("Dota 2 Helper - Settings & Timers")
        self.resize(750, 560)
        self._apply_stylesheet()
        self._build_ui()

    def _apply_stylesheet(self) -> None:
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background-color: #0f141c;
                color: #e2e8f0;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
            QTabWidget::pane {
                border: 1px solid #1e293b;
                background: #131a24;
                border-radius: 6px;
                top: -1px;
            }
            QTabBar::tab {
                background: #0f141c;
                color: #94a3b8;
                padding: 8px 16px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                margin-right: 2px;
                font-weight: bold;
            }
            QTabBar::tab:selected {
                background: #131a24;
                color: #38bdf8;
                border-bottom: 2px solid #38bdf8;
            }
            QGroupBox {
                border: 1px solid #1e293b;
                border-radius: 6px;
                margin-top: 10px;
                padding-top: 10px;
                font-weight: bold;
                color: #94a3b8;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 0 5px;
                color: #38bdf8;
            }
            QPushButton {
                background-color: #1e293b;
                color: #f1f5f9;
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 6px 14px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #334155;
                border-color: #38bdf8;
            }
            QPushButton#PrimaryBtn {
                background-color: #0284c7;
                border-color: #38bdf8;
            }
            QPushButton#PrimaryBtn:hover {
                background-color: #0369a1;
            }
            QComboBox, QSpinBox, QLineEdit {
                background-color: #1a222f;
                color: #f8fafc;
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 4px 8px;
            }
            QTableWidget {
                background-color: #131a24;
                border: 1px solid #1e293b;
                gridline-color: #1e293b;
                color: #f1f5f9;
            }
            QHeaderView::section {
                background-color: #1e293b;
                color: #94a3b8;
                padding: 4px;
                border: none;
                font-weight: bold;
            }
        """)

    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)

        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._build_timers_tab(), "⏱ Objective Timers")
        self.tabs.addTab(self._build_draft_tab(), "⚔ Enemy Draft / Spells")
        self.tabs.addTab(self._build_hotkeys_tab(), "⌨ Hotkeys")
        self.tabs.addTab(self._build_general_tab(), "⚙ Audio & GSI")
        main_layout.addWidget(self.tabs)

        # Bottom Bar: Save & Status
        bottom_bar = QHBoxLayout()
        self.lbl_saved_status = QLabel("", self)
        self.lbl_saved_status.setStyleSheet("color: #4ade80;")

        btn_save = QPushButton("Save & Apply Settings", self)
        btn_save.setObjectName("PrimaryBtn")
        btn_save.clicked.connect(self._save_settings)

        bottom_bar.addWidget(self.lbl_saved_status)
        bottom_bar.addStretch()
        bottom_bar.addWidget(btn_save)
        main_layout.addLayout(bottom_bar)

    # -------------------------------------------------------------------------
    # Tab 1: Objective Timers
    # -------------------------------------------------------------------------
    def _build_timers_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        self.table_timers = QTableWidget()
        self.table_timers.setColumnCount(5)
        self.table_timers.setHorizontalHeaderLabels([
            "Enabled", "Name", "Interval / Target", "Remind Lead (s)", "Audio Alert"
        ])
        self.table_timers.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table_timers.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)

        self._populate_timers_table()
        layout.addWidget(self.table_timers)

        # Buttons under table
        btn_layout = QHBoxLayout()
        btn_reset_defaults = QPushButton("Reset to Default Timers", widget)
        btn_reset_defaults.clicked.connect(self._reset_default_timers)
        btn_test_audio = QPushButton("Test Selected Sound", widget)
        btn_test_audio.clicked.connect(self._test_selected_audio)

        btn_layout.addWidget(btn_reset_defaults)
        btn_layout.addStretch()
        btn_layout.addWidget(btn_test_audio)
        layout.addLayout(btn_layout)

        return widget

    def _populate_timers_table(self) -> None:
        self.table_timers.setRowCount(len(self.config.timers))
        for row, timer in enumerate(self.config.timers):
            # Checkbox
            chk = QCheckBox()
            chk.setChecked(timer.enabled)
            chk_widget = QWidget()
            chk_layout = QHBoxLayout(chk_widget)
            chk_layout.addWidget(chk)
            chk_layout.setAlignment(Qt.AlignCenter)
            chk_layout.setContentsMargins(0, 0, 0, 0)
            self.table_timers.setCellWidget(row, 0, chk_widget)

            # Name
            item_name = QTableWidgetItem(timer.name)
            item_name.setFlags(item_name.flags() ^ Qt.ItemIsEditable)
            self.table_timers.setItem(row, 1, item_name)

            # Interval or Offset
            timing_str = f"Every {timer.interval_seconds // 60}m" if timer.is_interval else f"At {timer.offset_seconds // 60}m"
            item_timing = QTableWidgetItem(timing_str)
            item_timing.setFlags(item_timing.flags() ^ Qt.ItemIsEditable)
            self.table_timers.setItem(row, 2, item_timing)

            # Remind At spinbox
            spin = QSpinBox()
            spin.setRange(0, 120)
            spin.setValue(timer.remind_at_seconds)
            self.table_timers.setCellWidget(row, 3, spin)

            # Audio file path
            item_audio = QTableWidgetItem(os.path.basename(timer.audio_file) if timer.audio_file else "None")
            item_audio.setFlags(item_audio.flags() ^ Qt.ItemIsEditable)
            self.table_timers.setItem(row, 4, item_audio)

    def _reset_default_timers(self) -> None:
        reply = QMessageBox.question(
            self,
            "Reset Timers",
            "Are you sure you want to restore default map objective timers?",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            self.config.timers = get_default_timers()
            self._populate_timers_table()

    def _test_selected_audio(self) -> None:
        row = self.table_timers.currentRow()
        if 0 <= row < len(self.config.timers):
            audio_path = self.config.timers[row].audio_file
            if audio_path:
                self.audio.play(audio_path)

    # -------------------------------------------------------------------------
    # Tab 2: Enemy Draft / Heroes
    # -------------------------------------------------------------------------
    def _build_draft_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        grp_enemies = QGroupBox("Enemy Roster (5 Heroes)")
        grid = QGridLayout(grp_enemies)
        grid.setSpacing(10)

        all_heroes = self.hero_db.get_all_heroes()
        self.hero_combos: List[QComboBox] = []

        for i in range(5):
            lbl = QLabel(f"Enemy {i + 1}:")
            combo = QComboBox()
            for h in all_heroes:
                combo.addItem(h["name"], h["id"])

            # Set current selection
            current_id = self.config.enemy_heroes[i] if i < len(self.config.enemy_heroes) else ""
            idx = combo.findData(current_id)
            if idx >= 0:
                combo.setCurrentIndex(idx)

            grid.addWidget(lbl, i, 0)
            grid.addWidget(combo, i, 1)
            self.hero_combos.append(combo)

        layout.addWidget(grp_enemies)

        # Quick preset buttons
        grp_presets = QGroupBox("Quick Team Presets")
        preset_layout = QHBoxLayout(grp_presets)

        btn_teamfight = QPushButton("Big Teamfight Roster", grp_presets)
        btn_teamfight.clicked.connect(lambda: self._set_enemy_preset([
            "npc_dota_hero_enigma",
            "npc_dota_hero_tidehunter",
            "npc_dota_hero_faceless_void",
            "npc_dota_hero_silencer",
            "npc_dota_hero_magnataur"
        ]))
        preset_layout.addWidget(btn_teamfight)

        btn_gankers = QPushButton("Lockdown & Pickoffs", grp_presets)
        btn_gankers.clicked.connect(lambda: self._set_enemy_preset([
            "npc_dota_hero_doom_bringer",
            "npc_dota_hero_disruptor",
            "npc_dota_hero_legion_commander",
            "npc_dota_hero_beastmaster",
            "npc_dota_hero_pudge"
        ]))
        preset_layout.addWidget(btn_gankers)

        btn_meta = QPushButton("Meta Staples", grp_presets)
        btn_meta.clicked.connect(lambda: self._set_enemy_preset([
            "npc_dota_hero_juggernaut",
            "npc_dota_hero_invoker",
            "npc_dota_hero_earthshaker",
            "npc_dota_hero_lion",
            "npc_dota_hero_slark"
        ]))
        preset_layout.addWidget(btn_meta)

        layout.addWidget(grp_presets)
        layout.addStretch()
        return widget

    def _set_enemy_preset(self, hero_ids: List[str]) -> None:
        for i, hero_id in enumerate(hero_ids):
            if i < len(self.hero_combos):
                idx = self.hero_combos[i].findData(hero_id)
                if idx >= 0:
                    self.hero_combos[i].setCurrentIndex(idx)

    # -------------------------------------------------------------------------
    # Tab 3: Hotkeys
    # -------------------------------------------------------------------------
    def _build_hotkeys_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        grp_keys = QGroupBox("Global Hotkeys")
        grid = QGridLayout(grp_keys)
        grid.setSpacing(12)

        self.input_rosh = QLineEdit(self.config.hotkey_rosh)
        self.input_rad_torm = QLineEdit(self.config.hotkey_radiant_torm)
        self.input_dire_torm = QLineEdit(self.config.hotkey_dire_torm)
        self.input_chat = QLineEdit(self.config.hotkey_chat_announce)
        self.input_mute = QLineEdit(self.config.hotkey_mute)
        self.input_show_hide = QLineEdit(self.config.hotkey_show_hide)
        self.input_lock = QLineEdit(self.config.hotkey_lock_overlay)

        grid.addWidget(QLabel("Roshan Kill / Reset:"), 0, 0)
        grid.addWidget(self.input_rosh, 0, 1)

        grid.addWidget(QLabel("Radiant Tormentor Kill:"), 1, 0)
        grid.addWidget(self.input_rad_torm, 1, 1)

        grid.addWidget(QLabel("Dire Tormentor Kill:"), 2, 0)
        grid.addWidget(self.input_dire_torm, 2, 1)

        grid.addWidget(QLabel("Chat Announce Roshan:"), 3, 0)
        grid.addWidget(self.input_chat, 3, 1)

        grid.addWidget(QLabel("Mute / Unmute Sounds:"), 4, 0)
        grid.addWidget(self.input_mute, 4, 1)

        grid.addWidget(QLabel("Show / Hide Overlay:"), 5, 0)
        grid.addWidget(self.input_show_hide, 5, 1)

        grid.addWidget(QLabel("Lock Overlay (Click-Through):"), 6, 0)
        grid.addWidget(self.input_lock, 6, 1)

        layout.addWidget(grp_keys)
        layout.addStretch()
        return widget

    # -------------------------------------------------------------------------
    # Tab 4: Audio & GSI
    # -------------------------------------------------------------------------
    def _build_general_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)

        # Audio
        grp_audio = QGroupBox("Sound & Alerts")
        audio_layout = QVBoxLayout(grp_audio)

        vol_row = QHBoxLayout()
        vol_row.addWidget(QLabel("Master Volume:"))
        self.slider_vol = QSlider(Qt.Horizontal)
        self.slider_vol.setRange(0, 100)
        self.slider_vol.setValue(self.config.volume_percent)
        self.lbl_vol_val = QLabel(f"{self.config.volume_percent}%")
        self.slider_vol.valueChanged.connect(lambda v: self.lbl_vol_val.setText(f"{v}%"))
        vol_row.addWidget(self.slider_vol)
        vol_row.addWidget(self.lbl_vol_val)
        audio_layout.addLayout(vol_row)

        self.chk_muted = QCheckBox("Mute all sounds")
        self.chk_muted.setChecked(self.config.muted)
        audio_layout.addWidget(self.chk_muted)

        btn_test_sound = QPushButton("Play Sample Alert (Lotus)")
        btn_test_sound.clicked.connect(lambda: self.audio.play("audio/Lotus Pool.mp3"))
        audio_layout.addWidget(btn_test_sound)
        layout.addWidget(grp_audio)

        # GSI Server
        grp_gsi = QGroupBox("Dota 2 Game State Integration")
        gsi_layout = QVBoxLayout(grp_gsi)

        port_row = QHBoxLayout()
        port_row.addWidget(QLabel("GSI HTTP Port:"))
        self.spin_port = QSpinBox()
        self.spin_port.setRange(1024, 65535)
        self.spin_port.setValue(self.config.gsi_port)
        port_row.addWidget(self.spin_port)
        port_row.addStretch()
        gsi_layout.addLayout(port_row)

        btn_gen_cfg = QPushButton("Generate & Install GSI Config File")
        btn_gen_cfg.clicked.connect(self._generate_gsi_cfg)
        gsi_layout.addWidget(btn_gen_cfg)

        layout.addWidget(grp_gsi)
        layout.addStretch()
        return widget

    def _generate_gsi_cfg(self) -> None:
        """Create Dota 2 GSI config file with current port."""
        port = self.spin_port.value()
        cfg_content = f""""Dota2Helper GSI"
{{
    "uri"               "http://localhost:{port}/"
    "timeout"           "5.0"
    "buffer"            "0.1"
    "throttle"          "0.1"
    "heartbeat"         "30.0"
    "data"
    {{
        "buildings"     "1"
        "provider"      "1"
        "map"           "1"
        "player"        "1"
        "hero"          "1"
        "abilities"     "1"
        "items"         "1"
        "draft"         "1"
        "wearables"     "1"
    }}
}}
"""
        target_name = "gamestate_integration_dota2helper.cfg"
        with open(target_name, "w", encoding="utf-8") as f:
            f.write(cfg_content)

        QMessageBox.information(
            self,
            "GSI Config Generated",
            f"Generated '{target_name}'.\n\nTo enable Dota 2 GSI, copy this file to:\n"
            r"Steam\steamapps\common\dota 2 beta\game\dota\cfg\gamestate_integration\""
        )

    # -------------------------------------------------------------------------
    # Save & Apply
    # -------------------------------------------------------------------------
    def _save_settings(self) -> None:
        # 1. Timers
        for row in range(self.table_timers.rowCount()):
            chk_widget = self.table_timers.cellWidget(row, 0)
            chk = chk_widget.layout().itemAt(0).widget()
            spin = self.table_timers.cellWidget(row, 3)

            self.config.timers[row].enabled = chk.isChecked()
            self.config.timers[row].remind_at_seconds = spin.value()

        # 2. Heroes
        selected_heroes = [combo.currentData() for combo in self.hero_combos]
        self.config.enemy_heroes = selected_heroes

        # 3. Hotkeys
        self.config.hotkey_rosh = self.input_rosh.text().strip()
        self.config.hotkey_radiant_torm = self.input_rad_torm.text().strip()
        self.config.hotkey_dire_torm = self.input_dire_torm.text().strip()
        self.config.hotkey_chat_announce = self.input_chat.text().strip()
        self.config.hotkey_mute = self.input_mute.text().strip()
        self.config.hotkey_show_hide = self.input_show_hide.text().strip()
        self.config.hotkey_lock_overlay = self.input_lock.text().strip()

        # 4. Audio & General
        self.config.volume_percent = self.slider_vol.value()
        self.config.muted = self.chk_muted.isChecked()
        self.config.gsi_port = self.spin_port.value()

        # Save to disk
        self.cfg_mgr.save()
        self.audio.set_volume(self.config.volume_percent)
        self.audio.set_muted(self.config.muted)

        self.lbl_saved_status.setText("✓ Settings saved and applied!")
        QtCore.QTimer.singleShot(2500, lambda: self.lbl_saved_status.setText(""))

        self.config_changed.emit(self.config)
        self.enemy_heroes_updated.emit(self.config.enemy_heroes)
