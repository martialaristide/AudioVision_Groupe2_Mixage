"""Tests exigés par le cahier des charges (§5.4) pour le module 2.

1. Assembler trois fichiers audio successifs et vérifier la continuité.
2. Mélanger une voix et une musique de fond avec plusieurs niveaux musicaux.
3. Tester une musique plus courte que la voix et vérifier la répétition.
4. Tester les fondus et vérifier l'absence de clics aux transitions.
5. Vérifier que le fichier exporté conserve la durée attendue et ne présente pas de saturation.
"""

from __future__ import annotations

import numpy as np
import pytest
import soundfile as sf

from conftest import SR, bursts, rms_db, tone
from module_mixage import api
from module_mixage.core import editing
from module_mixage.core.audio_io import AudioLibrary, read_audio
from module_mixage.core.engine import render_project, render_track, project_length_samples
from module_mixage.core.models import TrackKind


def _project(channels=1):
    p = api.create_project("test", sample_rate=SR, channels=channels, default_tracks=True)
    return p, AudioLibrary(SR, channels)


# --------------------------------------------------------------------------- 1
def test_1_assemblage_trois_fichiers_continuite(make_wav):
    parts = [tone(220, 1.3, amp=0.4), tone(330, 0.77, amp=0.4), tone(440, 2.011, amp=0.4)]
    files = [make_wav(f"p{i}.wav", d) for i, d in enumerate(parts)]
    proj, lib = _project()
    proj.master.anti_click_ms = 0.0            # comparaison bit à bit
    clips = api.import_files(proj, files, TrackKind.VOIX_PRINCIPALE, lib)
    # les clips se suivent à l'échantillon près
    for a, b in zip(clips, clips[1:]):
        assert round(b.start * SR) == round(a.start * SR) + round(a.duration * SR)
    mix, stats = render_project(proj, lib)
    expected = np.concatenate(parts)
    assert mix.shape[0] == expected.shape[0], "durée totale = somme des durées"
    np.testing.assert_allclose(mix[:, 0], expected[:, 0], atol=1e-6)
    # aucun silence aux jonctions
    for j in np.cumsum([p.shape[0] for p in parts])[:-1]:
        window = np.abs(mix[j - 48:j + 48, 0])
        assert np.max(window) > 0.05


def test_1b_assemblage_apres_reordonnancement_sans_silence(make_wav):
    files = [make_wav(f"q{i}.wav", tone(200 + 100 * i, 0.5 + 0.1 * i, amp=0.3)) for i in range(3)]
    proj, lib = _project()
    clips = api.import_files(proj, files, TrackKind.VOIX_PRINCIPALE, lib)
    track = proj.track_by_name(TrackKind.VOIX_PRINCIPALE.label)
    # on change l'ordre : 3, 1, 2, puis on assemble
    editing.assemble(proj, track.id, [clips[2].id, clips[0].id, clips[1].id])
    ordered = track.sorted_clips()
    assert [c.id for c in ordered] == [clips[2].id, clips[0].id, clips[1].id]
    assert ordered[0].start == 0.0
    total = sum(round(c.duration * SR) for c in clips)
    assert project_length_samples(proj) == total


# --------------------------------------------------------------------------- 2
@pytest.mark.parametrize("music_db", [-6.0, -12.0, -18.0, -24.0])
def test_2_voix_et_musique_plusieurs_niveaux(make_wav, music_db):
    voice = bursts(6.0, on=1.0, off=1.0, freq=300)
    music = tone(1000, 6.0, amp=0.3)
    proj, lib = _project()
    api.import_files(proj, [make_wav("voix.wav", voice)], TrackKind.VOIX_PRINCIPALE, lib)
    mt = proj.track_by_name(TrackKind.MUSIQUE.label)
    api.import_files(proj, [make_wav("musique.wav", music)], mt, lib)
    mt.volume_db = music_db
    proj.master.limiter = False
    mix, _ = render_project(proj, lib)
    # dans les silences de la voix (1,2 s -> 1,8 s), seule la musique est présente
    seg = mix[int(1.2 * SR):int(1.8 * SR), 0]
    assert rms_db(seg) == pytest.approx(rms_db(music[:, 0]) + music_db, abs=0.1)
    # la voix reste au même niveau quel que soit le volume musical
    music_track = render_track(mt, proj, lib, mix.shape[0])
    voice_part = mix[int(0.2 * SR):int(0.8 * SR), 0] - music_track[int(0.2 * SR):int(0.8 * SR), 0]
    assert rms_db(voice_part) == pytest.approx(rms_db(voice[int(0.2 * SR):int(0.8 * SR), 0]), abs=0.1)


