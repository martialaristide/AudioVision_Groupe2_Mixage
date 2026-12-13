"""Tests des contrats d'échange avec les groupes 1 et 3 (simulés)."""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest
import soundfile as sf

from conftest import SR, ROOT, bursts, tone
from module_mixage import api
from module_mixage.core.errors import ContractError
from module_mixage.core.models import TrackKind
from module_mixage.integration.contracts import TrackSpec, parse_tracks_payload, write_tracks_manifest


@pytest.fixture
def group1_output(tmp_path):
    """Simule la sortie du groupe 1 : deux voix séparées (16 kHz mono) + manifeste."""
    d = tmp_path / "groupe1"
    d.mkdir()
    sf.write(d / "voix_1.wav", bursts(4.0, 0.5, 0.5, sr=16000), 16000)
    sf.write(d / "voix_2.wav", bursts(4.0, 0.3, 0.7, sr=16000, freq=500), 16000)
    man = write_tracks_manifest(d / "manifest.json", [
        TrackSpec(path=str(d / "voix_1.wav"), name="Alice", role="voix_principale",
                  sample_rate=16000, channels=1, duration=4.0),
        TrackSpec(path=str(d / "voix_2.wav"), name="Bob", role="voix_secondaire",
                  sample_rate=16000, channels=1, duration=4.0),
    ], producer="test")
    return d, man


def test_manifeste_groupe1(group1_output):
    d, man = group1_output
    data = json.loads(Path(man).read_text(encoding="utf-8"))
    assert data["schema"] == "audiovision.tracks/v1"
    assert data["tracks"][0]["path"] == "voix_1.wav"           # relatif au manifeste
    proj = api.create_project()
    tracks = api.import_group1_tracks(proj, man)
    assert [t.kind for t in tracks] == [TrackKind.VOIX_PRINCIPALE, TrackKind.VOIX_SECONDAIRE]
    # les deux voix commencent à 0 : la synchronisation de l'enregistrement d'origine est conservée
    assert all(t.clips[0].start == 0.0 for t in tracks)
    assert proj.metadata.get("import_warnings") == []


@pytest.mark.parametrize("kind", ["dossier", "liste", "dicts", "objets"])
def test_formes_d_entree_acceptees(group1_output, kind):
    d, _ = group1_output
    wavs = [d / "voix_1.wav", d / "voix_2.wav"]

    @dataclass
    class Resultat:          # forme possible d'un objet renvoyé par le groupe 1
        path: str
        name: str = ""

    payload = {
        "dossier": str(d),
        "liste": [str(w) for w in wavs],
        "dicts": [{"path": str(w), "name": w.stem} for w in wavs],
        "objets": [Resultat(str(w)) for w in wavs],
    }[kind]
    specs = parse_tracks_payload(payload)
    assert [Path(s.path).name for s in specs] == ["voix_1.wav", "voix_2.wav"]


def test_incoherences_signalees(group1_output):
    d, _ = group1_output
    proj = api.create_project()
    api.import_group1_tracks(proj, [{"path": str(d / "voix_1.wav"), "sample_rate": 44100, "duration": 9.0}])
    w = proj.metadata["import_warnings"]
    assert any("44100" in x for x in w) and any("durée" in x for x in w)


def test_contrat_invalide(tmp_path):
    with pytest.raises(ContractError):
        parse_tracks_payload({"schema": "inconnu/v9", "tracks": []})
    with pytest.raises(ContractError):
        parse_tracks_payload([{"nom": "sans chemin"}])
    with pytest.raises(ContractError):
        api.import_group1_tracks(api.create_project(), [str(tmp_path / "absent.wav")])


def test_parcours_complet_groupe1_vers_groupe3(group1_output, tmp_path):
    """Scénario de démonstration §12, étapes 3 à 5, vu du module 2."""
    d, man = group1_output
    music = tmp_path / "musique.wav"
    sf.write(music, tone(440, 1.5, sr=44100, ch=2, amp=0.4), 44100)
    res = api.quick_mix([d / "voix_1.wav", d / "voix_2.wav"], tmp_path / "mix" / "final.wav",
                        music=music, music_db=-12)
    assert Path(res.path).exists() and res.sample_rate == 48000 and res.channels == 2
    assert res.duration == pytest.approx(4.0 + 1.0, abs=0.01)    # voix + 1 s de queue musicale
    man_out = json.loads(Path(res.manifest_path).read_text(encoding="utf-8"))
    assert man_out["schema"] == "audiovision.mix/v1" and man_out["path"] == "final.wav"


def test_ligne_de_commande(group1_output, tmp_path):
    d, man = group1_output
    proj = tmp_path / "p.avproj"
    run = lambda *a: subprocess.run([sys.executable, "-m", "module_mixage", *a], cwd=ROOT,
                                    capture_output=True, text=True, timeout=120)
    r = run("import-group1", man, "-o", str(proj))
    assert r.returncode == 0, r.stderr
    r = run("mix", str(proj), "-o", str(tmp_path / "cli.wav"), "--format", "both")
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["format"] == "wav" and out["other_paths"][0].endswith(".mp3")
    r = run("mix", str(tmp_path / "absent.avproj"), "-o", str(tmp_path / "x.wav"))
    assert r.returncode == 1 and "Erreur" in r.stderr


def test_module_info():
    from module_mixage.integration.group3_adapter import module_info
    info = module_info()
    assert info["group"] == 2 and "widget" in info["entry_points"]
