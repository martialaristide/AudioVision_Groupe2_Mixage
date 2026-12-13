"""Modèle de données d'un projet de mixage multipiste.

Hiérarchie ::

    Project
     ├── MasterSettings       (gain général, limiteur anti-saturation, anti-clic)
     ├── DuckingSettings      (réduction automatique de la musique sous la voix)
     └── Track[*]             (voix principale, voix secondaire, musique, ambiance...)
          └── Clip[*]         (segment d'un fichier source placé sur la timeline)

Toutes les positions et durées sont exprimées en **secondes** (flottants) dans
le modèle et dans le fichier projet ; le moteur de rendu les convertit en
échantillons par arrondi, ce qui garantit des assemblages bout à bout sans
silence ni recouvrement.

Le projet est enregistré au format JSON (extension ``.avproj``) avec des
chemins **relatifs** au dossier du projet (règle commune : chemins portables).
"""

from __future__ import annotations

import copy
import json
import os
import uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
from pathlib import Path
from typing import Any, Iterator

from .errors import ProjectError

SCHEMA = "audiovision.mixproject/v1"
PROJECT_EXTENSION = ".avproj"


class TrackKind(str, Enum):
    """Rôle d'une piste. Détermine la couleur, et qui déclenche / subit le ducking."""

    VOIX_PRINCIPALE = "voix_principale"
    VOIX_SECONDAIRE = "voix_secondaire"
    MUSIQUE = "musique"
    AMBIANCE = "ambiance"
    AUTRE = "autre"

    @property
    def label(self) -> str:
        return {
            "voix_principale": "Voix principale",
            "voix_secondaire": "Voix secondaire",
            "musique": "Musique",
            "ambiance": "Ambiance",
            "autre": "Autre",
        }[self.value]

    @property
    def is_voice(self) -> bool:
        return self in (TrackKind.VOIX_PRINCIPALE, TrackKind.VOIX_SECONDAIRE)


FADE_CURVES = ("linear", "equal_power", "logarithmic", "s_curve")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


@dataclass
class Clip:
    """Segment audio placé sur une piste.

    - ``start``     : position sur la timeline (s)
    - ``in_point``  : point d'entrée dans le fichier source (s)
    - ``duration``  : durée occupée sur la timeline (s)
    - ``loop``      : si vrai, la zone source ``[in_point, loop_end]`` est répétée
      jusqu'à remplir ``duration`` (musique de fond plus courte que la voix).
    """

    source: str
    duration: float
    start: float = 0.0
    in_point: float = 0.0
    name: str = ""
    gain_db: float = 0.0
    fade_in: float = 0.0
    fade_out: float = 0.0
    fade_curve: str = "equal_power"
    loop: bool = False
    loop_end: float | None = None        # fin de la zone bouclée dans la source (None = fin du fichier)
    loop_crossfade: float = 0.05         # fondu enchaîné entre deux répétitions (s)
    loop_offset: float = 0.0             # décalage de lecture dans la boucle (s), utilisé après une découpe
    muted: bool = False
    source_duration: float = 0.0         # durée du fichier source (informatif, recalculée au chargement)
    id: str = field(default_factory=lambda: new_id("clip"))

    @property
    def end(self) -> float:
        return self.start + self.duration

    @property
    def source_out(self) -> float:
        """Fin de la zone utilisée dans la source (hors boucle)."""
        return self.in_point + self.duration

    def max_duration(self) -> float:
        """Durée maximale possible sans boucle (limitée par la fin du fichier)."""
        if self.loop or self.source_duration <= 0:
            return float("inf")
        return max(0.0, self.source_duration - self.in_point)

    def validate(self) -> None:
        if self.duration <= 0:
            raise ProjectError(f"Le clip « {self.name} » a une durée nulle ou négative.")
        if self.start < 0 or self.in_point < 0:
            raise ProjectError(f"Le clip « {self.name} » a une position négative.")
        if self.fade_curve not in FADE_CURVES:
            raise ProjectError(f"Courbe de fondu inconnue : {self.fade_curve}")
        if self.fade_in < 0 or self.fade_out < 0:
            raise ProjectError("Les durées de fondu doivent être positives.")


