"""Timeline multipiste : règle temporelle + zone des clips (formes d'onde, fondus, boucles).

Interactions sur un clip :

- glisser le corps          : déplacer (dans le temps et vers une autre piste), avec aimantation
- glisser un bord           : raccourcir / rallonger (« trim »)
- glisser une poignée ◆     : régler le fondu entrant / sortant
- clic droit                : menu (couper, supprimer, dupliquer, fondus, boucle...)
- double-clic               : ouvrir les propriétés du clip
- Ctrl + molette            : zoom centré sur la souris
- glisser-déposer de fichiers depuis l'explorateur : import à l'endroit visé
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QCursor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtCore import QLineF
from PySide6.QtWidgets import QWidget

from ..core import editing
from ..core.audio_io import PEAK_BLOCK, SUPPORTED_EXTENSIONS
from ..core.errors import MixageError
from ..core.models import Clip, Track
from . import theme

if TYPE_CHECKING:  # pragma: no cover
    from .editor import MixerEditor

TRACK_H = 96
RULER_H = 30
TITLE_H = 17
EDGE = 6
HANDLE = 6


def fmt_time(t: float, precise: bool = True) -> str:
    t = max(0.0, t)
    m, s = divmod(t, 60)
    return f"{int(m):02d}:{s:06.3f}" if precise else f"{int(m):02d}:{int(s):02d}"


def tick_step(pps: float, min_px: float = 80) -> float:
    for step in (0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600):
        if step * pps >= min_px:
            return step
    return 1200.0


def _fade_env(t: np.ndarray, clip: Clip) -> np.ndarray:
    """Enveloppe de fondu (pour l'affichage), mêmes courbes que le moteur."""
    env = np.ones_like(t)

    def curve(x):
        x = np.clip(x, 0, 1)
        c = clip.fade_curve
        if c == "linear":
            return x
        if c == "equal_power":
            return np.sin(x * np.pi / 2)
        if c == "logarithmic":
            return (10 ** (3 * x) - 1) / 999
        return 0.5 - 0.5 * np.cos(np.pi * x)

    if clip.fade_in > 0:
        m = t < clip.fade_in
        env[m] *= curve(t[m] / clip.fade_in)
    if clip.fade_out > 0:
        m = t > clip.duration - clip.fade_out
        env[m] *= curve((clip.duration - t[m]) / clip.fade_out)
    return env


# =========================================================================== règle

class Ruler(QWidget):
    """Graduation temporelle ; clic / glisser = déplacer la tête de lecture."""

    seek = Signal(float)

    def __init__(self, editor: "MixerEditor"):
        super().__init__()
        self.editor = editor
        self.offset = 0
        self.setFixedHeight(RULER_H)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_offset(self, x: int) -> None:
        self.offset = x
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#1A1D22"))
        pps = self.editor.pps
        step = tick_step(pps)
        minor = step / 5
        t0 = self.offset / pps
        t1 = (self.offset + self.width()) / pps
        p.setFont(QFont(self.font().family(), 8))
        k = int(np.floor(t0 / minor))
        while k * minor <= t1:
            t = k * minor
            x = t * pps - self.offset
            major = abs((t / step) - round(t / step)) < 1e-6
            p.setPen(QPen(theme.TEXT_DIM if major else theme.GRID_STRONG, 1))
            p.drawLine(QPointF(x, RULER_H - (12 if major else 5)), QPointF(x, RULER_H))
            if major:
                p.setPen(theme.TEXT)
                p.drawText(QPointF(x + 3, 12), fmt_time(t, step < 1) if step < 1 else fmt_time(t, False))
            k += 1
        # tête de lecture
        x = self.editor.playhead * pps - self.offset
        p.setBrush(theme.PLAYHEAD)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPolygon(QPolygonF([QPointF(x - 6, RULER_H - 10), QPointF(x + 6, RULER_H - 10), QPointF(x, RULER_H)]))
        p.setPen(QPen(theme.GRID, 1))
        p.drawLine(0, RULER_H - 1, self.width(), RULER_H - 1)

    def mousePressEvent(self, e):
        self.seek.emit(max(0.0, (e.position().x() + self.offset) / self.editor.pps))

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.MouseButton.LeftButton:
            self.mousePressEvent(e)


# =========================================================================== canevas

class TimelineCanvas(QWidget):
    """Zone de dessin des pistes et des clips."""

    zoomRequested = Signal(float, float)   # facteur, temps sous la souris

    def __init__(self, editor: "MixerEditor"):
        super().__init__()
        self.editor = editor
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self._drag: dict | None = None
        self._drop_hint: tuple[int, float] | None = None
        self.viewport_size = (800, 400)

    # ------------------------------------------------------------------ géométrie
    @property
    def project(self):
        return self.editor.project

    def update_size(self) -> None:
        pps = self.editor.pps
        vw, vh = self.viewport_size
        w = max(vw, int((self.project.duration + 30) * pps))
        h = max(vh, len(self.project.tracks) * TRACK_H + TRACK_H // 2)
        self.setFixedSize(w, h)
        self.update()

    def track_index_at(self, y: float) -> int:
        return int(y // TRACK_H)

    def clip_rect(self, ti: int, clip: Clip) -> QRectF:
        pps = self.editor.pps
        return QRectF(clip.start * pps, ti * TRACK_H + 4, max(2.0, clip.duration * pps), TRACK_H - 8)

    def hit(self, pos: QPointF) -> tuple[Track | None, Clip | None, str]:
        ti = self.track_index_at(pos.y())
        if not (0 <= ti < len(self.project.tracks)):
            return None, None, ""
        track = self.project.tracks[ti]
        pps = self.editor.pps
        # parcours inverse : le clip dessiné au-dessus est prioritaire
        for clip in sorted(track.clips, key=lambda c: c.start, reverse=True):
            r = self.clip_rect(ti, clip)
            if not r.adjusted(-EDGE, 0, EDGE, 0).contains(pos):
                continue
            x, y = pos.x(), pos.y()
            if y <= r.top() + TITLE_H:
                hx_in = r.left() + clip.fade_in * pps
                hx_out = r.right() - clip.fade_out * pps
                if abs(x - hx_in) <= HANDLE + 2:
                    return track, clip, "fade_in"
                if abs(x - hx_out) <= HANDLE + 2:
                    return track, clip, "fade_out"
            if abs(x - r.left()) <= EDGE and r.width() > 3 * EDGE:
                return track, clip, "trim_l"
            if abs(x - r.right()) <= EDGE and r.width() > 3 * EDGE:
                return track, clip, "trim_r"
            if r.contains(pos):
                return track, clip, "body"
        return track, None, ""

    # ------------------------------------------------------------------ dessin
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        vis = event.rect()
        p.fillRect(vis, theme.BG)
        pps = self.editor.pps
        tracks = self.project.tracks
        for i, t in enumerate(tracks):
            lane = QRectF(vis.left(), i * TRACK_H, vis.width(), TRACK_H)
            col = theme.LANE_A if i % 2 == 0 else theme.LANE_B
            if t.id == self.editor.current_track_id:
                col = col.lighter(112)
            p.fillRect(lane, col)
        # grille
        step = tick_step(pps)
        t0, t1 = vis.left() / pps, vis.right() / pps
        k = int(np.floor(t0 / step))
        p.setPen(QPen(theme.GRID, 1))
        while k * step <= t1:
            x = k * step * pps
            p.drawLine(QPointF(x, vis.top()), QPointF(x, vis.bottom()))
            k += 1
        for i in range(len(tracks) + 1):
            p.setPen(QPen(theme.GRID_STRONG, 1))
            p.drawLine(QPointF(vis.left(), i * TRACK_H), QPointF(vis.right(), i * TRACK_H))
        # clips
        for i, t in enumerate(tracks):
            color = theme.KIND_COLORS[t.kind]
            for clip in t.sorted_clips():
                r = self.clip_rect(i, clip)
                if r.right() < vis.left() or r.left() > vis.right():
                    continue
                self._paint_clip(p, r, clip, t, color, vis.left(), vis.right())
        # indication de dépôt
        if self._drop_hint:
            ti, tm = self._drop_hint
            p.setPen(QPen(QColor("#88C0D0"), 2, Qt.PenStyle.DashLine))
            p.drawRect(QRectF(tm * pps, ti * TRACK_H + 2, 120, TRACK_H - 4))
        # tête de lecture
        x = self.editor.playhead * pps
        p.setPen(QPen(theme.PLAYHEAD, 1.5))
        p.drawLine(QPointF(x, vis.top()), QPointF(x, vis.bottom()))
        if not tracks:
            p.setPen(theme.TEXT_DIM)
            p.drawText(self.rect().adjusted(0, 40, 0, 0), Qt.AlignmentFlag.AlignHCenter,
                       "Glissez des fichiers audio ici ou utilisez « Importer »")

    def _paint_clip(self, p: QPainter, r: QRectF, clip: Clip, track: Track, color: QColor, vx0: float, vx1: float):
        selected = clip.id == self.editor.selected_clip_id
        dim = clip.muted or track.mute
        base = QColor(color)
        if dim:
            base = QColor("#6b717d")
        body = QColor(base)
        body.setAlpha(55)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(body)
        p.drawRoundedRect(r, 4, 4)
        title = QColor(base)
        title.setAlpha(150)
        p.setBrush(title)
        p.drawRoundedRect(QRectF(r.left(), r.top(), r.width(), TITLE_H), 4, 4)
        # forme d'onde
        wave_r = QRectF(r.left(), r.top() + TITLE_H + 2, r.width(), r.height() - TITLE_H - 4)
        self._paint_waveform(p, wave_r, clip, base, vx0, vx1)
        # repères de boucle
        if clip.loop:
            self._paint_loop_marks(p, r, clip)
        # fondus
        pps = self.editor.pps
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        shade = QColor(0, 0, 0, 90)
        if clip.fade_in > 0:
            w = clip.fade_in * pps
            path = QPainterPath(QPointF(r.left(), r.top() + TITLE_H))
            path.lineTo(r.left() + w, r.top() + TITLE_H)
            path.lineTo(r.left(), r.bottom())
            path.closeSubpath()
            p.fillPath(path, shade)
            p.setPen(QPen(QColor(255, 255, 255, 160), 1))
            p.drawLine(QPointF(r.left(), r.bottom()), QPointF(r.left() + w, r.top() + TITLE_H))
        if clip.fade_out > 0:
            w = clip.fade_out * pps
            path = QPainterPath(QPointF(r.right(), r.top() + TITLE_H))
            path.lineTo(r.right() - w, r.top() + TITLE_H)
            path.lineTo(r.right(), r.bottom())
            path.closeSubpath()
            p.fillPath(path, shade)
            p.setPen(QPen(QColor(255, 255, 255, 160), 1))
            p.drawLine(QPointF(r.right() - w, r.top() + TITLE_H), QPointF(r.right(), r.bottom()))
        # poignées de fondu
        p.setPen(QPen(QColor("#1B1E24"), 1))
        p.setBrush(QColor("#ECEFF4"))
        for hx in (r.left() + clip.fade_in * pps, r.right() - clip.fade_out * pps):
            cy = r.top() + TITLE_H / 2
            p.drawPolygon(QPolygonF([QPointF(hx, cy - 5), QPointF(hx + 5, cy), QPointF(hx, cy + 5), QPointF(hx - 5, cy)]))
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        # nom
        p.setPen(QColor("#111318"))
        f = QFont(self.font().family(), 8)
        f.setBold(True)
        p.setFont(f)
        label = clip.name + ("  ⟳" if clip.loop else "") + ("  (muet)" if clip.muted else "")
        if clip.gain_db:
            label += f"  {clip.gain_db:+.1f} dB"
        p.drawText(QRectF(r.left() + 10, r.top(), max(0, r.width() - 20), TITLE_H),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)
        # contour
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(theme.SELECTION if selected else base.darker(130), 2 if selected else 1))
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)

    def _paint_waveform(self, p: QPainter, r: QRectF, clip: Clip, color: QColor, vx0: float, vx1: float):
        try:
            src = self.editor.library.get(clip.source)
        except MixageError:
            p.setPen(QColor("#ff6b6b"))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, "Fichier introuvable")
            return
        pps = self.editor.pps
        sr = self.project.sample_rate
        x0 = int(max(r.left(), vx0))
        x1 = int(min(r.right(), vx1))
        if x1 <= x0:
            return
        cols = np.arange(x0, x1 + 1, dtype=np.float64)
        t_rel = (cols - r.left()) / pps
        nb = src.peaks_min.shape[0]
        if clip.loop:
            region_end = (clip.loop_end if clip.loop_end else src.frames / sr)
            region = max(1e-3, region_end - clip.in_point)
            xf = min(clip.loop_crossfade, region / 4)
            period = max(1e-3, region - xf)
            src_t = clip.in_point + np.mod(t_rel + clip.loop_offset, period)
            valid = np.ones_like(src_t, dtype=bool)
        else:
            src_t = clip.in_point + t_rel
            valid = src_t < src.frames / sr
        idx = np.clip((src_t * sr / PEAK_BLOCK).astype(np.int64), 0, nb)
        pmin = np.append(src.peaks_min, 0.0)
        pmax = np.append(src.peaks_max, 0.0)
        ext = np.append(idx, min(nb, idx[-1] + max(1, int(sr / pps / PEAK_BLOCK))))
        mins = np.minimum.reduceat(pmin, ext)[:-1]
        maxs = np.maximum.reduceat(pmax, ext)[:-1]
        g = 10 ** (clip.gain_db / 20) * _fade_env(t_rel, clip)
        mins = np.clip(mins * g, -1, 1) * valid
        maxs = np.clip(maxs * g, -1, 1) * valid
        mid = r.center().y()
        h2 = r.height() / 2 - 1
        wave = QColor(color)
        wave.setAlpha(230)
        p.setPen(QPen(wave, 1))
        lines = [QLineF(x, mid - mx * h2, x, mid - mn * h2) for x, mn, mx in zip(cols, mins, maxs)]
        p.drawLines(lines)
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        p.drawLine(QPointF(x0, mid), QPointF(x1, mid))

    def _paint_loop_marks(self, p: QPainter, r: QRectF, clip: Clip):
        pps = self.editor.pps
        sr = self.project.sample_rate
        try:
            src = self.editor.library.get(clip.source)
        except MixageError:
            return
        region_end = clip.loop_end if clip.loop_end else src.frames / sr
        region = region_end - clip.in_point
        period = region - min(clip.loop_crossfade, region / 4)
        if period * pps < 6:
            return
        p.setPen(QPen(QColor(255, 255, 255, 90), 1, Qt.PenStyle.DashLine))
        k = 1
        first = period - (clip.loop_offset % period)
        t = first
        while t < clip.duration:
            x = r.left() + t * pps
            p.drawLine(QPointF(x, r.top() + TITLE_H), QPointF(x, r.bottom()))
            t += period
            k += 1

    # ------------------------------------------------------------------ souris
    def mousePressEvent(self, e):
        pos = e.position()
        track, clip, zone = self.hit(pos)
        ed = self.editor
        if track is not None:
            ed.set_current_track(track.id)
        if e.button() == Qt.MouseButton.RightButton:
            if clip:
                ed.select_clip(clip.id)
                ed.show_clip_menu(clip.id, e.globalPosition().toPoint(), pos.x() / ed.pps)
            return
        if e.button() != Qt.MouseButton.LeftButton:
            return
        if clip is None:
            ed.select_clip(None)
            ed.seek(max(0.0, pos.x() / ed.pps))
            self._drag = {"mode": "scrub"}
            return
        ed.select_clip(clip.id)
        self._drag = {
            "mode": zone, "clip": clip.id, "x": pos.x(), "y": pos.y(), "done": False,
            "orig": (clip.start, clip.in_point, clip.duration, clip.fade_in, clip.fade_out, clip.loop_offset),
        }

    def mouseMoveEvent(self, e):
        pos = e.position()
        d = self._drag
        if d is None or not (e.buttons() & Qt.MouseButton.LeftButton):
            _, clip, zone = self.hit(pos)
            shape = {
                "trim_l": Qt.CursorShape.SizeHorCursor, "trim_r": Qt.CursorShape.SizeHorCursor,
                "fade_in": Qt.CursorShape.PointingHandCursor, "fade_out": Qt.CursorShape.PointingHandCursor,
                "body": Qt.CursorShape.OpenHandCursor,
            }.get(zone, Qt.CursorShape.ArrowCursor)
            self.setCursor(QCursor(shape))
            return
        ed = self.editor
        if d["mode"] == "scrub":
            ed.seek(max(0.0, pos.x() / ed.pps))
            return
        dx = pos.x() - d["x"]
        if not d["done"]:
            if abs(dx) < 3 and abs(pos.y() - d["y"]) < 8:
                return
            ed.checkpoint({"body": "Déplacer le clip", "trim_l": "Raccourcir le clip", "trim_r": "Raccourcir le clip",
                           "fade_in": "Fondu entrant", "fade_out": "Fondu sortant"}[d["mode"]])
            d["done"] = True
        try:
            track, clip = self.project.find_clip(d["clip"])
        except MixageError:
            self._drag = None
            return
        s0, in0, dur0, fi0, fo0, lo0 = d["orig"]
        dt = dx / ed.pps
        tol = 8 / ed.pps if ed.snap_enabled else 0.0
        extra = [ed.playhead]
        if d["mode"] == "body":
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            ns = max(0.0, s0 + dt)
            if tol:
                a = editing.snap_time(self.project, ns, clip.id, tol, extra)
                b = editing.snap_time(self.project, ns + dur0, clip.id, tol, extra) - dur0
                cand = [c for c in (a, b) if c != ns and c >= 0]
                if cand:
                    ns = min(cand, key=lambda c: abs(c - ns))
            ti = max(0, min(len(self.project.tracks) - 1, self.track_index_at(pos.y())))
            editing.move_clip(self.project, clip.id, ns, self.project.tracks[ti].id)
        else:
            clip.start, clip.in_point, clip.duration, clip.fade_in, clip.fade_out, clip.loop_offset = d["orig"]
            if d["mode"] == "trim_l":
                ns = s0 + dt
                if tol:
                    ns = editing.snap_time(self.project, ns, clip.id, tol, extra)
                editing.trim_clip(self.project, clip.id, new_start=ns)
            elif d["mode"] == "trim_r":
                ne = s0 + dur0 + dt
                if tol:
                    ne = editing.snap_time(self.project, ne, clip.id, tol, extra)
                editing.trim_clip(self.project, clip.id, new_end=ne)
            elif d["mode"] == "fade_in":
                clip.fade_in = float(np.clip(fi0 + dt, 0, dur0 - fo0))
            elif d["mode"] == "fade_out":
                clip.fade_out = float(np.clip(fo0 - dt, 0, dur0 - fi0))
        ed.live_edit()

    def mouseReleaseEvent(self, e):
        d = self._drag
        self._drag = None
        if d and d.get("done"):
            self.editor.notify_changed()
        self.mouseMoveEvent(e)

    def mouseDoubleClickEvent(self, e):
        _, clip, _ = self.hit(e.position())
        if clip:
            self.editor.focus_clip_panel()

    def wheelEvent(self, e):
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            factor = 1.25 if e.angleDelta().y() > 0 else 0.8
            self.zoomRequested.emit(factor, e.position().x() / self.editor.pps)
            e.accept()
        else:
            e.ignore()

    # ------------------------------------------------------------------ glisser-déposer
    @staticmethod
    def _audio_paths(mime) -> list[str]:
        if not mime.hasUrls():
            return []
        out = []
        for u in mime.urls():
            f = u.toLocalFile()
            if f and Path(f).suffix.lower() in SUPPORTED_EXTENSIONS:
                out.append(f)
        return out

    def dragEnterEvent(self, e):
        if self._audio_paths(e.mimeData()):
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if self._audio_paths(e.mimeData()):
            pos = e.position()
            self._drop_hint = (self.track_index_at(pos.y()), max(0.0, pos.x() / self.editor.pps))
            self.update()
            e.acceptProposedAction()

    def dragLeaveEvent(self, e):
        self._drop_hint = None
        self.update()

    def dropEvent(self, e):
        paths = self._audio_paths(e.mimeData())
        self._drop_hint = None
        if paths:
            pos = e.position()
            self.editor.import_files_at(paths, self.track_index_at(pos.y()), max(0.0, pos.x() / self.editor.pps))
            e.acceptProposedAction()
        self.update()
