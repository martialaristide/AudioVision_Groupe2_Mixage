"""Exceptions du module de mixage.

Toutes les erreurs levées volontairement par le module héritent de
:class:`MixageError`. L'interface graphique (et l'application intégrée du
groupe 3) peut donc capturer cette seule classe et afficher ``str(err)``,
qui est toujours un message compréhensible en français.
"""


class MixageError(Exception):
    """Erreur générique du module de mixage (message destiné à l'utilisateur)."""

    def __init__(self, message: str, details: str | None = None):
        super().__init__(message)
        self.message = message
        #: Détails techniques (sortie de FFmpeg, trace...) destinés au journal.
        self.details = details

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.message


class AudioFormatError(MixageError):
    """Fichier introuvable, illisible, vide ou dans un format non pris en charge."""


class FFmpegError(MixageError):
    """FFmpeg absent ou ayant échoué lors d'un décodage / encodage."""


class ProjectError(MixageError):
    """Projet invalide (fichier .avproj corrompu, piste ou clip inexistant...)."""


class ContractError(MixageError):
    """Données d'échange inter-groupes non conformes au contrat (manifeste)."""