@dataclass
class Track:
    """Piste indépendante (volume, panoramique, muet, solo) contenant des clips."""

    name: str
    kind: TrackKind = TrackKind.AUTRE
    volume_db: float = 0.0
    pan: float = 0.0                     # -1 = gauche, 0 = centre, +1 = droite
    mute: bool = False
    solo: bool = False
    duck: bool | None = None             # subit le ducking ? (None = automatique selon le rôle)
    clips: list[Clip] = field(default_factory=list)
    id: str = field(default_factory=lambda: new_id("track"))

    def __post_init__(self):
        if not isinstance(self.kind, TrackKind):
            self.kind = TrackKind(self.kind)

    @property
    def receives_ducking(self) -> bool:
        if self.duck is not None:
            return bool(self.duck)
        return self.kind in (TrackKind.MUSIQUE, TrackKind.AMBIANCE)

    @property
    def end(self) -> float:
        return max((c.end for c in self.clips), default=0.0)

    def sorted_clips(self) -> list[Clip]:
        return sorted(self.clips, key=lambda c: (c.start, c.id))

    def clip(self, clip_id: str) -> Clip:
        for c in self.clips:
            if c.id == clip_id:
                return c
        raise ProjectError(f"Clip introuvable : {clip_id}")


@dataclass
class DuckingSettings:
    """Réduction automatique de la musique/ambiance quand une voix est présente."""

    enabled: bool = False
    depth_db: float = 12.0        # atténuation appliquée à la musique pendant la voix
    threshold_db: float = -40.0   # niveau RMS (dBFS) au-delà duquel la voix est « présente »
    attack: float = 0.08          # temps de descente du volume (s)
    release: float = 0.6          # temps de remontée du volume (s)
    hold: float = 0.3             # maintien après la fin de la voix (s), évite le « pompage »


@dataclass
class MasterSettings:
    """Réglages du bus de sortie."""

    gain_db: float = 0.0
    limiter: bool = True          # limiteur anti-saturation (vrai crête)
    ceiling_db: float = -1.0      # plafond de sortie (dBFS)
    normalize: bool = False       # normaliser la crête au plafond après mixage
    anti_click_ms: float = 3.0    # micro-fondu automatique aux bords des clips (0 = désactivé)


