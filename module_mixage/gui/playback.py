"""Pré-écoute du mixage.

Le projet est d'abord rendu hors ligne (même moteur que l'export, donc ce que
l'on entend est exactement ce qui sera exporté), puis le tampon est joué :

- moteur principal : ``QAudioSink`` (Qt Multimedia, inclus dans PySide6) ;
- repli : ``sounddevice`` (PortAudio) s'il est installé.
"""

from __future__ import annotations

import logging
import time

import numpy as np
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, QTimer, Signal

log = logging.getLogger(__name__)

try:
    from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSink, QMediaDevices
    HAVE_QTMM = True
except Exception:  # pragma: no cover - dépend de l'installation
    HAVE_QTMM = False

try:  # pragma: no cover
    import sounddevice as _sd
except Exception:  # pragma: no cover
    _sd = None


class AudioPlayer(QObject):
    """Lecteur d'un tampon float32 ``(n, canaux)`` avec position courante."""

    positionChanged = Signal(float)   # secondes
    stateChanged = Signal(str)        # "playing" | "paused" | "stopped"
    error = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._sink = None
        self._buffer: QBuffer | None = None
        self._bytes: QByteArray | None = None
        self._sr = 48000
        self._ch = 2
        self._offset = 0.0               # position (s) de début de lecture du tampon
        self._data: np.ndarray | None = None
        self._state = "stopped"
        self._sd_t0 = 0.0
        self._sd_paused_at = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._tick)

    # ------------------------------------------------------------------ propriétés
    @property
    def state(self) -> str:
        return self._state

    @staticmethod
    def available() -> bool:
        if HAVE_QTMM:
            try:
                if not QMediaDevices.defaultAudioOutput().isNull():
                    return True
            except Exception:
                pass
        return _sd is not None

    def position(self) -> float:
        if self._state == "stopped":
            return self._offset
        if self._sink is not None:
            return self._offset + self._sink.processedUSecs() / 1e6
        if _sd is not None and self._data is not None:
            if self._state == "paused":
                return self._offset + self._sd_paused_at
            return self._offset + (time.monotonic() - self._sd_t0)
        return self._offset

    # ------------------------------------------------------------------ commandes
    def play(self, audio: np.ndarray, sample_rate: int, start: float = 0.0) -> None:
        self.stop(emit=False)
        self._sr, self._ch = int(sample_rate), int(audio.shape[1])
        s = int(max(0.0, start) * self._sr)
        if s >= audio.shape[0]:
            self.error.emit("La tête de lecture est après la fin du projet.")
            return
        self._offset = s / self._sr
        data = audio[s:]
        if HAVE_QTMM and not QMediaDevices.defaultAudioOutput().isNull():
            self._play_qt(data)
        elif _sd is not None:
            self._play_sd(data)
        else:
            self.error.emit("Aucune sortie audio disponible pour la pré-écoute.")
            return
        self._set_state("playing")
        self._timer.start()

    def _play_qt(self, data: np.ndarray) -> None:
        fmt = QAudioFormat()
        fmt.setSampleRate(self._sr)
        fmt.setChannelCount(self._ch)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        dev = QMediaDevices.defaultAudioOutput()
        if not dev.isFormatSupported(fmt):
            log.warning("Format %d Hz/%d canaux non supporté par la sortie, tentative quand même", self._sr, self._ch)
        pcm = (np.clip(data, -1, 1) * 32767).astype("<i2").tobytes()
        self._bytes = QByteArray(pcm)
        self._buffer = QBuffer(self)
        self._buffer.setData(self._bytes)
        self._buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        self._sink = QAudioSink(dev, fmt, self)
        self._sink.stateChanged.connect(self._on_qt_state)
        self._sink.start(self._buffer)

    def _play_sd(self, data: np.ndarray) -> None:  # pragma: no cover - dépend du matériel
        self._data = data
        _sd.play(data, self._sr)
        self._sd_t0 = time.monotonic()

    def _on_qt_state(self, st) -> None:
        if st == QAudio.State.IdleState and self._state == "playing":
            self.stop()

    def pause(self) -> None:
        if self._state != "playing":
            return
        if self._sink is not None:
            self._sink.suspend()
        elif _sd is not None:  # pragma: no cover
            self._sd_paused_at = time.monotonic() - self._sd_t0
            _sd.stop()
        self._set_state("paused")

    def resume(self) -> None:
        if self._state != "paused":
            return
        if self._sink is not None:
            self._sink.resume()
        elif _sd is not None and self._data is not None:  # pragma: no cover
            s = int(self._sd_paused_at * self._sr)
            _sd.play(self._data[s:], self._sr)
            self._sd_t0 = time.monotonic() - self._sd_paused_at
        self._set_state("playing")

    def stop(self, emit: bool = True) -> None:
        pos = self.position()
        self._timer.stop()
        if self._sink is not None:
            try:
                self._sink.stateChanged.disconnect(self._on_qt_state)
            except (RuntimeError, TypeError):
                pass
            self._sink.stop()
            self._sink.deleteLater()
            self._sink = None
        if self._buffer is not None:
            self._buffer.close()
            self._buffer = None
        if _sd is not None and self._data is not None:  # pragma: no cover
            _sd.stop()
        self._data = None
        was = self._state
        self._offset = pos
        self._state = "stopped"
        if emit and was != "stopped":
            self.stateChanged.emit("stopped")

    # ------------------------------------------------------------------ interne
    def _set_state(self, s: str) -> None:
        self._state = s
        self.stateChanged.emit(s)

    def _tick(self) -> None:
        self.positionChanged.emit(self.position())
