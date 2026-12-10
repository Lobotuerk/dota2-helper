"""
Tests for AudioManager.
"""

from src.audio_manager import AudioManager


def test_audio_manager_mute_and_volume():
    am = AudioManager(volume_percent=80, muted=False)
    assert am.volume_percent == 80
    assert am.muted is False

    # Test toggle
    is_muted = am.toggle_muted()
    assert is_muted is True
    assert am.muted is True

    # Test play while muted returns False
    res = am.play("audio/Roshan.mp3")
    assert res is False

    am.set_muted(False)
    # Test path resolution
    resolved = am._resolve_path("audio/Roshan.mp3")
    assert resolved is not None
    assert "Roshan.mp3" in resolved
