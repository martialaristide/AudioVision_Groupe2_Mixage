"""Procédure de test du module 2 : exécute les tests et produit un rapport de résultats.

Usage ::

    python scripts/run_test_procedure.py

1. lance la suite pytest (tests automatiques, y compris l'interface en mode sans écran) ;
2. régénère la démonstration (``scripts/generate_demo.py``) et mesure le mixage exporté ;
3. écrit ``tests/RESULTATS_TESTS.md`` (tableau des tests et mesures observées).
"""

from __future__ import annotations

import os
import platform
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

REQ = {
    "test_1_": "§5.4-1 Assemblage de 3 fichiers, continuité",
    "test_1b_": "§5.4-1 Réorganisation + assemblage sans silence",
    "test_2_": "§5.4-2 Voix + musique à plusieurs niveaux",
    "test_2b_": "§5.1 Ducking",
    "test_3_": "§5.4-3 Musique plus courte que la voix (répétition)",
    "test_3b_": "§5.1 Point de départ / fin de la musique",
    "test_4_": "§5.4-4 Fondus et transitions sans clic",
    "test_4b_": "§5.1 Courbes de fondu",
    "test_5_": "§5.4-5 Durée exportée et absence de saturation",
}


def requirement(name: str) -> str:
    for k, v in sorted(REQ.items(), key=lambda kv: -len(kv[0])):
        if name.startswith(k):
            return v
    return "Test complémentaire"


def run_pytest() -> list[dict]:
    xml = ROOT / "tests" / ".junit.xml"
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", f"--junitxml={xml}"], cwd=ROOT, env=env)
    rows = []
    for tc in ET.parse(xml).getroot().iter("testcase"):
        status = "✅ réussi"
        if tc.find("failure") is not None or tc.find("error") is not None:
            status = "❌ échec"
        elif tc.find("skipped") is not None:
            status = "⏭ ignoré"
        rows.append({"file": tc.get("classname", "").split(".")[-1], "name": tc.get("name"),
                     "time": float(tc.get("time", 0)), "status": status})
    xml.unlink(missing_ok=True)
    return rows


def measure_demo() -> list[tuple[str, str]]:
    import numpy as np
    import soundfile as sf
    from module_mixage.core.audio_io import read_audio
    from module_mixage.core.models import Project

    subprocess.run([sys.executable, str(ROOT / "scripts" / "generate_demo.py")], cwd=ROOT, check=True)
    proj = Project.load(ROOT / "demo" / "projet_demo.avproj")
    wav, sr = sf.read(ROOT / "demo" / "exports" / "mix_demo.wav", always_2d=True)
    mp3, msr = read_audio(ROOT / "demo" / "exports" / "mix_demo.mp3")
    expected = proj.duration
    peak = 20 * np.log10(np.max(np.abs(wav)))
    mp3_peak = 20 * np.log10(np.max(np.abs(mp3)))
    n_clips = sum(len(t.clips) for t in proj.tracks)
    return [
        ("Pistes / clips du projet de démonstration", f"{len(proj.tracks)} pistes, {n_clips} clips"),
        ("Durée attendue (fin du dernier clip)", f"{expected:.3f} s"),
        ("Durée du WAV exporté", f"{wav.shape[0] / sr:.3f} s ({wav.shape[0]} échantillons à {sr} Hz)"),
        ("Durée du MP3 exporté", f"{mp3.shape[0] / msr:.3f} s (écart dû au remplissage de l'encodeur)"),
        ("Crête du WAV", f"{peak:.2f} dBFS (plafond -1 dBFS)"),
        ("Crête du MP3", f"{mp3_peak:.2f} dBFS"),
        ("Échantillons saturés (valeur absolue ≥ 1)", f"WAV : {int(np.sum(np.abs(wav) >= 1.0))}, MP3 : {int(np.sum(np.abs(mp3) >= 1.0))}"),
    ]


def main():
    rows = run_pytest()
    demo = measure_demo()
    ok = sum(r["status"].startswith("✅") for r in rows)
    out = ROOT / "tests" / "RESULTATS_TESTS.md"
    lines = [
        "# Résultats des tests — Module 2 (montage et mixage audio)",
        "",
        f"Généré le {datetime.now():%d/%m/%Y à %H:%M} par `scripts/run_test_procedure.py` "
        f"— Python {platform.python_version()}, {platform.system()} {platform.release()}.",
        "",
        f"**{ok} / {len(rows)} tests réussis.**",
        "",
        "## Tests automatiques",
        "",
        "| Fichier | Test | Exigence couverte | Résultat | Durée |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| {r['file']} | `{r['name']}` | {requirement(r['name'])} | {r['status']} | {r['time']:.2f} s |")
    lines += ["", "## Mesures sur le projet de démonstration", "", "| Mesure | Valeur observée |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in demo]
    lines += ["", "## Vérifications manuelles (à refaire lors de la soutenance)", "",
              "| # | Action | Résultat attendu |", "|---|---|---|",
              "| M1 | Ouvrir `demo/projet_demo.avproj`, appuyer sur Espace | La pré-écoute démarre, la tête de lecture défile |",
              "| M2 | Écouter la transition A1 → A2 (≈ 7,4 s) | Enchaînement sans clic ni silence |",
              "| M3 | Écouter la musique quand B parle | La musique baisse puis remonte (ducking) |",
              "| M4 | Désactiver le ducking (onglet Mixage) et réécouter | La musique reste au même niveau |",
              "| M5 | Glisser le volume « Musique » pendant la lecture | La pré-écoute se met à jour après ~0,4 s |",
              "| M6 | Ctrl+Z après plusieurs modifications | Chaque modification est annulée dans l'ordre |",
              "| M7 | Exporter en WAV + MP3 et ouvrir dans un lecteur externe | Lecture correcte, durée identique |", ""]
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"{ok}/{len(rows)} tests réussis — rapport : {out}")
    return 0 if ok == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
