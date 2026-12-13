"""Appels contrôlés à FFmpeg.

Règle commune n°8 du cahier des charges : *FFmpeg doit être appelé de manière
contrôlée et les erreurs de traitement doivent être remontées à l'interface.*

- recherche de l'exécutable dans un ordre déterministe (variable
  d'environnement, dossier ``third_party`` livré avec l'application, PATH,
  paquet ``imageio-ffmpeg`` s'il est installé) ;
- appel via :func:`subprocess.run` avec une liste d'arguments (jamais de shell),
  ``-nostdin``, ``-hide_banner`` et un délai maximal ;
- sous Windows, pas de fenêtre console qui s'ouvre (``CREATE_NO_WINDOW``) ;
- toute erreur est convertie en :class:`FFmpegError` avec la fin de stderr.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from .errors import FFmpegError

log = logging.getLogger(__name__)

#: Variable d'environnement permettant d'imposer un exécutable FFmpeg précis.
ENV_VAR = "AUDIOVISION_FFMPEG"

_PACKAGE_ROOT = Path(__file__).resolve().parents[2]


def _candidates() -> list[Path]:
    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    out: list[Path] = []
    env = os.environ.get(ENV_VAR)
    if env:
        out.append(Path(env))
    # FFmpeg livré à côté de l'application (installateur Windows du groupe 3)
    out.append(_PACKAGE_ROOT / "third_party" / "ffmpeg" / "bin" / exe)
    out.append(_PACKAGE_ROOT / "third_party" / "ffmpeg" / exe)
    if getattr(sys, "frozen", False):  # application empaquetée (PyInstaller)
        out.append(Path(sys.executable).parent / exe)
    found = shutil.which("ffmpeg")
    if found:
        out.append(Path(found))
    return out


@lru_cache(maxsize=1)
def find_ffmpeg() -> str | None:
    """Retourne le chemin de FFmpeg, ou ``None`` s'il est introuvable."""
    for cand in _candidates():
        if cand.is_file():
            return str(cand)
    try:  # repli optionnel : pip install imageio-ffmpeg
        import imageio_ffmpeg  # type: ignore

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def require_ffmpeg() -> str:
    path = find_ffmpeg()
    if not path:
        raise FFmpegError(
            "FFmpeg est introuvable. Installez-le (par exemple « winget install ffmpeg ») "
            "ou copiez ffmpeg.exe dans le dossier third_party/ffmpeg/bin de l'application."
        )
    return path


def run_ffmpeg(args: list[str], timeout: float = 600.0, input_bytes: bytes | None = None) -> bytes:
    """Exécute FFmpeg avec ``args`` et retourne stdout.

    Lève :class:`FFmpegError` en cas de code de retour non nul ou de délai dépassé.
    """
    exe = require_ffmpeg()
    cmd = [exe, "-hide_banner", "-loglevel", "error", "-nostdin", *args]
    if input_bytes is not None:
        cmd.remove("-nostdin")
    log.debug("FFmpeg : %s", " ".join(cmd))
    kwargs: dict = {}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            cmd,
            input=input_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
            **kwargs,
        )
    except subprocess.TimeoutExpired as exc:
        raise FFmpegError("FFmpeg n'a pas répondu dans le délai imparti.", str(exc)) from exc
    except OSError as exc:
        raise FFmpegError("Impossible de lancer FFmpeg.", str(exc)) from exc
    if proc.returncode != 0:
        tail = proc.stderr.decode("utf-8", "replace").strip()[-1500:]
        log.error("FFmpeg a échoué (%s) : %s", proc.returncode, tail)
        raise FFmpegError(f"FFmpeg a échoué : {tail.splitlines()[-1] if tail else 'erreur inconnue'}", tail)
    return proc.stdout
