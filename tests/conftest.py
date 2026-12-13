"""Fixtures communes : génération de signaux de test déterministes."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SR = 48000


def tone(freq: float, dur: float, sr: int = SR, ch: int = 1, amp: float = 0.5, phase: float = 0.0) -> np.ndarray:
    t = np.arange(int(round(dur * sr))) / sr
    y = amp * np.sin(2 * np.pi * freq * t + phase)
    return np.repeat(y[:, None], ch, axis=1).astype(np.float32)


def bursts(dur: float, on: float, off: float, sr: int = SR, freq: float = 300.0, amp: float = 0.5) -> np.ndarray:
    """Signal « voix » : alternance de sons (on) et de silences (off)."""
    y = tone(freq, dur, sr, 1, amp)[:, 0]
    t = np.arange(y.size) / sr
    gate = (np.mod(t, on + off) < on).astype(np.float32)
    return (y * gate)[:, None]


@pytest.fixture
def make_wav(tmp_path):
    def _make(name: str, data: np.ndarray, sr: int = SR, subtype: str = "FLOAT") -> str:
        p = tmp_path / name
        sf.write(p, data, sr, subtype=subtype)
        return str(p)
    return _make


def rms_db(x: np.ndarray) -> float:
    return float(20 * np.log10(np.sqrt(np.mean(np.asarray(x, dtype=np.float64) ** 2)) + 1e-12))