@dataclass
class Project:
    """Projet de mixage complet."""

    name: str = "Nouveau projet"
    sample_rate: int = 48000
    channels: int = 2
    tracks: list[Track] = field(default_factory=list)
    ducking: DuckingSettings = field(default_factory=DuckingSettings)
    master: MasterSettings = field(default_factory=MasterSettings)
    #: Métadonnées libres (ex. identifiant de projet commun défini par le groupe 3).
    metadata: dict[str, Any] = field(default_factory=dict)
    #: Chemin du fichier .avproj (non sérialisé).
    path: str | None = field(default=None, compare=False)

    # ------------------------------------------------------------------ accès
    @property
    def duration(self) -> float:
        return max((t.end for t in self.tracks), default=0.0)

    def track(self, track_id: str) -> Track:
        for t in self.tracks:
            if t.id == track_id:
                return t
        raise ProjectError(f"Piste introuvable : {track_id}")

    def track_by_name(self, name: str) -> Track | None:
        for t in self.tracks:
            if t.name == name:
                return t
        return None

    def find_clip(self, clip_id: str) -> tuple[Track, Clip]:
        for t in self.tracks:
            for c in t.clips:
                if c.id == clip_id:
                    return t, c
        raise ProjectError(f"Clip introuvable : {clip_id}")

    def iter_clips(self) -> Iterator[tuple[Track, Clip]]:
        for t in self.tracks:
            for c in t.clips:
                yield t, c

    def voice_end(self) -> float:
        """Fin du dernier clip de voix (sert à caler la musique de fond)."""
        return max((t.end for t in self.tracks if t.kind.is_voice), default=0.0)

    def add_track(self, name: str, kind: TrackKind | str = TrackKind.AUTRE, **kw) -> Track:
        t = Track(name=name, kind=TrackKind(kind), **kw)
        self.tracks.append(t)
        return t

    def remove_track(self, track_id: str) -> Track:
        t = self.track(track_id)
        self.tracks.remove(t)
        return t

    def validate(self) -> None:
        if self.sample_rate not in (22050, 32000, 44100, 48000, 88200, 96000):
            raise ProjectError(f"Fréquence d'échantillonnage non prise en charge : {self.sample_rate}")
        if self.channels not in (1, 2):
            raise ProjectError("Le projet doit être mono (1) ou stéréo (2).")
        for _, c in self.iter_clips():
            c.validate()

    def clone(self) -> "Project":
        return copy.deepcopy(self)

    # ------------------------------------------------------------------ sérialisation
    def to_dict(self, base_dir: str | os.PathLike | None = None) -> dict:
        d = {
            "schema": SCHEMA,
            "name": self.name,
            "sample_rate": self.sample_rate,
            "channels": self.channels,
            "ducking": asdict(self.ducking),
            "master": asdict(self.master),
            "metadata": self.metadata,
            "tracks": [],
        }
        for t in self.tracks:
            td = {
                "id": t.id, "name": t.name, "kind": t.kind.value, "volume_db": t.volume_db,
                "pan": t.pan, "mute": t.mute, "solo": t.solo, "duck": t.duck, "clips": [],
            }
            for c in t.clips:
                cd = asdict(c)
                cd["source"] = _to_portable(c.source, base_dir)
                td["clips"].append(cd)
            d["tracks"].append(td)
        return d

    @classmethod
    def from_dict(cls, d: dict, base_dir: str | os.PathLike | None = None) -> "Project":
        if d.get("schema") != SCHEMA:
            raise ProjectError(f"Format de projet non reconnu (schema={d.get('schema')!r}).")
        try:
            p = cls(
                name=d.get("name", "Projet"),
                sample_rate=int(d.get("sample_rate", 48000)),
                channels=int(d.get("channels", 2)),
                ducking=DuckingSettings(**d.get("ducking", {})),
                master=MasterSettings(**d.get("master", {})),
                metadata=dict(d.get("metadata", {})),
            )
            for td in d.get("tracks", []):
                clips = []
                for cd in td.get("clips", []):
                    cd = dict(cd)
                    cd["source"] = _from_portable(cd["source"], base_dir)
                    clips.append(Clip(**cd))
                p.tracks.append(Track(
                    id=td.get("id") or new_id("track"), name=td["name"], kind=TrackKind(td.get("kind", "autre")),
                    volume_db=float(td.get("volume_db", 0.0)), pan=float(td.get("pan", 0.0)),
                    mute=bool(td.get("mute", False)), solo=bool(td.get("solo", False)),
                    duck=td.get("duck"), clips=clips,
                ))
        except (KeyError, TypeError, ValueError) as exc:
            raise ProjectError(f"Fichier projet invalide : {exc}") from exc
        p.validate()
        return p

    def save(self, path: str | os.PathLike | None = None) -> str:
        target = Path(path or self.path or "")
        if not str(target):
            raise ProjectError("Aucun chemin de sauvegarde indiqué.")
        if target.suffix.lower() != PROJECT_EXTENSION:
            target = target.with_suffix(PROJECT_EXTENSION)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(target.parent), fh, ensure_ascii=False, indent=2)
        os.replace(tmp, target)  # écriture atomique
        self.path = str(target)
        return self.path

    @classmethod
    def load(cls, path: str | os.PathLike) -> "Project":
        p = Path(path)
        if not p.is_file():
            raise ProjectError(f"Projet introuvable : {p}")
        try:
            with open(p, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            raise ProjectError(f"Impossible de lire le projet {p.name} : {exc}") from exc
        proj = cls.from_dict(d, p.parent)
        proj.path = str(p.resolve())
        return proj


def _to_portable(path: str, base_dir) -> str:
    """Chemin relatif au dossier du projet, avec des « / » (portable Windows/Linux)."""
    if base_dir is None:
        return Path(path).as_posix()
    try:
        rel = os.path.relpath(os.path.abspath(path), os.path.abspath(base_dir))
        return Path(rel).as_posix()
    except ValueError:  # Windows : lecteurs différents -> chemin absolu
        return Path(path).as_posix()


def _from_portable(path: str, base_dir) -> str:
    p = Path(path)
    if not p.is_absolute() and base_dir is not None:
        p = Path(base_dir) / p
    return str(p.resolve()) if p.exists() else str(p)