def test_2b_ducking_baisse_la_musique_sous_la_voix(make_wav):
    voice = bursts(8.0, on=2.0, off=2.0, freq=300)
    music = tone(1000, 8.0, amp=0.3)
    proj, lib = _project()
    api.import_files(proj, [make_wav("voix.wav", voice)], TrackKind.VOIX_PRINCIPALE, lib)
    mt = proj.track_by_name(TrackKind.MUSIQUE.label)
    api.import_files(proj, [make_wav("musique.wav", music)], mt, lib)
    mt.volume_db = 0.0
    proj.ducking.enabled = True
    proj.ducking.depth_db = 12.0
    proj.ducking.release = 0.2
    proj.ducking.hold = 0.2
    proj.master.limiter = False
    mix, _ = render_project(proj, lib)
    music_only = mix[:, 0] - voice[:mix.shape[0], 0]
    during_voice = rms_db(music_only[int(0.8 * SR):int(1.6 * SR)])
    between = rms_db(music_only[int(3.3 * SR):int(3.85 * SR)])
    assert between == pytest.approx(rms_db(music), abs=0.3)
    assert during_voice == pytest.approx(rms_db(music) - 12.0, abs=0.5)


# --------------------------------------------------------------------------- 3
def test_3_musique_plus_courte_que_la_voix_repetition(make_wav):
    voice = bursts(20.0, on=1.5, off=0.5, freq=250)
    music_src = tone(500, 3.0, amp=0.4) * np.linspace(0.5, 1.0, int(3.0 * SR))[:, None]
    proj, lib = _project()
    api.import_files(proj, [make_wav("voix.wav", voice)], TrackKind.VOIX_PRINCIPALE, lib)
    mt = proj.track_by_name(TrackKind.MUSIQUE.label)
    api.import_files(proj, [make_wav("musique.wav", music_src)], mt, lib)
    mt.volume_db = 0.0
    clip = api.fit_music_to_voices(proj, mt, fade_in=0.0, fade_out=0.0, tail=1.0, loop_crossfade=0.05)
    assert clip.loop and clip.start == 0.0
    assert clip.end == pytest.approx(21.0)
    music = render_track(mt, proj, lib, project_length_samples(proj))[:, 0]
    assert music.shape[0] == 21 * SR
    # aucune fenêtre de 100 ms silencieuse : la musique couvre toute la voix
    win = int(0.1 * SR)
    levels = [rms_db(music[i:i + win]) for i in range(0, music.shape[0] - win, win)]
    assert min(levels) > -20
    # la musique se répète bien (période = 3 s - fondu de boucle 0,05 s)
    period = int((3.0 - 0.05) * SR)
    a = music[int(0.5 * SR):int(0.5 * SR) + SR]
    b = music[int(0.5 * SR) + period:int(0.5 * SR) + period + SR]
    np.testing.assert_allclose(a, b, atol=1e-4)


def test_3b_point_de_depart_et_fin_de_la_musique(make_wav):
    voice = bursts(10.0, on=1.0, off=0.5)
    music_src = tone(500, 6.0, amp=0.4)
    proj, lib = _project()
    api.import_files(proj, [make_wav("voix.wav", voice)], TrackKind.VOIX_PRINCIPALE, lib)
    mt = proj.track_by_name(TrackKind.MUSIQUE.label)
    api.import_files(proj, [make_wav("musique.wav", music_src)], mt, lib)
    clip = api.fit_music_to_voices(proj, mt, start=1.0, end=9.0, source_in=1.0, source_out=3.0)
    assert (clip.start, clip.end, clip.in_point, clip.loop_end) == (1.0, 9.0, 1.0, 3.0)
    music = render_track(mt, proj, lib, project_length_samples(proj))[:, 0]
    assert np.max(np.abs(music[:int(0.99 * SR)])) == 0.0         # rien avant le départ
    assert rms_db(music[int(9.01 * SR):]) < -100                   # rien après la fin


# --------------------------------------------------------------------------- 4
def _max_step(x):
    """Indicateur de clic : dérivée seconde maximale.

    Pour une sinusoïde d'amplitude A, |d²x| <= A·(2πf/sr)² (très petit) ;
    une discontinuité (clic) produit une dérivée seconde du même ordre que le saut.
    """
    return float(np.max(np.abs(np.diff(x, n=2))))


