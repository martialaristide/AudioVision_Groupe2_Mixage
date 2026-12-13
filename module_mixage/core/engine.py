"""Moteur de rendu (mixage) : transforme un :class:`Project` en signal audio.

Chaîne de traitement ::

    pour chaque piste :
        pour chaque clip :  extraction source -> boucle éventuelle -> gain du clip
                            -> fondus (entrée/sortie) -> micro-fondus anti-clic
                            -> placement à l'échantillon près sur la piste
        volume de piste -> panoramique (loi de balance)
    ducking : enveloppe RMS des pistes « voix » -> gain lissé appliqué aux pistes musique/ambiance
    bus master : somme -> gain master -> normalisation (option) -> limiteur à anticipation

Tout le traitement est vectorisé avec NumPy/SciPy ; il fonctionne sur CPU et
ne dépend d'aucun périphérique audio (rendu « hors ligne »).
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Callable

import numpy as np
from scipy.ndimage import minimum_filter1d, uniform_filter1d

from .audio_io import AudioLibrary
from .errors import MixageError, ProjectError
from .models import Clip, Project, Track

log = logging.getLogger(__name__)

ProgressCallback = Callable[[float, str], None]


class RenderCancelled(MixageError):
    """Rendu interrompu à la demande de l'utilisateur."""


# --------------------------------------------------------------------------- utilitaires

def db_to_gain(db: float) -> float:
    return float(10.0 ** (db / 20.0))


def gain_to_db(g: float) -> float:
    return float(20.0 * np.log10(max(g, 1e-12)))


def to_samples(seconds: float, sr: int) -> int:
    """Conversion secondes -> échantillons (arrondi) utilisée partout dans le moteur."""
    return int(round(seconds * sr))


def fade_curve(n: int, curve: str, fade_in: bool = True) -> np.ndarray:
    """Courbe de gain de longueur ``n`` (0 -> 1 pour un fondu entrant)."""
    if n <= 0:
        return np.ones(0, dtype=np.float32)
    t = (np.arange(n, dtype=np.float64) + 0.5) / n
    if curve == "linear":
        g = t
    elif curve == "equal_power":
        g = np.sin(t * np.pi / 2)
    elif curve == "logarithmic":           # linéaire en dB sur 60 dB
        g = (10 ** (3 * t) - 1) / (1000 - 1)
    elif curve == "s_curve":
        g = 0.5 - 0.5 * np.cos(np.pi * t)
    else:
        raise ProjectError(f"Courbe de fondu inconnue : {curve}")
    if not fade_in:
        g = g[::-1]
    return g.astype(np.float32)


# --------------------------------------------------------------------------- clips

def _contiguity(track: Track, sr: int) -> dict[str, tuple[bool, bool]]:
    """Détermine pour chaque clip si ses bords prolongent sans rupture un clip voisin.

    Un bord est « continu » quand le clip voisin commence exactement à la fin
    de celui-ci *et* lit la suite du même fichier (cas d'un segment coupé puis
    laissé en place). Aucun micro-fondu anti-clic n'est alors appliqué, pour ne
    pas créer de creux de volume.
    """
    res: dict[str, list[bool]] = {c.id: [False, False] for c in track.clips}
    clips = track.sorted_clips()
    for a in clips:
        a_end = to_samples(a.start, sr) + to_samples(a.duration, sr)
        a_src_end = to_samples(a.in_point, sr) + to_samples(a.duration, sr)
        for b in clips:
            if b is a or b.source != a.source or a.loop != b.loop:
                continue
            if to_samples(b.start, sr) != a_end:
                continue
            if a.loop:
                same_region = (a.in_point == b.in_point and a.loop_end == b.loop_end
                               and a.loop_crossfade == b.loop_crossfade)
                follows = (to_samples(b.loop_offset, sr)
                           == to_samples(a.loop_offset, sr) + to_samples(a.duration, sr))
                ok = same_region and follows
            else:
                ok = to_samples(b.in_point, sr) == a_src_end
            if ok:
                res[a.id][1] = True
                res[b.id][0] = True
    return {k: (v[0], v[1]) for k, v in res.items()}


