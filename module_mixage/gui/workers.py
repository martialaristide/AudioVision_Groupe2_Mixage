"""Exécution des traitements longs hors du thread de l'interface (règle commune n°6)."""

from __future__ import annotations

import logging
import threading
from typing import Any, Callable

from PySide6.QtCore import QThread, Signal

from ..core.engine import RenderCancelled
from ..core.errors import MixageError

log = logging.getLogger(__name__)


class Worker(QThread):
    """Exécute ``fn(progress=..., cancel=...)`` dans un thread et publie le résultat par signaux."""

    progress = Signal(float, str)
    succeeded = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, fn: Callable[..., Any], parent=None):
        super().__init__(parent)
        self._fn = fn
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        try:
            result = self._fn(progress=lambda f, m: self.progress.emit(float(f), str(m)),
                              cancel=self.cancel_event)
        except RenderCancelled:
            self.cancelled.emit()
        except MixageError as exc:
            log.error("Erreur : %s | %s", exc, exc.details or "")
            self.failed.emit(str(exc))
        except Exception as exc:  # pragma: no cover - sécurité
            log.exception("Erreur inattendue")
            self.failed.emit(f"Erreur inattendue : {exc}")
        else:
            self.succeeded.emit(result)
