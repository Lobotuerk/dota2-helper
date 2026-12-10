"""
Audio Manager for Dota 2 Helper.
Handles alert sound playback via pygame.mixer with fallback protection.
"""

import logging
import os
import threading
from typing import Optional

logger = logging.getLogger("Dota2Helper.Audio")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class AudioManager:
    """Manages audio initialization, playback, volume, and muting."""

    def __init__(self, volume_percent: int = 70, muted: bool = False):
        self.volume_percent = max(0, min(100, volume_percent))
        self.muted = muted
        self._mixer_initialized = False
        self._lock = threading.Lock()
        self._init_mixer()

    def _init_mixer(self) -> None:
        try:
            import pygame
            # Check if mixer is already initialized
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
            pygame.mixer.music.set_volume(self.volume_percent / 100.0)
            self._mixer_initialized = True
            logger.info("Audio mixer initialized successfully.")
        except Exception as e:
            logger.warning(f"Could not initialize audio mixer (sound disabled or headless): {e}")
            self._mixer_initialized = False

    def set_volume(self, volume_percent: int) -> None:
        """Set volume between 0 and 100."""
        self.volume_percent = max(0, min(100, volume_percent))
        if self._mixer_initialized:
            try:
                import pygame
                pygame.mixer.music.set_volume(self.volume_percent / 100.0)
            except Exception as e:
                logger.warning(f"Failed setting volume: {e}")

    def set_muted(self, muted: bool) -> None:
        """Mute or unmute all sound playback."""
        self.muted = muted
        logger.info(f"Audio muted state: {muted}")

    def toggle_muted(self) -> bool:
        """Toggle mute state and return the new state."""
        self.set_muted(not self.muted)
        return self.muted

    def play(self, audio_file_path: str) -> bool:
        """Play sound file asynchronously."""
        if self.muted or not audio_file_path:
            return False

        resolved_path = self._resolve_path(audio_file_path)
        if not resolved_path or not os.path.exists(resolved_path):
            logger.warning(f"Audio file not found: {audio_file_path} (resolved: {resolved_path})")
            return False

        if not self._mixer_initialized:
            self._init_mixer()
            if not self._mixer_initialized:
                return False

        def _play_thread():
            with self._lock:
                try:
                    import pygame
                    pygame.mixer.music.load(resolved_path)
                    pygame.mixer.music.play()
                except Exception as e:
                    logger.error(f"Error playing audio file {resolved_path}: {e}")

        t = threading.Thread(target=_play_thread, daemon=True, name="AudioPlaybackThread")
        t.start()
        return True

    def _resolve_path(self, path: str) -> Optional[str]:
        """Resolve relative audio path to full path."""
        if os.path.isabs(path):
            return path if os.path.exists(path) else None

        # Try relative to base dir
        cand1 = os.path.join(BASE_DIR, path)
        if os.path.exists(cand1):
            return cand1

        # Try in audio/
        cand2 = os.path.join(BASE_DIR, "audio", os.path.basename(path))
        if os.path.exists(cand2):
            return cand2

        # Try in Dota2Gsi/Audio/
        cand3 = os.path.join(BASE_DIR, "Dota2Gsi", "Audio", os.path.basename(path))
        if os.path.exists(cand3):
            return cand3

        return None
