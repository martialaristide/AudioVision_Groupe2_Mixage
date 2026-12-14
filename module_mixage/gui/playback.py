"""Pré-écoute du mixage.

Le projet est d'abord rendu hors ligne (même moteur que l'export, donc ce que
l'on entend est exactement ce qui sera exporté), puis le tampon est joué :

- moteur principal : ``QAudioSink`` (Qt Multimedia, inclus dans PySide6) ;
- repli : ``sounddevice`` (PortAudio) s'il est installé.

Le son est **poussé** vers la carte son par petits morceaux (mode « push » de
``QAudioSink``), au rythme où elle les réclame : aucun ``QBuffer`` partagé avec
le fil de lecture de Qt, qui pouvait être fermé pendant qu'il le lisait encore
(« QIODevice::read (QBuffer): device not open » avec le moteur FFmpeg de Qt 6).

Le format de lecture est **négocié avec la carte son** (:func:`choose_format`) :
beaucoup de sorties Windows n'acceptent que leur propre format (par exemple
44,1 kHz en flottant). Le tampon est alors converti (:func:`to_device_pcm`)
pour la pré-écoute seulement ; le projet et l'export ne changent pas.
"""

from __future__ import annotations

import logging
import time

import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal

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


# ---------------------------------------------------------------------- format de sortie

def _sample_formats():
    """Formats d'échantillon gérés, du plus souhaitable au moins souhaitable."""
    sf = QAudioFormat.SampleFormat
    return (sf.Int16, sf.Float, sf.Int32, sf.UInt8)


def choose_format(device, sample_rate: int, channels: int):
    """Choisit un format accepté par ``device`` (``QAudioDevice``).

    1. le format du projet (fréquence et canaux) en entiers 16 bits ;
    2. le format du projet avec un autre type d'échantillon ;
    3. le format préféré de la carte son (fréquence, canaux et type) ;
    4. à défaut, le format du projet (la lecture signalera alors l'erreur).
    """
    for sample_format in _sample_formats():
        fmt = QAudioFormat()
        fmt.setSampleRate(int(sample_rate))
        fmt.setChannelCount(int(channels))
        fmt.setSampleFormat(sample_format)
        if device.isFormatSupported(fmt):
            return fmt
    pref = device.preferredFormat()
    if pref.isValid() and pref.sampleFormat() in _sample_formats():
        log.info("Pré-écoute au format de la carte son : %d Hz, %d canaux, %s",
                 pref.sampleRate(), pref.channelCount(), pref.sampleFormat().name)
        return pref
    fmt = QAudioFormat()
    fmt.setSampleRate(int(sample_rate))
    fmt.setChannelCount(int(channels))
    fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    return fmt


def to_device_pcm(data: np.ndarray, sample_rate: int, fmt) -> bytes:
    """Convertit ``data[n, ch]`` (float32) au format ``fmt`` et renvoie les octets PCM entrelacés."""
    from ..core.audio_io import convert_channels, resample

    out_ch = fmt.channelCount()
    x = resample(np.asarray(data, dtype=np.float32), int(sample_rate), fmt.sampleRate())
    if out_ch <= 2:
        x = convert_channels(x, out_ch)
    else:  # sortie multicanal (5.1, 7.1) : stéréo sur avant gauche / avant droit, le reste en silence
        st = convert_channels(x, 2)
        x = np.zeros((st.shape[0], out_ch), dtype=np.float32)
        x[:, :2] = st
    x = np.clip(x, -1.0, 1.0)
    sf = QAudioFormat.SampleFormat
    kind = fmt.sampleFormat()
    if kind == sf.Float:
        return x.astype("<f4").tobytes()
    if kind == sf.Int32:
        return (x.astype(np.float64) * 2147483647.0).astype("<i4").tobytes()
    if kind == sf.UInt8:
        return (x * 127.0 + 128.0).round().astype(np.uint8).tobytes()
    return (x * 32767.0).astype("<i2").tobytes()


