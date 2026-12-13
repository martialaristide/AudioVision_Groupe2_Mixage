"""
AudioVision Studio — Module 2 : Montage et mixage audio (Groupe 2)
===================================================================

Éditeur audio multipiste : import de plusieurs fichiers, timeline avec formes
d'onde, découpe / déplacement / suppression de segments, pistes indépendantes
(voix principale, voix secondaire, musique, ambiance), volume et panoramique par
piste, fondus et fondus enchaînés, musique bouclée pour couvrir la voix,
ducking automatique, pré-écoute et export WAV / MP3.

Le module peut être utilisé de trois façons :

1. Interface graphique autonome :  ``python -m module_mixage gui``
2. Ligne de commande :             ``python -m module_mixage mix projet.avproj -o mix.wav``
3. Bibliothèque Python (groupe 3) : voir :mod:`module_mixage.api`

Toutes les fonctions publiques destinées aux autres groupes sont réexportées ici.
"""

from .core.errors import (
    MixageError,
    AudioFormatError,
    FFmpegError,
    ProjectError,
    ContractError,
)
from .core.models import Clip, Track, Project, DuckingSettings, MasterSettings, TrackKind
from .api import (
    create_project,
    load_project,
    save_project,
    import_files,
    import_group1_tracks,
    fit_music_to_voices,
    mix_project,
    quick_mix,
    ExportResult,
)

__version__ = "1.0.0"
MODULE_ID = "audiovision.mixage"

__all__ = [
    "MixageError", "AudioFormatError", "FFmpegError", "ProjectError", "ContractError",
    "Clip", "Track", "Project", "DuckingSettings", "MasterSettings", "TrackKind",
    "create_project", "load_project", "save_project", "import_files",
    "import_group1_tracks", "fit_music_to_voices", "mix_project", "quick_mix",
    "ExportResult", "__version__", "MODULE_ID",
]
