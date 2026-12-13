"""Tests unitaires : opérations de montage, fichiers projet, sécurité des fichiers, formats."""

from __future__ import annotations

import hashlib
import json
import shutil

import numpy as np
import pytest
import soundfile as sf

from conftest import SR, bursts, tone
from module_mixage import api
from module_mixage.core import editing
from module_mixage.core.audio_io import AudioLibrary, probe
from module_mixage.core.engine import render_project, render_track, project_length_samples
from module_mixage.core.errors import AudioFormatError, MixageError, ProjectError
from module_mixage.core.models import Project, TrackKind


def _proj(ch=1):
    return api.create_project("t", SR, ch), AudioLibrary(SR, ch)


def test_decoupe_sans_modification_du_son(make_wav):
    proj, lib = _proj()
    (c,) = api.import_files(proj, [make_wav("v.wav", tone(330, 2.0, amp=0.4))], TrackKind.VOIX_PRINCIPALE, lib)
    before, _ = render_project(proj, lib)
    left, right = editing.split_clip(proj, c.id, 0.7)
    assert left.duration == pytest.approx(0.7) and right.start == pytest.approx(0.7)
    assert right.in_point == pytest.approx(0.7)
    after, _ = render_project(proj, lib)
    np.testing.assert_allclose(before, after, atol=1e-6)   # coupe invisible à l'écoute


def test_decoupe_clip_boucle_sans_modification_du_son(make_wav):
    proj, lib = _proj()
    api.import_files(proj, [make_wav("v.wav", bursts(8.0, 1, 1))], TrackKind.VOIX_PRINCIPALE, lib)
    mt = proj.track_by_name("Musique")
    mt.volume_db = 0
    api.import_files(proj, [make_wav("m.wav", tone(500, 1.5, amp=0.3))], mt, lib)
    c = api.fit_music_to_voices(proj, mt, fade_in=0, fade_out=0)
    before = render_track(mt, proj, lib, project_length_samples(proj))
    editing.split_clip(proj, c.id, 3.3)
    after = render_track(mt, proj, lib, project_length_samples(proj))
    np.testing.assert_allclose(before, after, atol=1e-6)


def test_deplacer_supprimer_dupliquer_refermer(make_wav):
    proj, lib = _proj()
    files = [make_wav(f"x{i}.wav", tone(200, 1.0)) for i in range(3)]
    a, b, c = api.import_files(proj, files, TrackKind.VOIX_PRINCIPALE, lib)
    vb = proj.track_by_name("Voix secondaire")
    editing.move_clip(proj, b.id, 5.0, vb.id)
    assert b in vb.clips and b.start == 5.0
    editing.move_clip(proj, b.id, -3.0)
    assert b.start == 0.0                       # jamais de position négative
    d = editing.duplicate_clip(proj, c.id)
    assert d.start == pytest.approx(c.end) and d.id != c.id
    editing.delete_clip(proj, c.id, ripple=True)
    assert d.start == pytest.approx(2.0)        # le trou est refermé
    with pytest.raises(ProjectError):
        editing.delete_clip(proj, "inexistant")


def test_trim_limite_par_la_source(make_wav):
    proj, lib = _proj()
    (c,) = api.import_files(proj, [make_wav("v.wav", tone(200, 2.0))], TrackKind.VOIX_PRINCIPALE, lib)
    editing.trim_clip(proj, c.id, new_start=0.5)
    assert (c.start, c.in_point, c.duration) == pytest.approx((0.5, 0.5, 1.5))
    editing.trim_clip(proj, c.id, new_end=10.0)    # impossible d'aller au-delà du fichier
    assert c.end == pytest.approx(2.0)
    editing.trim_clip(proj, c.id, new_start=-5)     # ni avant le début du fichier
    assert c.in_point == 0.0 and c.start == 0.0


def test_reechantillonnage_et_canaux(make_wav):
    proj, lib = _proj(ch=2)
    f = make_wav("v22.wav", tone(300, 1.0, sr=22050), sr=22050)
    (c,) = api.import_files(proj, [f], TrackKind.VOIX_PRINCIPALE, lib)
    assert c.duration == pytest.approx(1.0)
    src = lib.get(f)
    assert src.data.shape == (48000, 2)
    np.testing.assert_allclose(src.data[:, 0], src.data[:, 1])


