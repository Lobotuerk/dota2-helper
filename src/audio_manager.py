"""
Audio Manager for Dota 2 Helper.
Handles alert sound playback with multi-backend support:
1. pygame-ce / pygame (primary)
2. PyQt5.QtMultimedia.QSound (fallback)
3. winsound (Windows built-in fallback)
4. Silent fallback (zero crashes if no audio library is present)
"""

import logging
import os
import sys
import threading
from typing import Optional

logger = logging.getLogger("Dota2Helper.Audio")

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class AudioManager:
    """Manages audio initialization, playback, volume, and muting across multiple backends."""

    def __init__(self, volume_percent: int = 70, muted: bool = False):
        self.volume_percent = max(0, min(100, volume_percent))
        self.muted = muted
        self._backend: Optional[str] = None
        self._lock = threading.Lock()
        self._init_backend()

    def _init_backend(self) -> None:
        """Attempt to initialize audio backends in order of preference."""
        # Backend 1: pygame / pygame-ce
        try:
            import pygame
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
            pygame.mixer.music.set_volume(self.volume_percent / 100.0)
            self._backend = "pygame"
            logger.info("Audio backend initialized: pygame / pygame-ce")
            return
        except Exception as e:
            logger.debug(f"pygame mixer not available: {e}")

        # Backend 2: PyQt5.QtMultimedia.QSound
        try:
            from PyQt5.QtMultimedia import QSound
            self._backend = "qsound"
            logger.info("Audio backend initialized: PyQt5.QtMultimedia.QSound")
            return
        except Exception as e:
            logger.debug(f"QSound not available: {e}")

        # Backend 3: winsound (Windows native)
        if sys.platform == "win32":
            try:
                import winsound
                self._backend = "winsound"
                logger.info("Audio backend initialized: winsound (native Windows)")
                return
            except Exception as e:
                logger.debug(f"winsound not available: {e}")

        self._backend = "dummy"
        logger.warning("No audio playback backend available; running in silent mode.")

    def set_volume(self, volume_percent: int) -> None:
        """Set volume between 0 and 100."""
        self.volume_percent = max(0, min(100, volume_percent))
        if self._backend == "pygame":
            try:
                import pygame
                pygame.mixer.music.set_volume(self.volume_percent / 100.0)
            except Exception as e:
                logger.debug(f"Failed setting pygame volume: {e}")

    def set_muted(self, muted: bool) -> None:
        """Mute or unmute all sound playback."""
        self.muted = muted
        logger.info(f"Audio muted state: {muted}")

    def toggle_muted(self) -> bool:
        """Toggle mute state and return the new state."""
        self.set_muted(not self.muted)
        return self.muted

    def play(self, audio_file_path: str) -> bool:
        """Play sound file asynchronously via the active backend."""
        if self.muted or not audio_file_path:
            return False

        resolved_path = self._resolve_path(audio_file_path)
        if not resolved_path or not os.path.exists(resolved_path):
            logger.warning(f"Audio file not found: {audio_file_path} (resolved: {resolved_path})")
            return False

        if not self._backend or self._backend == "dummy":
            self._init_backend()
            if self._backend == "dummy":
                return False

        def _play_thread():
            with self._lock:
                try:
                    if self._backend == "pygame":
                        import pygame
                        pygame.mixer.music.load(resolved_path)
                        pygame.mixer.music.play()
                    elif self._backend == "qsound":
                        from PyQt5.QtMultimedia import QSound
                        # QSound works natively with .wav
                        wav_candidate = resolved_path.replace(".mp3", ".wav")
                        path_to_play = wav_candidate if os.path.exists(wav_candidate) else resolved_path
                        QSound.play(path_to_play)
                    elif self._backend == "winsound":
                        import winsound
                        wav_candidate = resolved_path.replace(".mp3", ".wav")
                        if os.path.exists(wav_candidate):
                            winsound.PlaySound(wav_candidate, winsound.SND_FILENAME | winsound.SND_ASYNC)
                except Exception as e:
                    logger.debug(f"Error playing audio file {resolved_path}: {e}")

        t = threading.Thread(target=_play_thread, daemon=True, name="AudioPlaybackThread")
        t.start()
        return True

    def _resolve_path(self, path: str) -> Optional[str]:
        """Resolve relative audio path to full path."""
        if os.path.isabs(path):
            return path if os.path.exists(path) else None

        cand1 = os.path.join(BASE_DIR, path)
        if os.path.exists(cand1):
            return cand1

        cand2 = os.path.join(BASE_DIR, "audio", os.path.basename(path))
        if os.path.exists(cand2):
            return cand2

        return None
