"""Panneaux latéraux (propriétés du clip, mixage) et boîtes de dialogue (export, boucle musicale)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
    QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QRadioButton, QScrollArea,
    QVBoxLayout, QWidget,
)

from ..core.errors import MixageError
from ..core.models import FADE_CURVES, TrackKind
from .timeline import fmt_time

if TYPE_CHECKING:  # pragma: no cover
    from .editor import MixerEditor

CURVE_LABELS = {
    "linear": "Linéaire", "equal_power": "Puissance constante", "logarithmic": "Logarithmique",
    "s_curve": "Courbe en S",
}


def spin(lo, hi, step=0.01, dec=3, suffix=" s") -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(dec)
    s.setSingleStep(step)
    s.setSuffix(suffix)
    s.setKeyboardTracking(False)
    return s


# =========================================================================== clip

class ClipPanel(QWidget):
    def __init__(self, editor: "MixerEditor"):
        super().__init__()
        self.editor = editor
        self._updating = False
        self.title = QLabel("Aucun clip sélectionné")
        self.title.setWordWrap(True)
        self.title.setStyleSheet("font-weight:bold; color:#88C0D0;")
        self.source = QLabel("")
        self.source.setWordWrap(True)
        self.source.setStyleSheet("color:#8C96A8; font-size:8pt;")

        self.name = QLineEdit()
        self.start = spin(0, 36000)
        self.in_point = spin(0, 36000)
        self.duration = spin(0.01, 36000)
        self.gain = spin(-60, 24, 0.5, 1, " dB")
        self.fade_in = spin(0, 600)
        self.fade_out = spin(0, 600)
        self.curve = QComboBox()
        for c in FADE_CURVES:
            self.curve.addItem(CURVE_LABELS[c], c)
        self.muted = QCheckBox("Clip muet")
        self.loop = QCheckBox("Répéter en boucle")
        self.loop_end = spin(0, 36000)
        self.loop_end.setSpecialValueText("fin du fichier")
        self.loop_xf = spin(0, 2, 0.01)

        form = QFormLayout()
        form.addRow("Nom", self.name)
        form.addRow("Début (timeline)", self.start)
        form.addRow("Entrée dans la source", self.in_point)
        form.addRow("Durée", self.duration)
        form.addRow("Gain", self.gain)
        form.addRow("Fondu entrant", self.fade_in)
        form.addRow("Fondu sortant", self.fade_out)
        form.addRow("Courbe des fondus", self.curve)
        form.addRow("", self.muted)
        loop_box = QGroupBox("Boucle (musique / ambiance)")
        lf = QFormLayout(loop_box)
        lf.addRow("", self.loop)
        lf.addRow("Fin de la zone bouclée", self.loop_end)
        lf.addRow("Fondu entre répétitions", self.loop_xf)

        actions = QGroupBox("Actions")
        al = QVBoxLayout(actions)
        for text, fn in (
            ("✂  Couper à la tête de lecture  (S)", editor.split_selected),
            ("⧉  Dupliquer  (Ctrl+D)", editor.duplicate_selected),
            ("⇄  Fondu enchaîné avec le clip suivant", editor.crossfade_selected),
            ("⟳  Boucler pour couvrir les voix…", editor.open_loop_dialog),
            ("🗑  Supprimer  (Suppr)", editor.delete_selected),
            ("🗑  Supprimer et refermer le trou  (Maj+Suppr)", lambda: editor.delete_selected(ripple=True)),
        ):
            b = QPushButton(text)
            b.setStyleSheet("text-align:left;")
            b.clicked.connect(fn)
            al.addWidget(b)

        self.body = QWidget()
        v = QVBoxLayout(self.body)
        v.addWidget(self.title)
        v.addWidget(self.source)
        v.addLayout(form)
        v.addWidget(loop_box)
        v.addWidget(actions)
        v.addStretch(1)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.body)
        outer.addWidget(scroll)

        self.name.editingFinished.connect(lambda: self._apply("name", self.name.text()))
        for w, attr in ((self.start, "start"), (self.in_point, "in_point"), (self.duration, "duration"),
                        (self.gain, "gain_db"), (self.fade_in, "fade_in"), (self.fade_out, "fade_out"),
                        (self.loop_xf, "loop_crossfade")):
            w.valueChanged.connect(lambda val, a=attr: self._apply(a, val))
        self.loop_end.valueChanged.connect(lambda val: self._apply("loop_end", val if val > 0 else None))
        self.curve.currentIndexChanged.connect(lambda i: self._apply("fade_curve", self.curve.itemData(i)))
        self.muted.toggled.connect(lambda v: self._apply("muted", v))
        self.loop.toggled.connect(lambda v: self._apply("loop", v))
        self.refresh()

    def refresh(self) -> None:
        ed = self.editor
        clip = None
        if ed.selected_clip_id:
            try:
                _, clip = ed.project.find_clip(ed.selected_clip_id)
            except MixageError:
                clip = None
        self.body.setEnabled(clip is not None)
        if clip is None:
            self.title.setText("Aucun clip sélectionné — cliquez sur un segment de la timeline")
            self.source.setText("")
            return
        self._updating = True
        try:
            self.title.setText(f"{clip.name}   [{fmt_time(clip.start)} → {fmt_time(clip.end)}]")
            self.source.setText(f"Source : {clip.source}\nDurée du fichier : {clip.source_duration:.3f} s")
            self.name.setText(clip.name)
            self.start.setValue(clip.start)
            self.in_point.setValue(clip.in_point)
            self.duration.setValue(clip.duration)
            self.gain.setValue(clip.gain_db)
            self.fade_in.setValue(clip.fade_in)
            self.fade_out.setValue(clip.fade_out)
            self.curve.setCurrentIndex(FADE_CURVES.index(clip.fade_curve))
            self.muted.setChecked(clip.muted)
            self.loop.setChecked(clip.loop)
            self.loop_end.setValue(clip.loop_end or 0.0)
            self.loop_end.setEnabled(clip.loop)
            self.loop_xf.setValue(clip.loop_crossfade)
            self.loop_xf.setEnabled(clip.loop)
            self.in_point.setMaximum(max(0.0, clip.source_duration - 0.01) if clip.source_duration else 36000)
        finally:
            self._updating = False

    def _apply(self, attr, value):
        if self._updating:
            return
        ed = self.editor
        try:
            _, clip = ed.project.find_clip(ed.selected_clip_id)
        except MixageError:
            return
        if getattr(clip, attr) == value:
            return
        ed.checkpoint("Propriété du clip", coalesce=f"clip:{clip.id}:{attr}")
        setattr(clip, attr, value)
        # cohérence : durée limitée par la source si pas de boucle
        if not clip.loop and clip.source_duration:
            clip.duration = min(clip.duration, max(0.01, clip.source_duration - clip.in_point))
        clip.fade_in = min(clip.fade_in, clip.duration)
        clip.fade_out = min(clip.fade_out, clip.duration - clip.fade_in)
        ed.notify_changed(rebuild=False)


# =========================================================================== mixage

class MixPanel(QWidget):
    def __init__(self, editor: "MixerEditor"):
        super().__init__()
        self.editor = editor
        self._updating = False

        self.duck_on = QCheckBox("Activer le ducking automatique")
        self.depth = spin(0, 40, 1, 1, " dB")
        self.thresh = spin(-80, 0, 1, 1, " dBFS")
        self.attack = spin(0.005, 2, 0.01)
        self.release = spin(0.02, 5, 0.05)
        self.hold = spin(0, 3, 0.05)
        dbox = QGroupBox("Ducking (musique baissée sous la voix)")
        df = QFormLayout(dbox)
        df.addRow(self.duck_on)
        df.addRow("Atténuation", self.depth)
        df.addRow("Seuil de détection voix", self.thresh)
        df.addRow("Attaque", self.attack)
        df.addRow("Relâchement", self.release)
        df.addRow("Maintien", self.hold)

        self.mgain = spin(-24, 12, 0.5, 1, " dB")
        self.limiter = QCheckBox("Limiteur anti-saturation")
        self.ceiling = spin(-12, 0, 0.1, 1, " dBFS")
        self.normalize = QCheckBox("Normaliser la crête au plafond")
        self.anticlick = spin(0, 20, 0.5, 1, " ms")
        mbox = QGroupBox("Sortie (master)")
        mf = QFormLayout(mbox)
        mf.addRow("Gain master", self.mgain)
        mf.addRow(self.limiter)
        mf.addRow("Plafond", self.ceiling)
        mf.addRow(self.normalize)
        mf.addRow("Anti-clic aux bords des clips", self.anticlick)

        self.sr = QComboBox()
        for v in (22050, 32000, 44100, 48000, 96000):
            self.sr.addItem(f"{v} Hz", v)
        self.ch = QComboBox()
        self.ch.addItem("Stéréo", 2)
        self.ch.addItem("Mono", 1)
        pbox = QGroupBox("Format du projet")
        pf = QFormLayout(pbox)
        pf.addRow("Fréquence", self.sr)
        pf.addRow("Canaux", self.ch)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setStyleSheet("color:#8C96A8;")
        pf.addRow(self.info)

        body = QWidget()
        v = QVBoxLayout(body)
        v.addWidget(dbox)
        v.addWidget(mbox)
        v.addWidget(pbox)
        v.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        self.duck_on.toggled.connect(lambda x: self._set("ducking", "enabled", x))
        for w, attr in ((self.depth, "depth_db"), (self.thresh, "threshold_db"), (self.attack, "attack"),
                        (self.release, "release"), (self.hold, "hold")):
            w.valueChanged.connect(lambda val, a=attr: self._set("ducking", a, val))
        self.mgain.valueChanged.connect(lambda x: self._set("master", "gain_db", x))
        self.limiter.toggled.connect(lambda x: self._set("master", "limiter", x))
        self.ceiling.valueChanged.connect(lambda x: self._set("master", "ceiling_db", x))
        self.normalize.toggled.connect(lambda x: self._set("master", "normalize", x))
        self.anticlick.valueChanged.connect(lambda x: self._set("master", "anti_click_ms", x))
        self.sr.currentIndexChanged.connect(lambda i: self._set_format("sample_rate", self.sr.itemData(i)))
        self.ch.currentIndexChanged.connect(lambda i: self._set_format("channels", self.ch.itemData(i)))
        self.refresh()

    def refresh(self) -> None:
        p = self.editor.project
        self._updating = True
        try:
            d, m = p.ducking, p.master
            self.duck_on.setChecked(d.enabled)
            self.depth.setValue(d.depth_db)
            self.thresh.setValue(d.threshold_db)
            self.attack.setValue(d.attack)
            self.release.setValue(d.release)
            self.hold.setValue(d.hold)
            self.mgain.setValue(m.gain_db)
            self.limiter.setChecked(m.limiter)
            self.ceiling.setValue(m.ceiling_db)
            self.normalize.setChecked(m.normalize)
            self.anticlick.setValue(m.anti_click_ms)
            idx = self.sr.findData(p.sample_rate)
            self.sr.setCurrentIndex(idx if idx >= 0 else 3)
            self.ch.setCurrentIndex(0 if p.channels == 2 else 1)
            n = sum(len(t.clips) for t in p.tracks)
            self.info.setText(f"{len(p.tracks)} piste(s), {n} clip(s), durée {fmt_time(p.duration)}")
        finally:
            self._updating = False

    def _set(self, group, attr, value):
        if self._updating:
            return
        obj = getattr(self.editor.project, group)
        if getattr(obj, attr) == value:
            return
        self.editor.checkpoint("Réglage de mixage", coalesce=f"{group}:{attr}")
        setattr(obj, attr, value)
        self.editor.notify_changed(rebuild=False)

    def _set_format(self, attr, value):
        if self._updating:
            return
        p = self.editor.project
        if getattr(p, attr) == value:
            return
        self.editor.checkpoint("Format du projet")
        setattr(p, attr, value)
        self.editor.library.ensure_format(p.sample_rate, p.channels)
        self.editor.notify_changed()


# =========================================================================== dialogues

class ExportDialog(QDialog):
    def __init__(self, parent, default_path: str):
        super().__init__(parent)
        self.setWindowTitle("Exporter le mixage")
        self.setMinimumWidth(520)
        self.path = QLineEdit(default_path)
        browse = QPushButton("Parcourir…")
        browse.clicked.connect(self._browse)
        prow = QHBoxLayout()
        prow.addWidget(self.path, 1)
        prow.addWidget(browse)

        self.r_wav = QRadioButton("WAV (sans perte, pour la vidéo)")
        self.r_mp3 = QRadioButton("MP3 (diffusion)")
        self.r_both = QRadioButton("WAV + MP3")
        self.r_wav.setChecked(True)
        grp = QButtonGroup(self)
        for r in (self.r_wav, self.r_mp3, self.r_both):
            grp.addButton(r)
        self.depth = QComboBox()
        self.depth.addItem("24 bits (recommandé)", "pcm24")
        self.depth.addItem("16 bits (CD)", "pcm16")
        self.depth.addItem("32 bits flottant", "float32")
        self.bitrate = QComboBox()
        for b in (128, 192, 256, 320):
            self.bitrate.addItem(f"{b} kbit/s", b)
        self.bitrate.setCurrentIndex(1)
        self.overwrite = QCheckBox("Écraser le fichier s'il existe (sinon un suffixe _1, _2… est ajouté)")

        form = QFormLayout()
        form.addRow("Fichier", prow)
        fbox = QVBoxLayout()
        for r in (self.r_wav, self.r_mp3, self.r_both):
            fbox.addWidget(r)
        form.addRow("Format", fbox)
        form.addRow("Profondeur WAV", self.depth)
        form.addRow("Débit MP3", self.bitrate)
        form.addRow(self.overwrite)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Exporter")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v = QVBoxLayout(self)
        v.addLayout(form)
        v.addWidget(bb)

    def _browse(self):
        f, _ = QFileDialog.getSaveFileName(self, "Fichier de sortie", self.path.text(),
                                           "Audio (*.wav *.mp3)")
        if f:
            self.path.setText(f)

    def values(self) -> dict:
        fmt = "wav" if self.r_wav.isChecked() else ("mp3" if self.r_mp3.isChecked() else "both")
        return {"output": self.path.text(), "format": fmt, "bit_depth": self.depth.currentData(),
                "mp3_bitrate": self.bitrate.currentData(), "overwrite": self.overwrite.isChecked()}


class MusicLoopDialog(QDialog):
    """Paramètres de la musique bouclée (début / fin sur la timeline, zone de la source)."""

    def __init__(self, parent, editor: "MixerEditor", track_id: str | None):
        super().__init__(parent)
        self.editor = editor
        self.setWindowTitle("Répéter la musique pour couvrir les voix")
        p = editor.project
        self.track = QComboBox()
        for t in p.tracks:
            if t.clips and not t.kind.is_voice:
                self.track.addItem(f"{t.name} ({t.kind.label})", t.id)
        if track_id:
            i = self.track.findData(track_id)
            if i >= 0:
                self.track.setCurrentIndex(i)
        voice_end = p.voice_end()
        self.start = spin(0, 36000)
        self.end = spin(0, 36000)
        self.end.setValue(voice_end + 2.0 if voice_end else 30.0)
        self.src_in = spin(0, 36000)
        self.src_out = spin(0, 36000)
        self.src_out.setSpecialValueText("fin du fichier")
        self.fi = spin(0, 30, 0.1)
        self.fi.setValue(1.5)
        self.fo = spin(0, 30, 0.1)
        self.fo.setValue(3.0)
        self.xf = spin(0, 2, 0.01)
        self.xf.setValue(0.08)
        self.info = QLabel(f"Fin de la dernière voix : {fmt_time(voice_end)}")
        self.info.setStyleSheet("color:#8C96A8;")
        form = QFormLayout()
        form.addRow("Piste", self.track)
        form.addRow("Début sur la timeline", self.start)
        form.addRow("Fin sur la timeline", self.end)
        form.addRow("Point de départ dans la musique", self.src_in)
        form.addRow("Point de fin dans la musique", self.src_out)
        form.addRow("Fondu d'entrée", self.fi)
        form.addRow("Fondu de sortie", self.fo)
        form.addRow("Fondu entre répétitions", self.xf)
        form.addRow(self.info)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v = QVBoxLayout(self)
        v.addLayout(form)
        v.addWidget(bb)
        self.track.currentIndexChanged.connect(self._load_track)
        self._load_track()

    def _load_track(self):
        tid = self.track.currentData()
        if not tid:
            return
        t = self.editor.project.track(tid)
        c = t.sorted_clips()[0]
        self.src_in.setValue(c.in_point)
        self.src_out.setValue(c.loop_end or 0.0)
        self.src_out.setMaximum(c.source_duration or 36000)
        self.start.setValue(c.start)

    def values(self) -> dict | None:
        tid = self.track.currentData()
        if not tid:
            return None
        return {
            "track_id": tid, "start": self.start.value(), "end": self.end.value(),
            "source_in": self.src_in.value(), "source_out": self.src_out.value() or None,
            "fade_in": self.fi.value(), "fade_out": self.fo.value(), "loop_crossfade": self.xf.value(),
        }