class AudioPlayer(QObject):
    """Lecteur d'un tampon float32 ``(n, canaux)`` avec position courante."""

    positionChanged = Signal(float)   # secondes
    stateChanged = Signal(str)        # "playing" | "paused" | "stopped"
    error = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._sink = None
        self._io = None                  # QIODevice renvoyé par QAudioSink.start() (mode push)
        self._pcm = b""                  # tampon converti au format de la carte son
        self._written = 0                # octets déjà envoyés à la carte son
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
        self._feeder = QTimer(self)
        self._feeder.setInterval(10)
        self._feeder.timeout.connect(self._feed)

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
        try:
            if HAVE_QTMM and not QMediaDevices.defaultAudioOutput().isNull():
                self._play_qt(data)
            elif _sd is not None:
                self._play_sd(data)
            else:
                self.error.emit("Aucune sortie audio disponible pour la pré-écoute.")
                return
        except Exception as exc:  # carte son absente, occupée ou format refusé
            log.warning("Pré-écoute impossible : %s", exc)
            self.stop(emit=False)
            self.error.emit(f"Pré-écoute impossible : {exc} Vérifiez la sortie audio de Windows.")
            return
        self._set_state("playing")
        self._timer.start()

    def _play_qt(self, data: np.ndarray) -> None:
        dev = QMediaDevices.defaultAudioOutput()
        fmt = choose_format(dev, self._sr, self._ch)
        self._pcm = to_device_pcm(data, self._sr, fmt)
        self._written = 0
        self._sink = QAudioSink(dev, fmt, self)
        # tampon interne d'environ 200 ms : réactif à la pause sans risque de coupure
        self._sink.setBufferSize(max(4096, int(fmt.bytesForDuration(200_000))))
        self._sink.stateChanged.connect(self._on_qt_state)
        self._io = self._sink.start()
        if self._io is None or self._sink.error() != QAudio.Error.NoError:
            raise RuntimeError(
                f"La sortie audio « {dev.description()} » refuse la lecture "
                f"({fmt.sampleRate()} Hz, {fmt.channelCount()} canaux)."
            )
        self._feed()
        self._feeder.start()

    def _feed(self) -> None:
        """Envoie à la carte son autant d'octets qu'elle peut en recevoir."""
        if self._sink is None or self._io is None or self._state == "paused":
            return
        if self._written >= len(self._pcm):
            self._feeder.stop()
            return
        free = self._sink.bytesFree()
        if free <= 0:
            return
        n = self._io.write(self._pcm[self._written:self._written + free])
        if n > 0:
            self._written += int(n)

    @property
    def finished_sending(self) -> bool:
        return self._written >= len(self._pcm)

    def _play_sd(self, data: np.ndarray) -> None:  # pragma: no cover - dépend du matériel
        self._data = data
        _sd.play(data, self._sr)
        self._sd_t0 = time.monotonic()

    def _on_qt_state(self, st) -> None:
        if self._sink is None:
            return
        if st == QAudio.State.StoppedState and self._sink.error() not in (QAudio.Error.NoError, QAudio.Error.UnderrunError):
            log.warning("Sortie audio arrêtée : %s", self._sink.error())
            self.stop()
            self.error.emit("La lecture s'est arrêtée : la sortie audio est occupée ou a été débranchée.")
        elif st == QAudio.State.IdleState and self._state == "playing" and self.finished_sending:
            self.stop()  # tout a été joué ; un « Idle » avant la fin n'est qu'un manque de données passager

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
            self._feeder.start()
        elif _sd is not None and self._data is not None:  # pragma: no cover
            s = int(self._sd_paused_at * self._sr)
            _sd.play(self._data[s:], self._sr)
            self._sd_t0 = time.monotonic() - self._sd_paused_at
        self._set_state("playing")

    def stop(self, emit: bool = True) -> None:
        pos = self.position()
        self._timer.stop()
        self._feeder.stop()
        if self._sink is not None:
            sink, self._sink = self._sink, None
            try:
                sink.stateChanged.disconnect(self._on_qt_state)
            except (RuntimeError, TypeError):
                pass
            sink.stop()          # en mode push, Qt possède le QIODevice : rien d'autre à fermer
            sink.deleteLater()
        self._io = None
        self._pcm = b""
        self._written = 0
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
