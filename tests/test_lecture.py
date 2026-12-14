"""Pré-écoute : négociation du format avec la carte son et conversion du tampon.

Beaucoup de sorties Windows refusent 48 kHz / 16 bits et n'acceptent que leur
propre format (par exemple 44,1 kHz en flottant). Ces tests utilisent une fausse
carte son : ils ne dépendent pas du matériel de la machine.
"""

from __future__ import annotations

import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6.QtMultimedia")

from PySide6.QtMultimedia import QAudioFormat  # noqa: E402

from conftest import tone  # noqa: E402
from module_mixage.gui.playback import choose_format, to_device_pcm  # noqa: E402

SF = QAudioFormat.SampleFormat


def _format(sr: int, ch: int, kind) -> QAudioFormat:
    f = QAudioFormat()
    f.setSampleRate(sr)
    f.setChannelCount(ch)
    f.setSampleFormat(kind)
    return f


class FausseCarteSon:
    """N'accepte qu'un seul format, comme une sortie Windows en mode partagé."""

    def __init__(self, seul_format: QAudioFormat):
        self._fmt = seul_format

    def isFormatSupported(self, fmt: QAudioFormat) -> bool:
        return (fmt.sampleRate(), fmt.channelCount(), fmt.sampleFormat()) == (
            self._fmt.sampleRate(), self._fmt.channelCount(), self._fmt.sampleFormat())

    def preferredFormat(self) -> QAudioFormat:
        return self._fmt


def test_format_du_projet_garde_quand_la_carte_l_accepte():
    carte = FausseCarteSon(_format(48000, 2, SF.Int16))
    f = choose_format(carte, 48000, 2)
    assert (f.sampleRate(), f.channelCount(), f.sampleFormat()) == (48000, 2, SF.Int16)


def test_meme_frequence_autre_type_d_echantillon():
    carte = FausseCarteSon(_format(48000, 2, SF.Float))
    f = choose_format(carte, 48000, 2)
    assert (f.sampleRate(), f.sampleFormat()) == (48000, SF.Float)


def test_carte_44k_flottant_utilise_son_format_prefere():
    """Le cas qui produisait « QAudioFormat not supported by QAudioDevice »."""
    carte = FausseCarteSon(_format(44100, 2, SF.Float))
    f = choose_format(carte, 48000, 2)
    assert carte.isFormatSupported(f)
    assert (f.sampleRate(), f.channelCount(), f.sampleFormat()) == (44100, 2, SF.Float)


@pytest.mark.parametrize("kind, octets, dtype", [
    (SF.Int16, 2, "<i2"), (SF.Int32, 4, "<i4"), (SF.Float, 4, "<f4"), (SF.UInt8, 1, "u1"),
])
def test_conversion_duree_et_niveau_conserves(kind, octets, dtype):
    son = tone(1000, 1.0, sr=48000, ch=2, amp=0.5)
    fmt = _format(44100, 2, kind)
    pcm = to_device_pcm(son, 48000, fmt)
    assert len(pcm) == 44100 * 2 * octets          # une seconde, exactement
    x = np.frombuffer(pcm, dtype=dtype).astype(np.float64)
    if kind == SF.UInt8:
        x = (x - 128.0) / 127.0
    elif kind == SF.Int16:
        x /= 32767.0
    elif kind == SF.Int32:
        x /= 2147483647.0
    crete = np.abs(x[2000:-2000]).max()             # hors bords du filtre
    assert abs(crete - 0.5) < 0.02


def test_saturation_ecretee_sans_debordement():
    son = np.full((480, 2), 1.7, dtype=np.float32)
    x = np.frombuffer(to_device_pcm(son, 48000, _format(48000, 2, SF.Int16)), dtype="<i2")
    assert x.max() == 32767 and x.min() >= -32767


def test_sortie_multicanal_stereo_devant_silence_ailleurs():
    """Carte en 5.1 : le mixage stéréo sort à l'avant, les autres canaux sont muets."""
    son = tone(440, 0.1, sr=48000, ch=2, amp=0.5)
    x = np.frombuffer(to_device_pcm(son, 48000, _format(48000, 6, SF.Float)), dtype="<f4").reshape(-1, 6)
    assert np.abs(x[:, :2]).max() > 0.4
    assert np.abs(x[:, 2:]).max() == 0.0


def test_sortie_mono():
    son = tone(440, 0.1, sr=48000, ch=2, amp=0.5)
    x = np.frombuffer(to_device_pcm(son, 48000, _format(48000, 1, SF.Int16)), dtype="<i2")
    assert x.size == 4800


# ---------------------------------------------------------------- lecteur en mode push

