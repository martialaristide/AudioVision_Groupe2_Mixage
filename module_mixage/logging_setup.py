"""Journalisation des opérations (exigence non fonctionnelle : « journalisation »).

Fichier journal tournant, dans un dossier utilisateur portable :

- Windows : ``%LOCALAPPDATA%\\AudioVision\\logs\\mixage.log``
- Linux/macOS : ``~/.local/state/AudioVision/logs/mixage.log``

La variable d'environnement ``AUDIOVISION_LOG_DIR`` permet de choisir un autre
dossier (par exemple l'espace de travail défini par le groupe 3).
"""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path


def log_dir() -> Path:
    env = os.environ.get("AUDIOVISION_LOG_DIR")
    if env:
        return Path(env)
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    return base / "AudioVision" / "logs"


def setup_logging(level: int = logging.INFO, console: bool = True) -> Path | None:
    root = logging.getLogger("module_mixage")
    if getattr(root, "_avmix_configured", False):
        return None
    root.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s : %(message)s")
    path: Path | None = None
    try:
        d = log_dir()
        d.mkdir(parents=True, exist_ok=True)
        path = d / "mixage.log"
        fh = RotatingFileHandler(path, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
        fh.setFormatter(fmt)
        fh.setLevel(logging.DEBUG)
        root.addHandler(fh)
    except OSError:
        path = None
    if console:
        ch = logging.StreamHandler()
        ch.setFormatter(fmt)
        ch.setLevel(level)
        root.addHandler(ch)
    root._avmix_configured = True  # type: ignore[attr-defined]
    return path
