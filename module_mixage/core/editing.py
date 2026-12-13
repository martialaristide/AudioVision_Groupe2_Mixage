"""Opérations de montage sur un projet.

Ces fonctions sont utilisées à la fois par l'interface graphique et par
l'API (:mod:`module_mixage.api`). Elles modifient le projet en mémoire et
ne touchent jamais aux fichiers audio sources.
"""

from __future__ import annotations

import copy
from pathlib import Path

from .audio_io import AudioLibrary
from .engine import to_samples
from .errors import ProjectError
from .models import Clip, Project, Track, TrackKind, new_id

#: Durée minimale d'un clip après découpe (s).
MIN_CLIP = 0.01


# --------------------------------------------------------------------------- ajout

def add_clip(project: Project, track: Track, path: str, library: AudioLibrary,
             start: float | None = None, name: str | None = None) -> Clip:
    """Ajoute un fichier audio sur une piste.

    Si ``start`` est ``None``, le clip est placé **juste après** le dernier clip
    de la piste, à l'échantillon près (assemblage sans silence).
    """
    library.ensure_format(project.sample_rate, project.channels)
    src = library.get(path)
    sr = project.sample_rate
    dur = src.frames / sr
    if start is None:
        start = _sample_aligned_end(track, sr)
    clip = Clip(source=str(Path(path).resolve()), duration=dur, start=max(0.0, start),
                name=name or Path(path).stem, source_duration=dur)
    track.clips.append(clip)
    return clip


def _sample_aligned_end(track: Track, sr: int) -> float:
    end = max((to_samples(c.start, sr) + to_samples(c.duration, sr) for c in track.clips), default=0)
    return end / sr


def duplicate_clip(project: Project, clip_id: str, start: float | None = None) -> Clip:
    track, clip = project.find_clip(clip_id)
    new = copy.deepcopy(clip)
    new.id = new_id("clip")
    new.start = clip.end if start is None else start
    new.name = f"{clip.name} (copie)"
    track.clips.append(new)
    return new


# --------------------------------------------------------------------------- édition

def split_clip(project: Project, clip_id: str, at: float) -> tuple[Clip, Clip]:
    """Coupe un clip en deux à la position timeline ``at`` (s)."""
    track, clip = project.find_clip(clip_id)
    sr = project.sample_rate
    rel = (to_samples(at, sr) - to_samples(clip.start, sr)) / sr
    if rel < MIN_CLIP or rel > clip.duration - MIN_CLIP:
        raise ProjectError("La position de coupe doit se trouver à l'intérieur du clip.")
    right = copy.deepcopy(clip)
    right.id = new_id("clip")
    right.start = clip.start + rel
    right.duration = clip.duration - rel
    right.fade_in = 0.0
    right.name = f"{clip.name} (2)" if not clip.name.endswith(")") else clip.name
    if not clip.loop:
        right.in_point = clip.in_point + rel
    else:
        # clip bouclé : même zone de boucle, lecture reprise là où la coupe a eu lieu
        right.loop_offset = clip.loop_offset + rel
    clip.duration = rel
    clip.fade_out = 0.0
    track.clips.append(right)
    return clip, right


def move_clip(project: Project, clip_id: str, new_start: float, new_track_id: str | None = None) -> Clip:
    """Déplace un clip dans le temps et, éventuellement, vers une autre piste."""
    track, clip = project.find_clip(clip_id)
    clip.start = max(0.0, float(new_start))
    if new_track_id and new_track_id != track.id:
        dest = project.track(new_track_id)
        track.clips.remove(clip)
        dest.clips.append(clip)
    return clip


def delete_clip(project: Project, clip_id: str, ripple: bool = False) -> Clip:
    """Supprime un clip. Avec ``ripple``, les clips suivants reculent pour refermer le trou."""
    track, clip = project.find_clip(clip_id)
    track.clips.remove(clip)
    if ripple:
        for c in track.clips:
            if c.start >= clip.end - 1e-9:
                c.start = max(0.0, c.start - clip.duration)
    return clip


def trim_clip(project: Project, clip_id: str, new_start: float | None = None,
              new_end: float | None = None) -> Clip:
    """Raccourcit / rallonge un clip par la gauche (``new_start``) ou la droite (``new_end``)."""
    _, clip = project.find_clip(clip_id)
    if new_start is not None:
        delta = new_start - clip.start
        delta = max(delta, -clip.in_point if not clip.loop else -clip.start)
        delta = min(delta, clip.duration - MIN_CLIP)
        clip.start += delta
        clip.duration -= delta
        if not clip.loop:
            clip.in_point += delta
        else:
            clip.loop_offset = max(0.0, clip.loop_offset + delta)
        clip.start = max(0.0, clip.start)
    if new_end is not None:
        dur = new_end - clip.start
        dur = max(MIN_CLIP, min(dur, clip.max_duration()))
        clip.duration = dur
    clip.fade_in = min(clip.fade_in, clip.duration)
    clip.fade_out = min(clip.fade_out, clip.duration - clip.fade_in)
    return clip


def set_fades(project: Project, clip_id: str, fade_in: float | None = None,
              fade_out: float | None = None, curve: str | None = None) -> Clip:
    _, clip = project.find_clip(clip_id)
    if fade_in is not None:
        clip.fade_in = max(0.0, min(float(fade_in), clip.duration))
    if fade_out is not None:
        clip.fade_out = max(0.0, min(float(fade_out), clip.duration - clip.fade_in))
    if curve is not None:
        clip.fade_curve = curve
    clip.validate()
    return clip


