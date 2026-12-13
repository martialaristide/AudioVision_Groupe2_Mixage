"""Adaptateur d'entrée : pistes produites par le groupe 1 (traitement vocal).

**Point d'adaptation unique.** Quand le groupe 1 livrera son point d'entrée,
seule la fonction :func:`specs_from_group1` aura éventuellement besoin d'être
complétée (par exemple pour lire un objet résultat spécifique). Le reste du
module de mixage ne manipule que des :class:`TrackSpec` validées.
"""

from __future__ import annotations

import logging
from typing import Any

from ..core.audio_io import probe
from ..core.errors import AudioFormatError, ContractError
from .contracts import TrackSpec, parse_tracks_payload

log = logging.getLogger(__name__)

#: Tolérance sur la durée déclarée par l'émetteur (s).
DURATION_TOLERANCE = 0.05


def specs_from_group1(payload: Any) -> list[TrackSpec]:
    """Convertit la sortie du groupe 1 en liste de pistes.

    ``payload`` peut être un manifeste JSON, un dossier, une liste de WAV, une
    liste de dictionnaires ou une liste d'objets (voir
    :func:`~module_mixage.integration.contracts.parse_tracks_payload`).
    """
    return parse_tracks_payload(payload)


def validate_specs(specs: list[TrackSpec], require_wav: bool = True) -> list[str]:
    """Vérifie chaque piste reçue (existence, format, cohérence des métadonnées).

    Retourne la liste des avertissements (incohérences non bloquantes).
    Lève :class:`ContractError` pour les erreurs bloquantes.
    """
    warnings: list[str] = []
    for s in specs:
        try:
            info = probe(s.path)
        except AudioFormatError as exc:
            raise ContractError(f"Piste « {s.name} » inutilisable : {exc}") from exc
        if require_wav and info.format.upper() != "WAV":
            warnings.append(f"« {s.name} » n'est pas un WAV ({info.format}) : le contrat prévoit des WAV.")
        if s.sample_rate and int(s.sample_rate) != info.sample_rate:
            warnings.append(f"« {s.name} » : fréquence déclarée {s.sample_rate} Hz, réelle {info.sample_rate} Hz.")
        if s.channels and int(s.channels) != info.channels:
            warnings.append(f"« {s.name} » : {s.channels} canal(aux) déclaré(s), {info.channels} réel(s).")
        if s.duration and abs(float(s.duration) - info.duration) > DURATION_TOLERANCE:
            warnings.append(f"« {s.name} » : durée déclarée {s.duration:.2f} s, réelle {info.duration:.2f} s.")
        # complète les métadonnées manquantes
        s.sample_rate, s.channels, s.duration = info.sample_rate, info.channels, info.duration
    for w in warnings:
        log.warning(w)
    return warnings


def assign_roles(specs: list[TrackSpec]) -> list[TrackSpec]:
    """Attribue un rôle aux pistes qui n'en ont pas : 1re voix = principale, suivantes = secondaire."""
    first = True
    for s in specs:
        if s.role is None:
            s.role = "voix_principale" if first else "voix_secondaire"
        if s.role == "voix_principale":
            first = False
    return specs
