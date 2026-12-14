from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QUrl

from .config import (
    configured_resource_path,
    load_bell_sound_path,
    load_cat_sound_path,
    load_finish_sound_mode,
    load_finish_voice_path,
)


class SoundManager(QObject):
    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._volume_percent = 100
        self._player = None
        self._audio_output = None
        self._chime = None

        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

            self._audio_output = QAudioOutput(self)
            self._player = QMediaPlayer(self)
            self._player.setAudioOutput(self._audio_output)
        except Exception as exc:
            print(f"Warning: QtMultimedia unavailable, finish voice disabled: {exc}")
            self._player = None
            self._audio_output = None

        try:
            from PySide6.QtMultimedia import QSoundEffect

            chime_path = Path(configured_resource_path(load_bell_sound_path()))
            if chime_path.exists():
                # QSoundEffect keeps the short reminder chime preloaded, so it
                # never interrupts or delays the finish voice player.
                self._chime = QSoundEffect(self)
                self._chime.setSource(QUrl.fromLocalFile(str(chime_path)))
        except Exception as exc:
            print(f"Warning: reminder chime unavailable: {exc}")
            self._chime = None

    def set_volume_percent(self, volume_percent: int) -> None:
        self._volume_percent = max(0, min(100, int(volume_percent)))
        if self._audio_output is not None:
            self._audio_output.setVolume(self._volume_percent / 100.0)

    def _finish_sound_path(self) -> Path:
        mode = load_finish_sound_mode()
        if mode == "cat":
            return Path(configured_resource_path(load_cat_sound_path()))
        if mode == "bell":
            return Path(configured_resource_path(load_bell_sound_path()))
        return Path(configured_resource_path(load_finish_voice_path()))

    def play_finish_sound(self) -> None:
        if self._volume_percent <= 0 or load_finish_sound_mode() == "silent":
            self.stop()
            return
        if self._player is None or self._audio_output is None:
            return

        sound_path = self._finish_sound_path()
        if not sound_path.exists():
            print(f"Warning: finish sound file not found: {sound_path}")
            return

        self.stop()
        self._audio_output.setVolume(self._volume_percent / 100.0)
        self._player.setSource(QUrl.fromLocalFile(str(sound_path)))
        self._player.setPosition(0)
        self._player.play()

    def play_chime(self) -> None:
        """Short reminder for stage changes and "time almost up" alerts."""
        if self._chime is None or self._volume_percent <= 0 or load_finish_sound_mode() == "silent":
            return
        self._chime.setVolume(self._volume_percent / 100.0 * 0.85)
        self._chime.play()

    def stop(self) -> None:
        if self._player is not None:
            self._player.stop()
            self._player.setPosition(0)

    def shutdown(self) -> None:
        self.stop()
        if self._chime is not None:
            self._chime.stop()
        if self._player is not None:
            self._player.setSource(QUrl())