# --------------------------------------------------------------------------- assemblage

def assemble(project: Project, track_id: str, order: list[str] | None = None,
             start: float = 0.0, gap: float = 0.0) -> list[Clip]:
    """Place les clips d'une piste bout à bout, dans l'ordre donné.

    Les positions sont calculées **en échantillons** : la fin d'un clip
    coïncide exactement avec le début du suivant, sans silence involontaire.
    ``gap`` permet d'ajouter volontairement un silence (s) entre les clips.
    """
    track = project.track(track_id)
    sr = project.sample_rate
    clips = [track.clip(i) for i in order] if order else track.sorted_clips()
    if order and len(set(order)) != len(order):
        raise ProjectError("L'ordre d'assemblage contient des doublons.")
    pos = to_samples(start, sr)
    gap_s = to_samples(gap, sr)
    for c in clips:
        c.start = pos / sr
        pos += to_samples(c.duration, sr) + gap_s
    return clips


def crossfade(project: Project, clip_a_id: str, clip_b_id: str, duration: float,
              curve: str = "equal_power") -> tuple[Clip, Clip]:
    """Transition (fondu enchaîné) : B est avancé pour chevaucher la fin de A.

    La fin de A descend pendant que le début de B monte, sur ``duration``
    secondes, avec une courbe à puissance constante par défaut (pas de creux
    de volume). Les clips situés après B sur la même piste reculent d'autant,
    ce qui conserve l'enchaînement sans silence.
    """
    ta, a = project.find_clip(clip_a_id)
    tb, b = project.find_clip(clip_b_id)
    if ta is not tb:
        raise ProjectError("Un fondu enchaîné se fait entre deux clips de la même piste.")
    duration = float(min(duration, a.duration * 0.5, b.duration * 0.5))
    if duration <= 0:
        raise ProjectError("Durée de fondu enchaîné invalide.")
    sr = project.sample_rate
    new_b_start = (to_samples(a.start, sr) + to_samples(a.duration, sr) - to_samples(duration, sr)) / sr
    shift = b.start - new_b_start
    old_b_start = b.start
    for c in ta.clips:
        if c is not b and c.start > old_b_start + 1e-9:
            c.start = max(0.0, c.start - shift)
    b.start = new_b_start
    a.fade_out, b.fade_in = duration, duration
    a.fade_curve = b.fade_curve = curve
    return a, b


def fit_music_to_voices(project: Project, track_id: str, start: float = 0.0, end: float | None = None,
                        source_in: float | None = None, source_out: float | None = None,
                        fade_in: float = 1.0, fade_out: float = 2.0, tail: float = 1.0,
                        loop_crossfade: float = 0.08) -> Clip:
    """Répète la musique de fond pour couvrir la durée des voix.

    - ``start`` / ``end`` : début et fin de la musique sur la timeline
      (par défaut : de 0 jusqu'à la fin de la dernière voix + ``tail``).
    - ``source_in`` / ``source_out`` : portion du fichier musical à boucler
      (point de départ et fin réglables).
    Le premier clip de la piste sert de source ; les autres clips sont retirés.
    """
    track = project.track(track_id)
    if not track.clips:
        raise ProjectError("La piste musique ne contient aucun fichier.")
    base = track.sorted_clips()[0]
    if end is None:
        voice_end = project.voice_end()
        if voice_end <= 0:
            raise ProjectError("Aucune voix dans le projet : indiquez explicitement la fin de la musique.")
        end = voice_end + tail
    if end <= start:
        raise ProjectError("La fin de la musique doit être après son début.")
    src_in = base.in_point if source_in is None else max(0.0, source_in)
    src_out = source_out if source_out is not None else (base.loop_end or base.source_duration or None)
    if src_out is not None and base.source_duration:
        src_out = min(src_out, base.source_duration)
    if src_out is not None and src_out - src_in < 0.1:
        raise ProjectError("La zone de musique à répéter est trop courte (minimum 0,1 s).")
    base.start, base.in_point, base.duration = float(start), float(src_in), float(end - start)
    base.loop, base.loop_end, base.loop_crossfade = True, src_out, loop_crossfade
    base.loop_offset = 0.0
    base.fade_in, base.fade_out = min(fade_in, base.duration / 2), min(fade_out, base.duration / 2)
    track.clips = [base]
    return base


def ensure_default_tracks(project: Project) -> None:
    """Crée les quatre pistes standards (voix principale, secondaire, musique, ambiance)."""
    existing = {t.kind for t in project.tracks}
    for kind in (TrackKind.VOIX_PRINCIPALE, TrackKind.VOIX_SECONDAIRE, TrackKind.MUSIQUE, TrackKind.AMBIANCE):
        if kind not in existing:
            project.add_track(kind.label, kind, volume_db=-8.0 if kind == TrackKind.MUSIQUE else
                              (-14.0 if kind == TrackKind.AMBIANCE else 0.0))


def snap_time(project: Project, t: float, exclude_clip: str | None = None,
              tolerance: float = 0.05, extra: list[float] | None = None) -> float:
    """Aimantation : ramène ``t`` sur le bord de clip le plus proche (ou 0) s'il est assez près."""
    points = [0.0] + list(extra or [])
    for _, c in project.iter_clips():
        if c.id != exclude_clip:
            points += [c.start, c.end]
    best = min(points, key=lambda p: abs(p - t))
    return best if abs(best - t) <= tolerance else t