from PySide6.QtCore import QCoreApplication, QObject, Signal  # noqa: E402
from PySide6.QtMultimedia import QAudio  # noqa: E402


class FauxPeripherique:
    def isNull(self):
        return False

    def description(self):
        return "Haut-parleurs (faux)"

    def isFormatSupported(self, fmt):
        return (fmt.sampleRate(), fmt.sampleFormat()) == (44100, SF.Float)

    def preferredFormat(self):
        return _format(44100, 2, SF.Float)


class FauxFlux:
    """QIODevice renvoyé par QAudioSink.start() : accepte au plus ``bytesFree`` octets."""

    def __init__(self, sink):
        self.sink, self.recu = sink, bytearray()

    def write(self, data):
        n = min(len(data), self.sink.bytesFree())
        self.recu += bytes(data[:n])
        self.sink.libre -= n
        return n


class FauxSink(QObject):
    stateChanged = Signal(object)
    instances: list = []

    def __init__(self, dev, fmt, parent=None):
        super().__init__(parent)
        self.fmt, self.libre, self.arrete = fmt, 0, False
        FauxSink.instances.append(self)

    def setBufferSize(self, n):
        self.taille = n
        self.libre = n

    def start(self, *args):
        assert not args, "le lecteur doit utiliser le mode push (start() sans argument)"
        self.flux = FauxFlux(self)
        return self.flux

    def bytesFree(self):
        return self.libre

    def consomme(self):
        """La carte son a joué son tampon : elle réclame la suite."""
        self.libre = self.taille

    def error(self):
        return QAudio.Error.NoError

    def processedUSecs(self):
        return 0

    def suspend(self):
        pass

    def resume(self):
        pass

    def stop(self):
        self.arrete = True


@pytest.fixture
def lecteur(monkeypatch):
    from PySide6.QtWidgets import QApplication

    from module_mixage.gui import playback

    QApplication.instance() or QApplication([])
    FauxSink.instances.clear()
    monkeypatch.setattr(playback, "HAVE_QTMM", True)
    monkeypatch.setattr(playback.QMediaDevices, "defaultAudioOutput", staticmethod(lambda: FauxPeripherique()))
    monkeypatch.setattr(playback, "QAudioSink", FauxSink)
    p = playback.AudioPlayer()
    yield p
    p.stop(emit=False)


def test_lecture_pousse_tout_le_son_par_morceaux_puis_s_arrete(lecteur):
    son = tone(440, 1.0, sr=48000, ch=2, amp=0.5)
    etats, erreurs = [], []
    lecteur.stateChanged.connect(etats.append)
    lecteur.error.connect(erreurs.append)

    lecteur.play(son, 48000)
    sink = FauxSink.instances[-1]
    attendu = to_device_pcm(son, 48000, sink.fmt)
    assert len(sink.flux.recu) < len(attendu)          # on n'envoie pas tout d'un coup

    tours = 0
    while not lecteur.finished_sending and tours < 10_000:
        sink.consomme()
        lecteur._feed()
        tours += 1
    assert bytes(sink.flux.recu) == attendu             # tout le son, dans l'ordre, sans trou
    assert tours >= 4                                   # environ 200 ms par envoi : 5 envois pour 1 s

    sink.stateChanged.emit(QAudio.State.IdleState)       # la carte son a fini de jouer
    QCoreApplication.processEvents()
    assert etats[-1] == "stopped" and sink.arrete and not erreurs


def test_manque_de_donnees_passager_n_arrete_pas_la_lecture(lecteur):
    lecteur.play(tone(440, 1.0, sr=48000, ch=2), 48000)
    sink = FauxSink.instances[-1]
    sink.stateChanged.emit(QAudio.State.IdleState)       # « Idle » alors qu'il reste du son à envoyer
    assert lecteur.state == "playing"


def test_pause_n_envoie_plus_rien(lecteur):
    lecteur.play(tone(440, 1.0, sr=48000, ch=2), 48000)
    sink = FauxSink.instances[-1]
    lecteur.pause()
    avant = len(sink.flux.recu)
    sink.consomme()
    lecteur._feed()
    assert len(sink.flux.recu) == avant
    lecteur.resume()
    sink.consomme()
    lecteur._feed()
    assert len(sink.flux.recu) > avant


def test_arret_libere_la_sortie_audio(lecteur):
    lecteur.play(tone(440, 1.0, sr=48000, ch=2), 48000)
    sink = FauxSink.instances[-1]
    lecteur.stop()
    assert sink.arrete and lecteur.state == "stopped"
    sink.consomme()
    lecteur._feed()                                      # un dernier tic du minuteur ne plante pas
