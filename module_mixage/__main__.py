"""Ligne de commande du module de mixage.

Exemples ::

    python -m module_mixage gui [projet.avproj]
    python -m module_mixage mix demo/projet_demo.avproj -o sortie/mix.wav --format both
    python -m module_mixage quickmix --voice v1.wav v2.wav --music musique.mp3 -o mix.wav
    python -m module_mixage info fichier.wav
    python -m module_mixage import-group1 manifest.json -o projet.avproj

Code de retour : 0 = succès, 1 = erreur de traitement (message sur stderr), 2 = usage.
"""

from __future__ import annotations

import argparse
import json
import sys


def _progress(f: float, msg: str) -> None:
    bar = "#" * int(f * 30)
    sys.stderr.write(f"\r[{bar:<30}] {f:4.0%} {msg[:50]:<50}")
    sys.stderr.flush()
    if f >= 1.0:
        sys.stderr.write("\n")


def main(argv: list[str] | None = None) -> int:
    from .logging_setup import setup_logging

    parser = argparse.ArgumentParser(prog="module_mixage", description="AudioVision Studio — module de montage et mixage audio (groupe 2)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("gui", help="ouvrir l'éditeur multipiste")
    g.add_argument("project", nargs="?")

    m = sub.add_parser("mix", help="mixer un projet .avproj et exporter")
    m.add_argument("project")
    m.add_argument("-o", "--output", required=True)
    m.add_argument("--format", choices=["wav", "mp3", "both"])
    m.add_argument("--bit-depth", default="pcm24", choices=["pcm16", "pcm24", "float32"])
    m.add_argument("--mp3-bitrate", type=int, default=192)
    m.add_argument("--overwrite", action="store_true")

    q = sub.add_parser("quickmix", help="voix + musique bouclée + ducking en une commande")
    q.add_argument("--voice", nargs="+", required=True)
    q.add_argument("--music")
    q.add_argument("--ambiance")
    q.add_argument("--music-db", type=float, default=-12.0)
    q.add_argument("--no-duck", action="store_true")
    q.add_argument("--sequential", action="store_true", help="voix bout à bout au lieu de superposées")
    q.add_argument("-o", "--output", required=True)
    q.add_argument("--format", choices=["wav", "mp3", "both"])

    i = sub.add_parser("info", help="vérifier un fichier audio (format, durée, fréquence, canaux)")
    i.add_argument("files", nargs="+")

    ig = sub.add_parser("import-group1", help="créer un projet à partir des pistes du groupe 1")
    ig.add_argument("payload", help="manifeste JSON, dossier de WAV ou fichiers")
    ig.add_argument("-o", "--output", required=True, help="projet .avproj à créer")
    ig.add_argument("--music")

    args = parser.parse_args(argv)
    setup_logging(console=False)

    from . import api
    from .core.errors import MixageError

    try:
        if args.cmd == "gui":
            from .gui.app import run_gui
            return run_gui(args.project)
        if args.cmd == "mix":
            res = api.mix_project(args.project, args.output, format=args.format, bit_depth=args.bit_depth,
                                  mp3_bitrate=args.mp3_bitrate, overwrite=args.overwrite, progress=_progress)
            print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2))
        elif args.cmd == "quickmix":
            res = api.quick_mix(args.voice, args.output, music=args.music, ambiance=args.ambiance,
                                music_db=args.music_db, duck=not args.no_duck,
                                sequential_voices=args.sequential, format=args.format, progress=_progress)
            print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2))
        elif args.cmd == "info":
            from .core.audio_io import probe
            for f in args.files:
                print(json.dumps(probe(f).to_dict(), ensure_ascii=False))
        elif args.cmd == "import-group1":
            proj = api.create_project("Import groupe 1")
            api.import_group1_tracks(proj, args.payload)
            if args.music:
                api.import_files(proj, [args.music], "musique")
                api.fit_music_to_voices(proj)
            print(api.save_project(proj, args.output))
        return 0
    except MixageError as exc:
        sys.stderr.write(f"\nErreur : {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