def render_clip(clip: Clip, library: AudioLibrary, sr: int, anti_click: int = 0,
                continuous_in: bool = False, continuous_out: bool = False) -> np.ndarray:
    """Rend un clip seul : tableau ``(longueur, canaux)``."""
    src = library.get(clip.source).data
    length = to_samples(clip.duration, sr)
    ch = src.shape[1]
    in_s = min(to_samples(clip.in_point, sr), src.shape[0])

    if not clip.loop:
        seg = src[in_s:in_s + length]
        out = np.zeros((length, ch), dtype=np.float32)
        out[:seg.shape[0]] = seg
    else:
        loop_end = src.shape[0] if clip.loop_end is None else min(src.shape[0], to_samples(clip.loop_end, sr))
        region = src[in_s:loop_end]
        if region.shape[0] < 2:
            raise ProjectError(f"Zone de boucle vide pour le clip « {clip.name} ».")
        off = to_samples(clip.loop_offset, sr)
        out = _tile_with_crossfade(region, length + off, to_samples(clip.loop_crossfade, sr))[off:]
        out = np.ascontiguousarray(out)

    if clip.gain_db != 0.0:
        out *= db_to_gain(clip.gain_db)

    fi, fo = to_samples(clip.fade_in, sr), to_samples(clip.fade_out, sr)
    if fi + fo > length:  # fondus plus longs que le clip : réduction proportionnelle
        scale = length / float(fi + fo)
        fi, fo = int(fi * scale), int(fo * scale)
    if fi > 0:
        out[:fi] *= fade_curve(fi, clip.fade_curve, True)[:, None]
    if fo > 0:
        out[length - fo:] *= fade_curve(fo, clip.fade_curve, False)[:, None]

    # micro-fondus anti-clic (uniquement si aucun fondu plus long n'est déjà présent)
    ac = min(anti_click, length // 4)
    if ac > 0:
        if fi < ac and not continuous_in:
            out[:ac] *= fade_curve(ac, "linear", True)[:, None]
        if fo < ac and not continuous_out:
            out[length - ac:] *= fade_curve(ac, "linear", False)[:, None]
    return out


def _tile_with_crossfade(region: np.ndarray, length: int, xfade: int) -> np.ndarray:
    """Répète ``region`` jusqu'à ``length`` échantillons, avec fondu enchaîné aux raccords."""
    n = region.shape[0]
    xfade = int(max(0, min(xfade, n // 4)))
    period = n - xfade
    out = np.zeros((length, region.shape[1]), dtype=np.float32)
    fin = fade_curve(xfade, "equal_power", True)[:, None] if xfade else None
    fout = fade_curve(xfade, "equal_power", False)[:, None] if xfade else None
    pos = 0
    while pos < length:
        piece = region.copy()
        if xfade and pos > 0:
            piece[:xfade] *= fin
        if xfade and pos + period < length:   # une répétition suivra
            piece[n - xfade:] *= fout
        take = min(n, length - pos)
        out[pos:pos + take] += piece[:take]
        pos += period
    return out


# --------------------------------------------------------------------------- ducking

def ducking_gain(sidechain: np.ndarray, sr: int, depth_db: float, threshold_db: float,
                 attack: float, release: float, hold: float) -> np.ndarray:
    """Courbe de gain (par échantillon) appliquée à la musique selon la présence de voix.

    1. Enveloppe RMS sur des fenêtres de 10 ms.
    2. Détection de voix : RMS > seuil ; maintien (« hold ») après la voix et
       anticipation égale au temps d'attaque, pour que la musique soit déjà
       baissée au début du mot.
    3. Lissage asymétrique (attaque / relâchement) de la courbe cible.
    """
    n = sidechain.shape[0]
    if n == 0:
        return np.ones(0, dtype=np.float32)
    hop = max(1, int(sr * 0.010))
    nb = -(-n // hop)
    mono = np.abs(sidechain).max(axis=1) if sidechain.ndim == 2 else np.abs(sidechain)
    padded = np.zeros(nb * hop, dtype=np.float32)
    padded[:n] = mono
    rms = np.sqrt(np.mean(padded.reshape(nb, hop) ** 2, axis=1) + 1e-20)
    present = 20 * np.log10(rms) > threshold_db

    frame_s = hop / sr
    hold_f = max(0, int(round(hold / frame_s)))
    look_f = max(0, int(round(attack / frame_s)))
    if hold_f or look_f:
        # présence étendue : vrai si de la voix existe dans [i - hold, i + anticipation]
        cs = np.concatenate(([0], np.cumsum(present.astype(np.int64))))
        idx = np.arange(nb)
        hi = np.minimum(idx + look_f + 1, nb)
        lo = np.maximum(idx - hold_f, 0)
        present = (cs[hi] - cs[lo]) > 0

    floor = db_to_gain(-abs(depth_db))
    target = np.where(present, floor, 1.0)
    a_att = np.exp(-frame_s / max(attack, 1e-3))
    a_rel = np.exp(-frame_s / max(release, 1e-3))
    smooth = np.empty(nb, dtype=np.float64)
    g = 1.0
    for i in range(nb):                       # boucle sur des trames de 10 ms : rapide
        a = a_att if target[i] < g else a_rel
        g = a * g + (1 - a) * target[i]
        smooth[i] = g
    centers = (np.arange(nb) + 0.5) * hop
    return np.interp(np.arange(n), centers, smooth).astype(np.float32)


# --------------------------------------------------------------------------- master

def limiter(x: np.ndarray, sr: int, ceiling_db: float = -1.0, lookahead: float = 0.005,
            release: float = 0.05) -> tuple[np.ndarray, float]:
    """Limiteur crête à anticipation, garanti sans dépassement du plafond.

    Le gain requis à chaque instant (plafond / crête) est propagé par un filtre
    minimum (anticipation + maintien), puis lissé par une moyenne glissante plus
    courte que la fenêtre du minimum : le gain lissé reste donc toujours
    inférieur au gain requis -> aucune crête ne dépasse le plafond.
    Retourne ``(signal, réduction_max_en_dB)``.
    """
    ceiling = db_to_gain(ceiling_db)
    peak = np.abs(x).max(axis=1) if x.ndim == 2 else np.abs(x)
    if peak.size == 0 or peak.max() <= ceiling:
        return x, 0.0
    req = np.minimum(1.0, ceiling / np.maximum(peak, 1e-12)).astype(np.float32)
    la = max(1, int(sr * lookahead))
    rel = max(la, int(sr * release))
    held = minimum_filter1d(req, size=2 * rel + 1)
    smooth = uniform_filter1d(held, size=2 * la + 1)
    smooth = np.minimum(smooth, req)          # sécurité numérique
    y = x * (smooth[:, None] if x.ndim == 2 else smooth)
    np.clip(y, -ceiling, ceiling, out=y)
    return y.astype(np.float32), gain_to_db(float(smooth.min()))


# --------------------------------------------------------------------------- rendu complet

@dataclass
class RenderStats:
    duration: float
    peak_db: float
    rms_db: float
    limiter_reduction_db: float
    clipped_before_limiter: bool


def _pan_gains(pan: float) -> tuple[float, float]:
    """Loi de balance : centre = 0 dB sur les deux canaux, extrême = un seul canal."""
    pan = float(np.clip(pan, -1.0, 1.0))
    left = 1.0 if pan <= 0 else float(np.cos(pan * np.pi / 2))
    right = 1.0 if pan >= 0 else float(np.cos(-pan * np.pi / 2))
    return left, right


def project_length_samples(project: Project) -> int:
    sr = project.sample_rate
    return max((to_samples(c.start, sr) + to_samples(c.duration, sr) for _, c in project.iter_clips()), default=0)


def render_track(track: Track, project: Project, library: AudioLibrary, total: int,
                 apply_mix: bool = True) -> np.ndarray:
    """Rend une piste (somme de ses clips) ; avec ``apply_mix``, applique volume et panoramique."""
    sr = project.sample_rate
    buf = np.zeros((total, project.channels), dtype=np.float32)
    anti = to_samples(project.master.anti_click_ms / 1000.0, sr)
    cont = _contiguity(track, sr)
    for clip in track.clips:
        if clip.muted:
            continue
        audio = render_clip(clip, library, sr, anti, *cont.get(clip.id, (False, False)))
        s = to_samples(clip.start, sr)
        e = min(total, s + audio.shape[0])
        if e > s:
            buf[s:e] += audio[:e - s]
    if apply_mix:
        buf *= db_to_gain(track.volume_db)
        if project.channels == 2 and track.pan != 0.0:
            gl, gr = _pan_gains(track.pan)
            buf[:, 0] *= gl
            buf[:, 1] *= gr
    return buf


def render_project(project: Project, library: AudioLibrary | None = None,
                   progress: ProgressCallback | None = None,
                   cancel: threading.Event | None = None) -> tuple[np.ndarray, RenderStats]:
    """Mixe tout le projet. Retourne ``(audio[n, canaux] float32, statistiques)``."""
    project.validate()
    library = library or AudioLibrary(project.sample_rate, project.channels)
    library.ensure_format(project.sample_rate, project.channels)
    sr = project.sample_rate
    total = project_length_samples(project)
    if total == 0:
        raise ProjectError("Le projet est vide : ajoutez au moins un clip audio avant de mixer.")

    def report(f: float, msg: str):
        if cancel is not None and cancel.is_set():
            raise RenderCancelled("Mixage annulé.")
        if progress:
            progress(min(1.0, max(0.0, f)), msg)

    any_solo = any(t.solo for t in project.tracks)
    audible = [t for t in project.tracks if not t.mute and (t.solo or not any_solo) and t.clips]

    rendered: dict[str, np.ndarray] = {}
    for i, t in enumerate(audible):
        report(0.05 + 0.75 * i / max(1, len(audible)), f"Rendu de la piste « {t.name} »")
        rendered[t.id] = render_track(t, project, library, total)

    mix = np.zeros((total, project.channels), dtype=np.float32)
    duck = project.ducking
    voices = [rendered[t.id] for t in audible if t.kind.is_voice]
    duck_curve = None
    if duck.enabled and voices:
        report(0.82, "Calcul du ducking")
        duck_curve = ducking_gain(sum(voices), sr, duck.depth_db, duck.threshold_db,
                                  duck.attack, duck.release, duck.hold)
    for t in audible:
        buf = rendered[t.id]
        if duck_curve is not None and t.receives_ducking and not t.kind.is_voice:
            buf *= duck_curve[:, None]
        mix += buf

    report(0.9, "Traitement du bus master")
    m = project.master
    if m.gain_db:
        mix *= db_to_gain(m.gain_db)
    raw_peak = float(np.abs(mix).max()) if mix.size else 0.0
    ceiling = db_to_gain(m.ceiling_db)
    if m.normalize and raw_peak > 0:
        mix *= ceiling / raw_peak
    reduction = 0.0
    if m.limiter:
        mix, reduction = limiter(mix, sr, m.ceiling_db)
    else:
        np.clip(mix, -1.0, 1.0, out=mix)

    peak = float(np.abs(mix).max()) if mix.size else 0.0
    rms = float(np.sqrt(np.mean(mix.astype(np.float64) ** 2))) if mix.size else 0.0
    stats = RenderStats(total / sr, gain_to_db(peak), gain_to_db(rms), reduction, raw_peak > 1.0)
    report(1.0, "Mixage terminé")
    log.info("Rendu : %.2f s, crête %.1f dBFS, RMS %.1f dBFS, limiteur %.1f dB",
             stats.duration, stats.peak_db, stats.rms_db, stats.limiter_reduction_db)
    return mix, stats