def test_projet_sauvegarde_chemins_relatifs(make_wav, tmp_path):
    proj, lib = _proj()
    media = tmp_path / "projet" / "medias"
    media.mkdir(parents=True)
    f = media / "voix.wav"
    sf.write(f, tone(200, 1.0), SR)
    api.import_files(proj, [str(f)], TrackKind.VOIX_PRINCIPALE, lib)
    proj.ducking.enabled = True
    path = api.save_project(proj, tmp_path / "projet" / "essai")
    data = json.loads(open(path, encoding="utf-8").read())
    src = data["tracks"][0]["clips"][0]["source"]
    assert src == "medias/voix.wav"             # chemin relatif portable
    # on déplace tout le dossier : le projet reste valide
    shutil.move(str(tmp_path / "projet"), str(tmp_path / "ailleurs"))
    p2 = Project.load(tmp_path / "ailleurs" / "essai.avproj")
    assert p2.ducking.enabled
    mix, _ = render_project(p2)
    assert mix.shape[0] == SR


def test_projet_corrompu(tmp_path):
    bad = tmp_path / "x.avproj"
    bad.write_text("{pas du json", encoding="utf-8")
    with pytest.raises(ProjectError):
        Project.load(bad)
    bad.write_text(json.dumps({"schema": "autre"}), encoding="utf-8")
    with pytest.raises(ProjectError):
        Project.load(bad)


def test_fichiers_originaux_jamais_ecrases(make_wav, tmp_path):
    f = make_wav("orig.wav", tone(200, 1.0))
    digest = hashlib.sha256(open(f, "rb").read()).hexdigest()
    proj, lib = _proj()
    api.import_files(proj, [f], TrackKind.VOIX_PRINCIPALE, lib)
    with pytest.raises(MixageError):
        api.mix_project(proj, f)                 # sortie = source : refusé
    r1 = api.mix_project(proj, tmp_path / "out.wav", library=lib)
    r2 = api.mix_project(proj, tmp_path / "out.wav", library=lib)
    assert r1.path != r2.path and r2.path.endswith("out_1.wav")   # pas d'écrasement par défaut
    assert hashlib.sha256(open(f, "rb").read()).hexdigest() == digest


def test_erreurs_lisibles(tmp_path):
    with pytest.raises(AudioFormatError, match="introuvable"):
        probe(tmp_path / "absent.wav")
    empty = tmp_path / "vide.wav"
    empty.write_bytes(b"")
    with pytest.raises(AudioFormatError, match="vide"):
        probe(empty)
    junk = tmp_path / "faux.wav"
    junk.write_bytes(b"RIFF n'importe quoi")
    with pytest.raises(AudioFormatError):
        probe(junk)
    proj = api.create_project()
    with pytest.raises(ProjectError, match="vide"):
        api.mix_project(proj, tmp_path / "x.wav")


def test_import_mp3_via_ffmpeg_ou_soundfile(make_wav, tmp_path):
    proj, lib = _proj(ch=2)
    src = make_wav("m.wav", tone(440, 2.0, ch=2, amp=0.3))
    api.mix_project(_single(src), tmp_path / "m.mp3", format="mp3")
    info = probe(tmp_path / "m.mp3")
    assert info.sample_rate == SR and abs(info.duration - 2.0) < 0.06
    (c,) = api.import_files(proj, [tmp_path / "m.mp3"], TrackKind.MUSIQUE, lib)
    assert abs(c.duration - 2.0) < 0.06


def _single(path):
    p = api.create_project("s", SR, 2)
    api.import_files(p, [path], TrackKind.MUSIQUE)
    p.track_by_name("Musique").volume_db = 0
    return p


def test_annulation_par_evenement(make_wav):
    import threading
    from module_mixage.core.engine import RenderCancelled
    proj, lib = _proj()
    api.import_files(proj, [make_wav("v.wav", tone(200, 1.0))], TrackKind.VOIX_PRINCIPALE, lib)
    ev = threading.Event()
    ev.set()
    with pytest.raises(RenderCancelled):
        render_project(proj, lib, cancel=ev)


def test_solo_et_muet(make_wav):
    proj, lib = _proj()
    api.import_files(proj, [make_wav("a.wav", tone(200, 1.0, amp=0.3))], TrackKind.VOIX_PRINCIPALE, lib)
    mt = proj.track_by_name("Musique")
    api.import_files(proj, [make_wav("b.wav", tone(900, 1.0, amp=0.3))], mt, lib)
    mt.solo = True
    solo, _ = render_project(proj, lib)
    np.testing.assert_allclose(solo, render_track(mt, proj, lib, SR), atol=1e-6)
    mt.solo, mt.mute = False, True
    muted, _ = render_project(proj, lib)
    np.testing.assert_allclose(muted, render_track(proj.tracks[0], proj, lib, SR), atol=1e-6)


def test_panoramique(make_wav):
    proj, lib = _proj(ch=2)
    (c,) = api.import_files(proj, [make_wav("a.wav", tone(200, 1.0, amp=0.3))], TrackKind.VOIX_PRINCIPALE, lib)
    proj.tracks[0].pan = -1.0
    mix, _ = render_project(proj, lib)
    assert np.max(np.abs(mix[:, 1])) < 1e-6 and np.max(np.abs(mix[:, 0])) > 0.29
