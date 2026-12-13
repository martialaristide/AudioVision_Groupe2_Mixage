"""Génère les fichiers et le projet de démonstration du module de mixage.

En l'absence des livrables du groupe 1, les voix sont **synthétisées**
(synthèse par formants : impulsions glottiques + résonateurs de voyelles),
ce qui donne des signaux à la dynamique proche de la parole (syllabes,
pauses), suffisants pour tester l'assemblage, les fondus et le ducking.
Ces fichiers pourront être remplacés par les vraies pistes du groupe 1 :
seul le manifeste ``demo/groupe1_simule/manifest.json`` est à changer.

Fichiers produits (dans ``demo/``) :

- ``medias/voix_A_partie1..3.wav`` : voix grave, 22 050 Hz mono (teste le rééchantillonnage)
- ``medias/voix_B_partie1..2.wav`` : voix aiguë, 44 100 Hz mono
- ``medias/musique_boucle.wav``    : boucle musicale de 8 s, 48 kHz stéréo
- ``medias/ambiance_pluie.wav``    : ambiance de 6 s, 48 kHz stéréo
- ``groupe1_simule/manifest.json`` : manifeste ``audiovision.tracks/v1`` simulant le groupe 1
- ``projet_demo.avproj``           : projet à 4 pistes
- ``exports/mix_demo.wav`` + ``.mp3`` (+ manifestes ``.json``) : mixage final

Usage : ``python scripts/generate_demo.py``
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, lfilter, sosfilt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DEMO = ROOT / "demo"
MEDIA = DEMO / "medias"
RNG = np.random.default_rng(2026)

VOWELS = {  # formants F1, F2, F3 (Hz)
    "a": (730, 1090, 2440), "e": (530, 1840, 2480), "i": (270, 2290, 3010),
    "o": (570, 840, 2410), "u": (300, 870, 2240), "é": (400, 2000, 2550),
}


def _resonator(x, f, bw, sr):
    r = np.exp(-np.pi * bw / sr)
    theta = 2 * np.pi * f / sr
    a = [1, -2 * r * np.cos(theta), r * r]
    b = [1 - r]
    return lfilter(b, a, x)


def synth_voice(duration: float, sr: int, f0: float, seed: int, words: int | None = None) -> np.ndarray:
    """Parole synthétique : mots de 2 à 4 syllabes séparés par de courtes pauses."""
    rng = np.random.default_rng(seed)
    out = []
    total = 0
    target = int(duration * sr)
    while total < target - int(0.3 * sr):
        n_syl = rng.integers(2, 5)
        for s in range(n_syl):
            syl = rng.uniform(0.13, 0.24)
            n = int(syl * sr)
            t = np.arange(n) / sr
            # intonation : légère descente en fin de mot + vibrato naturel
            pitch = f0 * (1 + 0.08 * np.sin(2 * np.pi * rng.uniform(2, 4) * t)) * (1 - 0.06 * s / n_syl)
            phase = np.cumsum(pitch / sr)
            glottal = (phase % 1.0) ** 3 - 0.25          # impulsions glottiques asymétriques
            glottal += 0.02 * rng.standard_normal(n)      # souffle
            f1, f2, f3 = VOWELS[rng.choice(list(VOWELS))]
            v = (_resonator(glottal, f1, 90, sr) + 0.6 * _resonator(glottal, f2, 110, sr)
                 + 0.25 * _resonator(glottal, f3, 160, sr))
            env = np.sin(np.pi * np.clip(t / syl, 0, 1)) ** 0.7
            seg = v * env
            # consonne fricative en début de syllabe (bruit filtré)
            if rng.random() < 0.6:
                c = int(0.04 * sr)
                noise = rng.standard_normal(c) * np.hanning(c) * 0.15
                sos = butter(4, [2500, min(7000, sr / 2 - 500)], "bandpass", fs=sr, output="sos")
                seg[:c] += sosfilt(sos, noise)
            out.append(seg)
            total += n
        pause = int(rng.uniform(0.08, 0.35) * sr)
        out.append(np.zeros(pause))
        total += pause
    y = np.concatenate(out)[:target]
    y = np.pad(y, (0, max(0, target - y.size)))
    y = np.convolve(y, np.ones(3) / 3, mode="same")
    y /= np.max(np.abs(y)) + 1e-9
    y *= 0.7
    # attaque et extinction douces aux extrémités du fichier
    edge = int(0.01 * sr)
    y[:edge] *= np.linspace(0, 1, edge)
    y[-edge:] *= np.linspace(1, 0, edge)
    return y.astype(np.float32)


def synth_music(duration: float = 8.0, sr: int = 48000) -> np.ndarray:
    """Boucle de 4 accords (2 s chacun) : nappe + basse + charleston, stéréo."""
    n = int(duration * sr)
    t = np.arange(n) / sr
    chords = [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (130.81, 196.0, 261.63), (196.0, 246.94, 293.66)]
    left = np.zeros(n)
    right = np.zeros(n)
    seg = n // 4
    for k, ch in enumerate(chords):
        sl = slice(k * seg, (k + 1) * seg if k < 3 else n)
        tt = t[sl] - t[sl][0]
        env = np.minimum(1, tt / 0.15) * np.minimum(1, (tt[-1] - tt + 1e-3) / 0.15)
        pad_l = sum(np.sin(2 * np.pi * f * 1.002 * tt) + 0.3 * np.sin(4 * np.pi * f * tt) for f in ch)
        pad_r = sum(np.sin(2 * np.pi * f * 0.998 * tt) + 0.3 * np.sin(4 * np.pi * f * tt) for f in ch)
        bass = np.sin(2 * np.pi * ch[0] / 2 * tt) * (0.6 + 0.4 * np.sin(2 * np.pi * 2 * tt) ** 2)
        left[sl] += env * (0.18 * pad_l + 0.5 * bass)
        right[sl] += env * (0.18 * pad_r + 0.5 * bass)
    # charleston : bruit court toutes les 0,25 s
    hat = np.zeros(n)
    step = int(0.25 * sr)
    hl = int(0.03 * sr)
    burst = RNG.standard_normal(hl) * np.exp(-np.linspace(0, 8, hl))
    sos = butter(4, 6000, "highpass", fs=sr, output="sos")
    burst = sosfilt(sos, burst)
    for i in range(0, n - hl, step):
        hat[i:i + hl] += burst * (0.25 if (i // step) % 2 else 0.12)
    y = np.stack([left + hat * 0.8, right + hat], axis=1)
    y /= np.max(np.abs(y))
    return (0.8 * y).astype(np.float32)


def synth_rain(duration: float = 6.0, sr: int = 48000) -> np.ndarray:
    n = int(duration * sr)
    white = RNG.standard_normal((n, 2))
    # bruit rose approché (filtre de Paul Kellet simplifié)
    b = [0.049922035, -0.095993537, 0.050612699, -0.004408786]
    a = [1, -2.494956002, 2.017265875, -0.522189400]
    pink = lfilter(b, a, white, axis=0)
    sos = butter(2, [300, 9000], "bandpass", fs=sr, output="sos")
    rain = sosfilt(sos, pink, axis=0)
    drops = np.zeros((n, 2))
    for _ in range(int(duration * 25)):
        p = RNG.integers(0, n - 2000)
        dl = RNG.integers(200, 1200)
        drops[p:p + dl, RNG.integers(0, 2)] += RNG.standard_normal(dl) * np.exp(-np.linspace(0, 10, dl)) * 0.6
    y = rain / np.max(np.abs(rain)) * 0.5 + drops * 0.3
    return (y / np.max(np.abs(y)) * 0.6).astype(np.float32)


def generate_media() -> dict[str, Path]:
    MEDIA.mkdir(parents=True, exist_ok=True)
    files: dict[str, Path] = {}
    for i, d in enumerate((5.5, 4.2, 6.0), start=1):
        p = MEDIA / f"voix_A_partie{i}.wav"
        sf.write(p, synth_voice(d, 22050, 115, seed=10 + i), 22050, subtype="PCM_16")
        files[f"A{i}"] = p
    for i, d in enumerate((4.8, 3.6), start=1):
        p = MEDIA / f"voix_B_partie{i}.wav"
        sf.write(p, synth_voice(d, 44100, 210, seed=20 + i), 44100, subtype="PCM_16")
        files[f"B{i}"] = p
    files["music"] = MEDIA / "musique_boucle.wav"
    sf.write(files["music"], synth_music(), 48000, subtype="PCM_16")
    files["rain"] = MEDIA / "ambiance_pluie.wav"
    sf.write(files["rain"], synth_rain(), 48000, subtype="PCM_16")
    return files


def build_project(files: dict[str, Path]):
    from module_mixage import api
    from module_mixage.core import editing
    from module_mixage.core.audio_io import AudioLibrary
    from module_mixage.core.models import TrackKind
    from module_mixage.integration.contracts import TrackSpec, write_tracks_manifest

    # 1) manifeste simulant la sortie du groupe 1 (voix séparées et nettoyées)
    g1 = DEMO / "groupe1_simule"
    g1.mkdir(parents=True, exist_ok=True)
    write_tracks_manifest(g1 / "manifest.json", [
        TrackSpec(path=str(files["A1"]), name="Intervenant A", role="voix_principale"),
        TrackSpec(path=str(files["B1"]), name="Intervenant B", role="voix_secondaire"),
    ], producer="groupe1.simulation (groupe 2)", source="entretien_simule.wav")

    proj = api.create_project("Démonstration AudioVision — groupe 2")
    lib = AudioLibrary(proj.sample_rate, proj.channels)
    va = proj.track_by_name(TrackKind.VOIX_PRINCIPALE.label)
    vb = proj.track_by_name(TrackKind.VOIX_SECONDAIRE.label)
    mu = proj.track_by_name(TrackKind.MUSIQUE.label)
    am = proj.track_by_name(TrackKind.AMBIANCE.label)
    va.name, vb.name = "Voix principale (A)", "Voix secondaire (B)"

    # 2) dialogue : A1+A2 assemblés sans silence avec un fondu enchaîné, puis B1, A3, B2
    intro = 2.0
    a1 = editing.add_clip(proj, va, str(files["A1"]), lib, start=intro)
    a2 = editing.add_clip(proj, va, str(files["A2"]), lib)              # bout à bout
    editing.crossfade(proj, a1.id, a2.id, 0.15)
    b1 = editing.add_clip(proj, vb, str(files["B1"]), lib, start=a2.end + 0.4)
    a3 = editing.add_clip(proj, va, str(files["A3"]), lib, start=b1.end + 0.3)
    # A3 : on supprime la fin pour montrer la découpe
    _, a3_tail = editing.split_clip(proj, a3.id, a3.start + 4.6)
    editing.delete_clip(proj, a3_tail.id)
    editing.set_fades(proj, a3.id, fade_out=0.3)
    editing.add_clip(proj, vb, str(files["B2"]), lib, start=a3.end + 0.35)
    vb.pan = 0.25
    va.pan = -0.1

    # 3) musique bouclée pour couvrir toutes les voix, ducking actif
    editing.add_clip(proj, mu, str(files["music"]), lib, start=0.0)
    editing.fit_music_to_voices(proj, mu.id, start=0.0, fade_in=1.5, fade_out=3.0, tail=2.5)
    mu.volume_db = -9.0

    # 4) ambiance : pluie bouclée sur toute la durée, très bas
    editing.add_clip(proj, am, str(files["rain"]), lib, start=0.0)
    editing.fit_music_to_voices(proj, am.id, start=0.0, end=mu.end, fade_in=2.0, fade_out=3.0)
    am.volume_db = -22.0

    proj.ducking.enabled = True
    proj.ducking.depth_db = 10.0
    path = api.save_project(proj, DEMO / "projet_demo.avproj")
    return proj, lib, path


def main():
    from module_mixage import api

    files = generate_media()
    proj, lib, path = build_project(files)
    print("Projet :", path)
    exports = DEMO / "exports"
    exports.mkdir(exist_ok=True)
    for f in exports.glob("mix_demo*"):
        f.unlink()
    res = api.mix_project(proj, exports / "mix_demo.wav", format="both", library=lib,
                          progress=lambda f, m: None)
    print("Export :", res.path, res.other_paths, f"{res.duration:.2f} s", f"crête {res.peak_dbfs} dBFS")


if __name__ == "__main__":
    main()