def test_4_fondus_sans_clic(make_wav):
    # deux sons coupés en plein milieu d'une période : sans fondu -> clic garanti
    a = tone(440, 1.0013, amp=0.6, phase=0.3)
    b = tone(660, 1.0007, amp=0.6, phase=1.7)
    steady = max(_max_step(a[:, 0]), _max_step(b[:, 0]))
    fa, fb = make_wav("a.wav", a), make_wav("b.wav", b)

    # référence : sans fondu ni anti-clic, la discontinuité est détectée
    proj, lib = _project()
    proj.master.anti_click_ms = 0
    proj.master.limiter = False
    api.import_files(proj, [fa, fb], TrackKind.VOIX_PRINCIPALE, lib)
    raw, _ = render_project(proj, lib)
    assert _max_step(raw[:, 0]) > 20 * steady

    # avec l'anti-clic automatique (3 ms) : plus de saut
    proj, lib = _project()
    proj.master.limiter = False
    api.import_files(proj, [fa, fb], TrackKind.VOIX_PRINCIPALE, lib)
    mix, _ = render_project(proj, lib)
    assert _max_step(mix[:, 0]) <= 2.5 * steady

    # avec un fondu enchaîné à puissance constante
    proj, lib = _project()
    proj.master.limiter = False
    ca, cb = api.import_files(proj, [fa, fb], TrackKind.VOIX_PRINCIPALE, lib)
    editing.crossfade(proj, ca.id, cb.id, 0.2)
    editing.set_fades(proj, ca.id, fade_in=0.1)
    editing.set_fades(proj, cb.id, fade_out=0.3)
    mix, _ = render_project(proj, lib)
    assert _max_step(mix[:, 0]) <= 2.5 * steady
    assert mix.shape[0] == a.shape[0] + b.shape[0] - int(0.2 * SR)
    assert abs(mix[0, 0]) < 0.01 and abs(mix[-1, 0]) < 0.01


@pytest.mark.parametrize("curve", ["linear", "equal_power", "logarithmic", "s_curve"])
def test_4b_courbes_de_fondu_monotones(make_wav, curve):
    proj, lib = _project()
    proj.master.limiter = False
    proj.master.anti_click_ms = 0
    dc = np.full((SR, 1), 0.5, dtype=np.float32)
    (c,) = api.import_files(proj, [make_wav("dc.wav", dc)], TrackKind.AUTRE, lib)
    editing.set_fades(proj, c.id, 0.3, 0.3, curve)
    mix, _ = render_project(proj, lib)
    env = mix[:, 0]
    fi = env[:int(0.3 * SR)]
    assert np.all(np.diff(fi) >= -1e-7) and fi[0] < 0.01 and fi[-1] > 0.49


# --------------------------------------------------------------------------- 5
def test_5_export_duree_et_absence_de_saturation(make_wav, tmp_path):
    loud = [tone(f, 3.25, ch=2, amp=0.9) for f in (110, 165, 247)]
    proj, lib = _project(channels=2)
    kinds = [TrackKind.VOIX_PRINCIPALE, TrackKind.MUSIQUE, TrackKind.AMBIANCE]
    for i, (d, k) in enumerate(zip(loud, kinds)):
        t = proj.track_by_name(k.label)
        t.volume_db = 0.0
        api.import_files(proj, [make_wav(f"loud{i}.wav", d)], t, lib)
    mix, stats = render_project(proj, lib)
    assert stats.clipped_before_limiter, "la somme saturerait sans limiteur"

    res = api.mix_project(proj, tmp_path / "final.wav", format="both", library=lib)
    wav, sr = sf.read(res.path, always_2d=True)
    assert sr == SR and wav.shape == (int(3.25 * SR), 2), "durée exacte à l'échantillon près"
    assert np.max(np.abs(wav)) <= 10 ** (-1.0 / 20) + 1e-4, "crête <= -1 dBFS"
    assert res.duration == pytest.approx(3.25)
    assert res.peak_dbfs <= -0.99

    mp3_path = res.other_paths[0]
    mp3, msr = read_audio(mp3_path)
    assert msr == SR
    assert abs(mp3.shape[0] / msr - 3.25) < 0.06, "durée MP3 (tolérance de l'encodeur)"
    assert np.max(np.abs(mp3)) < 1.0, "pas de saturation dans le MP3"
    # manifeste pour le groupe 3
    import json
    man = json.loads(open(res.manifest_path, encoding="utf-8").read())
    assert man["schema"] == "audiovision.mix/v1" and man["sample_rate"] == SR and man["channels"] == 2
