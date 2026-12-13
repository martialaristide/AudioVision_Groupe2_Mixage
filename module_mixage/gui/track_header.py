"""En-têtes de piste : nom, rôle, volume, panoramique, muet, solo, ducking."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSlider,
    QVBoxLayout, QWidget,
)

from ..core.models import Track, TrackKind
from . import theme
from .timeline import TRACK_H

if TYPE_CHECKING:  # pragma: no cover
    from .editor import MixerEditor

HEADER_W = 260


class TrackHeader(QFrame):
    def __init__(self, editor: "MixerEditor", track: Track):
        super().__init__()
        self.editor = editor
        self.track_id = track.id
        self.setObjectName("trackHeader")
        self.setFixedHeight(TRACK_H)
        self.setFixedWidth(HEADER_W)
        color = theme.KIND_COLORS[track.kind].name()

        bar = QFrame()
        bar.setFixedWidth(5)
        bar.setStyleSheet(f"background:{color}; border-radius:2px;")

        self.name = QLineEdit(track.name)
        self.name.setToolTip("Nom de la piste")
        self.name.editingFinished.connect(self._rename)

        self.kind = QComboBox()
        for k in TrackKind:
            self.kind.addItem(k.label, k.value)
        self.kind.setCurrentIndex(list(TrackKind).index(track.kind))
        self.kind.setToolTip("Rôle de la piste (les voix déclenchent le ducking, la musique et l'ambiance le subissent)")
        self.kind.currentIndexChanged.connect(self._kind)

        self.mute = QPushButton("M")
        self.mute.setCheckable(True)
        self.mute.setChecked(track.mute)
        self.mute.setToolTip("Muet")
        self.mute.setFixedWidth(28)
        self.mute.toggled.connect(lambda v: self._set("mute", v, "Muet"))
        self.solo = QPushButton("S")
        self.solo.setCheckable(True)
        self.solo.setChecked(track.solo)
        self.solo.setToolTip("Solo (n'écouter que cette piste)")
        self.solo.setFixedWidth(28)
        self.solo.toggled.connect(lambda v: self._set("solo", v, "Solo"))
        for b in (self.mute, self.solo):
            b.setStyleSheet("padding:2px; font-weight:bold;")
        delete = QPushButton("✕")
        delete.setStyleSheet("padding:2px;")
        delete.setFixedWidth(28)
        delete.setToolTip("Supprimer la piste")
        delete.clicked.connect(lambda: editor.remove_track(self.track_id))

        self.vol = QSlider(Qt.Orientation.Horizontal)
        self.vol.setRange(-600, 120)
        self.vol.setValue(int(round(track.volume_db * 10)))
        self.vol.setToolTip("Volume de la piste (dB) — double-clic sur la valeur pour revenir à 0 dB")
        self.vol_label = QLabel()
        self.vol_label.setFixedWidth(58)
        self.vol.valueChanged.connect(self._volume)

        self.pan = QSlider(Qt.Orientation.Horizontal)
        self.pan.setRange(-100, 100)
        self.pan.setValue(int(round(track.pan * 100)))
        self.pan.setToolTip("Position stéréo (panoramique) : gauche ← centre → droite")
        self.pan_label = QLabel()
        self.pan_label.setFixedWidth(58)
        self.pan.valueChanged.connect(self._pan)

        self.duck = QCheckBox("Ducking")
        self.duck.setToolTip("Cette piste est baissée automatiquement quand une voix est présente")
        self.duck.setChecked(track.receives_ducking)
        self.duck.setEnabled(not track.kind.is_voice)
        self.duck.toggled.connect(lambda v: self._set("duck", v, "Ducking de piste"))

        row1 = QHBoxLayout()
        row1.addWidget(self.name, 1)
        row1.addWidget(self.mute)
        row1.addWidget(self.solo)
        row1.addWidget(delete)
        row2 = QHBoxLayout()
        row2.addWidget(self.kind, 1)
        row2.addWidget(self.duck)
        row3 = QHBoxLayout()
        row3.addWidget(QLabel("Vol"))
        row3.addWidget(self.vol, 1)
        row3.addWidget(self.vol_label)
        row4 = QHBoxLayout()
        row4.addWidget(QLabel("Pan"))
        row4.addWidget(self.pan, 1)
        row4.addWidget(self.pan_label)
        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        for r in (row1, row2, row3, row4):
            col.addLayout(r)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(4, 4, 6, 4)
        outer.addWidget(bar)
        outer.addLayout(col, 1)
        self._update_labels()

    # ------------------------------------------------------------------
    def _track(self) -> Track | None:
        try:
            return self.editor.project.track(self.track_id)
        except Exception:
            return None

    def mousePressEvent(self, e):
        self.editor.set_current_track(self.track_id)
        super().mousePressEvent(e)

    def set_selected(self, sel: bool) -> None:
        self.setProperty("selected", "true" if sel else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def _update_labels(self):
        self.vol_label.setText(f"{self.vol.value() / 10:+.1f} dB")
        v = self.pan.value()
        self.pan_label.setText("C" if v == 0 else (f"G {-v}" if v < 0 else f"D {v}"))

    def _rename(self):
        t = self._track()
        if t and self.name.text().strip() and self.name.text() != t.name:
            self.editor.checkpoint("Renommer la piste")
            t.name = self.name.text().strip()
            self.editor.notify_changed(rebuild=False)

    def _kind(self, idx):
        t = self._track()
        if not t:
            return
        self.editor.checkpoint("Changer le rôle de la piste")
        t.kind = TrackKind(self.kind.itemData(idx))
        t.duck = None
        self.editor.notify_changed()   # reconstruit (couleur, ducking)

    def _set(self, attr, value, label):
        t = self._track()
        if t and getattr(t, attr) != value:
            self.editor.checkpoint(label)
            setattr(t, attr, bool(value))
            self.editor.notify_changed(rebuild=False)

    def _volume(self, v):
        self._update_labels()
        t = self._track()
        if t:
            self.editor.checkpoint("Volume de piste", coalesce=f"vol:{t.id}")
            t.volume_db = v / 10.0
            self.editor.notify_changed(rebuild=False)

    def _pan(self, v):
        self._update_labels()
        t = self._track()
        if t:
            self.editor.checkpoint("Panoramique", coalesce=f"pan:{t.id}")
            t.pan = v / 100.0
            self.editor.notify_changed(rebuild=False)

    def mouseDoubleClickEvent(self, e):
        # double-clic : volume remis à 0 dB
        self.vol.setValue(0)


class TrackHeaderColumn(QWidget):
    """Colonne verticale des en-têtes (défile avec la timeline)."""

    def __init__(self, editor: "MixerEditor"):
        super().__init__()
        self.editor = editor
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(0)
        self.headers: list[TrackHeader] = []
        self.setFixedWidth(HEADER_W)

    def rebuild(self) -> None:
        for h in self.headers:
            h.setParent(None)
            h.deleteLater()
        self.headers = []
        while self.lay.count():
            self.lay.takeAt(0)
        for t in self.editor.project.tracks:
            h = TrackHeader(self.editor, t)
            h.set_selected(t.id == self.editor.current_track_id)
            self.headers.append(h)
            self.lay.addWidget(h)
        self.lay.addStretch(1)
        self.setMinimumHeight(len(self.headers) * TRACK_H + TRACK_H // 2)

    def refresh_selection(self) -> None:
        for h in self.headers:
            h.set_selected(h.track_id == self.editor.current_track_id)
