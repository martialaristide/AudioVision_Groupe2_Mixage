"""Formats d'échange inter-groupes (proposition du groupe 2).

Les groupes 1 et 3 n'ayant pas encore publié leurs interfaces, le groupe 2
propose ici des formats simples en JSON. Ils reprennent exactement les données
exigées par le contrat minimal du cahier des charges (§7.1) et sont **versionnés**
(champ ``schema``) : si un autre groupe adopte un format différent, il suffit
d'ajouter une fonction de conversion dans ``group1_adapter.py`` sans toucher au
reste du module.

1. Groupe 1 -> Groupe 2 : ``audiovision.tracks/v1`` ::

    {
      "schema": "audiovision.tracks/v1",
      "producer": "groupe1.traitement_vocal",
      "source": "entretien.wav",                  # fichier d'origine (informatif)
      "tracks": [
        {"name": "voix_1", "path": "voix_1_nettoyee.wav", "role": "voix_principale",
         "sample_rate": 16000, "channels": 1, "duration": 63.52},
        {"name": "voix_2", "path": "voix_2_nettoyee.wav", "role": "voix_secondaire",
         "sample_rate": 16000, "channels": 1, "duration": 63.52}
      ]
    }

   Chemins relatifs au dossier du manifeste (ou absolus). ``role`` est facultatif.

2. Groupe 2 -> Groupe 3 : ``audiovision.mix/v1`` (écrit à côté du fichier exporté,
   ``<mix>.wav.json``) ::

    {
      "schema": "audiovision.mix/v1",
      "producer": "groupe2.mixage",
      "path": "mix_final.wav", "format": "wav",
      "sample_rate": 48000, "channels": 2, "duration": 65.0,
      "peak_dbfs": -1.0, "rms_dbfs": -19.3,
      "project": "demo.avproj", "created": "2026-12-12T21:00:00"
    }
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Iterable

from ..core.errors import ContractError

TRACKS_SCHEMA = "audiovision.tracks/v1"
MIX_SCHEMA = "audiovision.mix/v1"
VALID_ROLES = ("voix_principale", "voix_secondaire", "musique", "ambiance", "autre")


@dataclass
class TrackSpec:
    """Une piste reçue d'un autre module."""

    path: str
    name: str = ""
    role: str | None = None
    sample_rate: int | None = None
    channels: int | None = None
    duration: float | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not self.name:
            self.name = Path(self.path).stem
        if self.role is not None and self.role not in VALID_ROLES:
            raise ContractError(f"Rôle de piste inconnu « {self.role} » (attendu : {', '.join(VALID_ROLES)}).")


def parse_tracks_payload(payload: Any, base_dir: str | os.PathLike | None = None) -> list[TrackSpec]:
    """Normalise les différentes formes possibles d'entrée en liste de :class:`TrackSpec`.

    Formes acceptées (pour s'adapter au futur livrable du groupe 1) :

    - chemin d'un manifeste JSON ``audiovision.tracks/v1`` ;
    - dictionnaire manifeste ``{"schema": ..., "tracks": [...]}`` ;
    - chemin d'un **dossier** : tous les fichiers WAV qu'il contient, par ordre alphabétique ;
    - liste de chemins (str / Path) ;
    - liste de dictionnaires ``{"path": ..., "name": ..., ...}`` ;
    - liste d'objets possédant un attribut ``path`` (ou ``wav_path`` / ``output_path``).
    """
    if isinstance(payload, (str, os.PathLike)):
        p = Path(payload)
        if p.is_dir():
            wavs = sorted(p.glob("*.wav")) + sorted(p.glob("*.WAV"))
            if not wavs:
                raise ContractError(f"Aucun fichier WAV dans le dossier {p}.")
            return [TrackSpec(path=str(w)) for w in dict.fromkeys(wavs)]
        if p.suffix.lower() == ".json":
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise ContractError(f"Manifeste illisible : {p.name} ({exc})") from exc
            return parse_tracks_payload(data, p.parent)
        return [TrackSpec(path=_abs(p, base_dir))]

    if isinstance(payload, dict):
        schema = payload.get("schema")
        if schema not in (TRACKS_SCHEMA, None):
            raise ContractError(f"Schéma de manifeste non pris en charge : {schema!r}")
        if "tracks" in payload:
            return parse_tracks_payload(payload["tracks"], base_dir)
        return [_spec_from_dict(payload, base_dir)]

    if isinstance(payload, Iterable):
        specs: list[TrackSpec] = []
        for item in payload:
            if isinstance(item, TrackSpec):
                specs.append(item)
            elif isinstance(item, (str, os.PathLike)):
                specs.append(TrackSpec(path=_abs(Path(item), base_dir)))
            elif isinstance(item, dict):
                specs.append(_spec_from_dict(item, base_dir))
            else:
                specs.append(_spec_from_object(item, base_dir))
        if not specs:
            raise ContractError("Aucune piste reçue.")
        return specs
    raise ContractError(f"Type de données non reconnu pour l'import de pistes : {type(payload).__name__}")


def _abs(p: Path, base_dir) -> str:
    if not p.is_absolute() and base_dir is not None:
        p = Path(base_dir) / p
    return str(p)


def _spec_from_dict(d: dict, base_dir) -> TrackSpec:
    path = d.get("path") or d.get("wav") or d.get("file")
    if not path:
        raise ContractError(f"Piste sans chemin de fichier : {d}")
    known = {"path", "wav", "file", "name", "role", "sample_rate", "channels", "duration"}
    return TrackSpec(
        path=_abs(Path(path), base_dir), name=d.get("name", ""), role=d.get("role"),
        sample_rate=d.get("sample_rate"), channels=d.get("channels"), duration=d.get("duration"),
        extra={k: v for k, v in d.items() if k not in known},
    )


def _spec_from_object(obj: Any, base_dir) -> TrackSpec:
    for attr in ("path", "wav_path", "output_path", "file"):
        if hasattr(obj, attr):
            return TrackSpec(
                path=_abs(Path(getattr(obj, attr)), base_dir), name=getattr(obj, "name", "") or "",
                role=getattr(obj, "role", None), sample_rate=getattr(obj, "sample_rate", None),
                channels=getattr(obj, "channels", None), duration=getattr(obj, "duration", None),
            )
    raise ContractError(f"Objet piste sans attribut « path » : {obj!r}")


def write_tracks_manifest(path: str | os.PathLike, specs: list[TrackSpec], producer: str, source: str = "") -> str:
    """Écrit un manifeste ``audiovision.tracks/v1`` (utile pour simuler le groupe 1 dans les tests)."""
    p = Path(path)
    rows = []
    for s in specs:
        d = asdict(s)
        extra = d.pop("extra")
        try:
            d["path"] = Path(os.path.relpath(s.path, p.parent)).as_posix()
        except ValueError:
            pass
        d.update(extra)
        rows.append({k: v for k, v in d.items() if v is not None})
    p.write_text(json.dumps({"schema": TRACKS_SCHEMA, "producer": producer, "source": source,
                             "tracks": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(p)
