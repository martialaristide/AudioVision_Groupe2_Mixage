# AudioVision Studio — Module 2 : Montage et mixage audio

**Groupe 2 · Documentation technique du projet**
Version du module : 1.0.0 · Plateforme cible : Windows 10 / 11 (fonctionne aussi sous Linux) · Langage : Python 3.10+

---

## Sommaire

1. [Présentation du projet](#1-présentation-du-projet)
2. [Ce que fait le module](#2-ce-que-fait-le-module)
3. [Traçabilité avec le cahier des charges](#3-traçabilité-avec-le-cahier-des-charges)
4. [Installation et lancement](#4-installation-et-lancement)
5. [Guide d'utilisation de l'éditeur](#5-guide-dutilisation-de-léditeur)
6. [Architecture du module](#6-architecture-du-module)
7. [Modèle de données et fichier projet](#7-modèle-de-données-et-fichier-projet)
8. [Le moteur audio : algorithmes](#8-le-moteur-audio--algorithmes)
9. [Technologies utilisées](#9-technologies-utilisées)
10. [Interfaces avec les groupes 1 et 3](#10-interfaces-avec-les-groupes-1-et-3)
11. [Qualité : erreurs, journal, sécurité des fichiers, performances](#11-qualité--erreurs-journal-sécurité-des-fichiers-performances)
12. [Tests et résultats](#12-tests-et-résultats)
13. [Projet de démonstration](#13-projet-de-démonstration)
14. [Limites connues et évolutions](#14-limites-connues-et-évolutions)
15. [Glossaire](#15-glossaire)

---

## 1. Présentation du projet

### 1.1 Contexte

**AudioVision Studio** est une application de bureau Windows qui permet à un utilisateur non spécialiste de traiter des contenus audio et vidéo depuis une seule interface. Elle est développée par trois groupes, chacun responsable d'un module :

| Groupe | Module | Rôle dans la chaîne |
|---|---|---|
| 1 | Traitement audio intelligent | Sépare deux voix d'un enregistrement, les nettoie (bruit, ronflement 50 Hz) et les améliore |
| **2** | **Montage et mixage audio** | **Assemble, découpe et mixe les pistes (voix, musique, ambiance), puis exporte le mixage final** |
| 3 | Studio vidéo et intégration | Remplace la bande son d'une vidéo par le mixage et réunit les trois modules dans l'application |

Le module 2 est donc **au milieu de la chaîne** : il reçoit les voix du groupe 1 et fournit au groupe 3 un fichier audio final.

```mermaid
flowchart LR
    A[Enregistrement<br/>à deux voix] --> G1[Groupe 1<br/>séparation + nettoyage]
    G1 -- "voix_1.wav, voix_2.wav<br/>+ manifeste JSON" --> G2[Groupe 2<br/>montage + mixage]
    M[Musique, ambiance] --> G2
    G2 -- "mix_final.wav<br/>+ manifeste JSON" --> G3[Groupe 3<br/>vidéo + application]
    V[Vidéo MP4] --> G3
    G3 --> F[Vidéo MP4 finale]
```

### 1.2 Mission du groupe 2

D'après le cahier des charges (§5) : *développer un éditeur audio multipiste permettant d'organiser, de modifier et de mixer les pistes audio, notamment celles produites par le groupe 1.*

### 1.3 Situation actuelle et stratégie

Les groupes 1 et 3 n'ont pas encore livré leurs modules. Le groupe 2 a donc travaillé de façon **autonome mais prête pour l'intégration** :

- **Le module fonctionne seul** : fenêtre autonome, ligne de commande, et API Python.
- **Les échanges sont définis par des contrats versionnés** (manifestes JSON `audiovision.tracks/v1` et `audiovision.mix/v1`) qui reprennent exactement les données exigées au §7.1 du cahier des charges. Le groupe 2 les propose aux autres groupes.
- **La sortie du groupe 1 est simulée** : des voix synthétiques et un manifeste (`demo/groupe1_simule/manifest.json`) jouent le rôle des pistes séparées.
- **Les points de raccordement sont isolés** dans le dossier `module_mixage/integration/`. Quand un autre groupe livrera son travail, seul ce dossier sera à adapter (voir [§10.4](#104-ce-quil-faudra-faire-quand-les-autres-groupes-livreront)).
- **L'éditeur est un widget Qt intégrable** : le groupe 3 pourra l'insérer tel quel comme onglet de sa fenêtre principale.

---

## 2. Ce que fait le module

| Fonction | Description |
|---|---|
| Import multiple | Plusieurs fichiers (WAV, MP3, FLAC, OGG, M4A, AAC…) dans un même projet. Vérification du format, de la durée, de la fréquence et des canaux. Conversion automatique au format du projet (48 kHz stéréo par défaut). |
| Timeline multipiste | Formes d'onde, durée, règle temporelle, zoom (Ctrl + molette) et défilement, aimantation sur les bords des clips. |
| Pistes typées | Voix principale, voix secondaire, musique, ambiance, autre. Chacune a son volume, son panoramique, un bouton muet et un bouton solo. |
| Montage | Découper, déplacer (y compris vers une autre piste), raccourcir, dupliquer, supprimer, supprimer en refermant le trou, réorganiser, assembler bout à bout **à l'échantillon près**. |
| Fondus | Fondu entrant et sortant par clip (4 courbes), fondu enchaîné entre deux segments, micro-fondus anti-clic automatiques. |
| Musique en boucle | Répétition de la musique pour couvrir toute la durée des voix, avec réglage du début, de la fin et de la zone du fichier musical à répéter, et raccords en fondu enchaîné. |
| Ducking | Baisse automatique de la musique et de l'ambiance quand une voix est présente (atténuation, seuil, attaque, relâchement et maintien réglables). |
| Sortie | Gain master, limiteur anti-saturation (plafond à −1 dBFS), normalisation en option. |
| Pré-écoute | Lecture, pause et arrêt du mixage réel. La pré-écoute se met à jour automatiquement si l'on modifie le projet pendant la lecture. |
| Export | WAV 16/24/32 bits, MP3 128–320 kbit/s, ou les deux. Un manifeste JSON est écrit à côté pour le groupe 3. |
| Projet | Enregistrement et ouverture au format `.avproj` (JSON, chemins relatifs). Annulation et rétablissement sur 100 niveaux. |
| Intégration | Widget intégrable, tâche de mixage en arrière-plan, API Python et ligne de commande. |

![Éditeur multipiste — projet de démonstration](docs/capture_editeur.png)

*Capture de l'éditeur avec le projet de démonstration : deux voix en dialogue, une musique bouclée et une ambiance de pluie. Les traits pointillés marquent les répétitions de la boucle, et les triangles sombres les fondus.*

---

## 3. Traçabilité avec le cahier des charges

### 3.1 Fonctionnalités obligatoires (§5.1)

| Exigence | Réalisation | Où dans le code | Test |
|---|---|---|---|
| Importer plusieurs fichiers dans un même projet | Bouton « Importer audio », glisser-déposer, `api.import_files` | `core/editing.add_clip`, `gui/editor.import_files_at` | `test_import_place_les_clips_bout_a_bout` |
| Afficher les pistes sur une timeline avec forme d'onde et durée | Timeline dessinée à partir d'un résumé min/max (« peaks ») ; durée totale dans le transport, durée par clip dans le panneau Clip | `gui/timeline.py`, `core/audio_io.compute_peaks` | capture d'écran |
| Assembler dans l'ordre choisi, sans silence involontaire | Positions calculées en échantillons ; « Assembler » (Ctrl+J) ; import bout à bout | `core/editing.assemble` | `test_1_…`, `test_1b_…` |
| Découper, déplacer, supprimer, réorganiser | Touche S, glisser, Suppr, Maj+Suppr, glisser vers une autre piste | `core/editing.split_clip/move_clip/delete_clip/trim_clip` | `test_decoupe_…`, `test_deplacer_…`, `test_glisser_un_clip_et_annuler` |
| Pistes indépendantes : voix principale, secondaire, musique, ambiance | Quatre pistes créées par défaut, d'autres peuvent être ajoutées | `core/models.TrackKind`, `editing.ensure_default_tracks` | `test_ajout_suppression_piste` |
| Volume de chaque piste | Curseur de −60 à +12 dB, muet, solo | `gui/track_header.py`, `core/engine.render_track` | `test_2_…`, `test_solo_et_muet` |
| Fondus entrants/sortants et transitions | Poignées ◆ sur les clips, 4 courbes, fondu enchaîné (Ctrl+T) | `core/engine.fade_curve`, `editing.crossfade` | `test_4_fondus_sans_clic`, `test_4b_…`, `test_poignee_de_fondu` |
| Répéter la musique pour couvrir la voix, avec début et fin réglables | « Boucler musique… » (Ctrl+L) : début et fin sur la timeline, point de départ et de fin dans le fichier | `editing.fit_music_to_voices`, `engine._tile_with_crossfade` | `test_3_…`, `test_3b_…` |
| Ducking (si le temps le permet) | **Réalisé** : détection RMS, maintien, anticipation, lissage asymétrique | `engine.ducking_gain` | `test_2b_ducking_…` |
| Pré-écouter et exporter en WAV et MP3 | Lecture/Pause/Arrêt (Espace), export WAV, MP3 ou les deux | `gui/playback.py`, `api.mix_project` | `test_5_…`, `test_export_depuis_l_interface` |

### 3.2 Interface attendue (§5.3)

| Élément demandé | Réalisation |
|---|---|
| Timeline multipiste avec zoom et navigation | Curseur de zoom (5 à 2 000 px/s), Ctrl + molette centré sur la souris, bouton « Tout afficher », barres de défilement, règle cliquable |
| Lecture, pause, arrêt | Boutons ⏮ ▶ ⏸ ■ et raccourcis Espace et Origine ; la tête de lecture suit la lecture |
| Découpage et déplacement | Outils de la barre, menu contextuel, souris |
| Volume et position de chaque piste | Volume et panoramique dans l'en-tête de piste ; position temporelle des clips dans le panneau Clip |
| Panneau de mixage et paramètres d'export | Onglet « Mixage » (ducking, master, format) ; boîte de dialogue « Exporter » (format, profondeur de bits, débit MP3, écrasement) |

### 3.3 Tests demandés (§5.4)

Les cinq scénarios sont automatisés dans `tests/test_cahier_des_charges.py` (15 cas de test ; détails au [§12](#12-tests-et-résultats)).

### 3.4 Livrables (§5.5 et §10)

| Livrable | Emplacement |
|---|---|
| Code source de l'éditeur multipiste | `module_mixage/` |
| Interface de montage et de mixage | `module_mixage/gui/` (`python -m module_mixage gui`) |
| Projet de démonstration d'au moins trois pistes | `demo/projet_demo.avproj` (4 pistes, 7 clips) |
| Fichiers audio exportés | `demo/exports/mix_demo.wav`, `mix_demo.mp3` et leurs manifestes `.json` |
| Procédure de test | `scripts/run_test_procedure.py`, `tester_windows.bat`, `tests/` |
| Résultats observés | `tests/RESULTATS_TESTS.md` |
| Documentation de l'interface pour le groupe 3 | [§10](#10-interfaces-avec-les-groupes-1-et-3) de ce document, ainsi que les docstrings de `api.py` et `integration/group3_adapter.py` |
| README (prérequis, installation, lancement) | `README.md` |
| Schéma d'architecture | [§6](#6-architecture-du-module) |

### 3.5 Règles communes d'intégration (§7)

| Règle | Application dans le module |
|---|---|
| Python comme langage commun | 100 % Python |
| Module lançable seul puis intégrable | `python -m module_mixage gui` ; widget `MixerEditor` pour le groupe 3 |
| Échanges intermédiaires en WAV | L'export WAV est le format par défaut et celui des manifestes ; le MP3 est optionnel et sert à la diffusion |
| Entrées, paramètres, sorties et erreurs documentés | [§10](#10-interfaces-avec-les-groupes-1-et-3) et docstrings ; toutes les erreurs héritent de `MixageError` |
| Ne jamais écraser les originaux | Les sources sont seulement lues. Un export vers un fichier source est refusé. Un fichier existant reçoit un suffixe `_1`, `_2`… sauf demande explicite |
| Traitements longs non bloquants avec progression | Chargement, rendu et export s'exécutent dans un `QThread` avec barre de progression et bouton Annuler |
| Chemins portables | Projet enregistré avec des chemins relatifs et des `/` ; journal dans `%LOCALAPPDATA%` ; aucun chemin de développeur |
| FFmpeg appelé de façon contrôlée | `core/ffmpeg_tools.py` : liste d'arguments sans shell, délai maximal, aucune console sous Windows, erreurs remontées |

### 3.6 Exigences non fonctionnelles (§8)

Le module tourne entièrement **en local** et **sur CPU**, sans serveur ni GPU. Le journal des opérations est conservé, l'interface est en français, les messages d'erreur sont rédigés pour l'utilisateur, et l'annulation permet de **refaire une opération avec d'autres paramètres**.

---

## 4. Installation et lancement

### 4.1 Prérequis

- Windows 10 ou 11 (64 bits) ;
- Python 3.10 à 3.13 ([python.org](https://www.python.org/downloads/)), en cochant « Add python.exe to PATH » ;
- FFmpeg (facultatif) : une copie est installée automatiquement par le paquet `imageio-ffmpeg`. Pour utiliser votre propre FFmpeg : `winget install Gyan.FFmpeg`.

### 4.2 Windows en deux clics

1. Double-cliquer sur **`installer_windows.bat`** : il crée un environnement virtuel `.venv`, installe les dépendances et génère la démonstration.
2. Double-cliquer sur **`lancer_windows.bat`** : l'éditeur s'ouvre avec le projet de démonstration.

`tester_windows.bat` lance toute la procédure de test et régénère `tests/RESULTATS_TESTS.md`.

### 4.3 En ligne de commande (Windows ou Linux)

```bash
python -m venv .venv
.venv\Scripts\activate              # Linux : source .venv/bin/activate
pip install -r requirements-dev.txt
python scripts/generate_demo.py     # médias et projet de démonstration
python -m module_mixage gui demo/projet_demo.avproj
python -m pytest                     # 45 tests
```

### 4.4 Commandes disponibles

| Commande | Rôle |
|---|---|
| `python -m module_mixage gui [projet.avproj]` | Ouvrir l'éditeur |
| `python -m module_mixage mix projet.avproj -o sortie.wav [--format wav\|mp3\|both] [--bit-depth pcm24] [--overwrite]` | Mixer et exporter sans interface |
| `python -m module_mixage quickmix --voice v1.wav v2.wav --music m.mp3 -o mix.wav` | Voix, musique bouclée et ducking en une seule commande |
| `python -m module_mixage import-group1 manifest.json -o projet.avproj [--music m.wav]` | Créer un projet à partir des pistes du groupe 1 |
| `python -m module_mixage info fichier.wav` | Afficher format, durée, fréquence et canaux |

Codes de retour : `0` en cas de succès, `1` en cas d'erreur de traitement (message sur la sortie d'erreur), `2` en cas d'usage incorrect.

---

## 5. Guide d'utilisation de l'éditeur

### 5.1 Organisation de l'écran

| Zone | Contenu |
|---|---|
| Barre d'outils (haut) | Nouveau, Ouvrir, Enregistrer · Importer audio, Pistes groupe 1, + Piste · Annuler, Rétablir · Couper, Supprimer, Dupliquer, Assembler, Fondu enchaîné, Boucler musique · Exporter |
| En-têtes de piste (gauche) | Couleur du rôle, nom modifiable, rôle, **M** (muet), **S** (solo), ✕ (supprimer), case Ducking, volume (dB), panoramique |
| Timeline (centre) | Règle (cliquer pour déplacer la tête de lecture), clips avec forme d'onde, poignées de fondu ◆, repères de boucle en pointillés |
| Panneau de droite | Onglet **Clip** : réglages précis du clip sélectionné et actions. Onglet **Mixage** : ducking, master, format du projet |
| Transport (bas) | ⏮ ▶ ⏸ ■, temps courant / durée totale, aimantation, zoom |
| Barre d'état | Dernier message, barre de progression, bouton Annuler pendant les traitements |

![Onglet Mixage](docs/capture_panneau_mixage.png)

### 5.2 À la souris

| Geste | Effet |
|---|---|
| Glisser le corps d'un clip | Le déplace dans le temps, et vers une autre piste en descendant ou en montant |
| Glisser le bord gauche ou droit | Raccourcit ou rallonge le clip (limité par la longueur du fichier, sauf en boucle) |
| Glisser une poignée ◆ (bandeau du clip) | Règle la longueur du fondu entrant ou sortant |
| Clic sur la règle ou dans le vide | Place la tête de lecture ; glisser pour parcourir le projet |
| Clic droit sur un clip | Menu : couper ici, dupliquer, fondus rapides, boucle, propriétés, supprimer |
| Double-clic sur un clip | Ouvre ses propriétés |
| Double-clic sur un en-tête de piste | Remet le volume à 0 dB |
| Ctrl + molette | Zoom centré sur la souris |
| Glisser-déposer depuis l'Explorateur | Importe les fichiers à l'endroit visé (une nouvelle piste si on les dépose sous la dernière) |

L'**aimantation** colle un clip déplacé aux bords des autres clips, au début du projet et à la tête de lecture. C'est le moyen le plus simple de poser deux segments bout à bout sans laisser de silence.

### 5.3 Au clavier

| Touche | Action | Touche | Action |
|---|---|---|---|
| Espace | Lecture / pause | Ctrl+Z / Ctrl+Y | Annuler / rétablir |
| Origine | Revenir au début | Ctrl+J | Assembler la piste |
| S | Couper à la tête de lecture | Ctrl+T | Fondu enchaîné avec le clip suivant |
| Suppr | Supprimer le clip | Ctrl+L | Boucler la musique |
| Maj+Suppr | Supprimer et refermer le trou | Ctrl+I / Ctrl+E | Importer / exporter |
| Ctrl+D | Dupliquer | Ctrl+S / Ctrl+O | Enregistrer / ouvrir |
| Ctrl++ / Ctrl+− / Ctrl+0 | Zoom avant / arrière / tout afficher | | |

### 5.4 Parcours type (scénario §12, étapes 3 à 5)

1. **Pistes groupe 1…** : choisir le manifeste JSON du groupe 1, ou directement les WAV. Chaque voix arrive sur sa piste à t = 0, ce qui conserve la synchronisation de l'enregistrement d'origine.
2. **Montage** : couper les passages inutiles (S), les supprimer (Maj+Suppr referme le trou) et réorganiser par glisser-déposer, puis **Assembler** (Ctrl+J) pour tout mettre bout à bout.
3. **Musique** : sélectionner la piste « Musique », puis **Importer audio** et **Boucler musique** (Ctrl+L) pour la faire durer jusqu'à la fin des voix. Régler son volume avec le curseur de la piste.
4. **Ducking** : onglet *Mixage* → « Activer le ducking automatique ».
5. **Pré-écoute** avec Espace, puis ajustements.
6. **Exporter** (Ctrl+E) : choisir WAV pour la vidéo (groupe 3), et ajouter le MP3 si besoin.

---

## 6. Architecture du module

### 6.1 Couches

Le module est découpé en trois couches. Le **cœur** ne dépend pas de l'interface graphique : il peut être appelé depuis un script, la ligne de commande, les tests ou l'application du groupe 3.

```mermaid
flowchart TB
    subgraph Entrées
        CLI["__main__.py<br/>ligne de commande"]
        GUI["gui/<br/>éditeur PySide6"]
        G3["Application groupe 3"]
    end
    subgraph Façade
        API["api.py<br/>create_project · import_files · import_group1_tracks<br/>fit_music_to_voices · mix_project · quick_mix"]
        INT["integration/<br/>contracts · group1_adapter · group3_adapter"]
    end
    subgraph Cœur["core/ (sans interface graphique)"]
        MOD["models.py<br/>Project · Track · Clip"]
        EDI["editing.py<br/>split · move · trim · assemble · crossfade · loop"]
        ENG["engine.py<br/>rendu · fondus · boucle · ducking · limiteur"]
        IO["audio_io.py<br/>lecture · rééchantillonnage · cache · export"]
        FF["ffmpeg_tools.py<br/>appels FFmpeg contrôlés"]
        ERR["errors.py"]
    end
    CLI --> API
    GUI --> API
    GUI --> EDI
    G3 --> INT
    INT --> API
    API --> EDI
    API --> ENG
    EDI --> MOD
    ENG --> MOD
    ENG --> IO
    IO --> FF
```

### 6.2 Arborescence

```
AudioVision_Groupe2_Mixage/
├── DOCUMENTATION_GROUPE2.md     ← ce document
├── README.md                    ← démarrage rapide
├── requirements.txt / requirements-dev.txt / pyproject.toml / pytest.ini
├── installer_windows.bat · lancer_windows.bat · tester_windows.bat
├── module_mixage/
│   ├── __init__.py              ← API publique réexportée
│   ├── __main__.py              ← ligne de commande
│   ├── api.py                   ← façade pour le groupe 3 et les scripts
│   ├── logging_setup.py         ← journal tournant
│   ├── core/
│   │   ├── models.py            ← Project, Track, Clip, réglages, sérialisation .avproj
│   │   ├── editing.py           ← opérations de montage
│   │   ├── engine.py            ← moteur de rendu (mixage)
│   │   ├── audio_io.py          ← entrées/sorties, conversion, cache, peaks
│   │   ├── ffmpeg_tools.py      ← recherche et appel de FFmpeg
│   │   └── errors.py            ← exceptions avec messages utilisateur
│   ├── integration/
│   │   ├── contracts.py         ← formats d'échange (manifestes JSON)
│   │   ├── group1_adapter.py    ← entrée : pistes du groupe 1
│   │   └── group3_adapter.py    ← sortie : widget, tâche de fond, infos module
│   └── gui/
│       ├── editor.py            ← MixerEditor (widget principal intégrable)
│       ├── timeline.py          ← règle et canevas des clips
│       ├── track_header.py      ← en-têtes de piste
│       ├── panels.py            ← panneaux Clip/Mixage, dialogues Export/Boucle
│       ├── playback.py          ← pré-écoute (Qt Multimedia, repli sounddevice)
│       ├── workers.py           ← QThread pour les traitements longs
│       ├── theme.py             ← couleurs, feuille de style
│       └── app.py               ← fenêtre autonome (menus)
├── scripts/
│   ├── generate_demo.py         ← médias synthétiques, projet et exports de démo
│   └── run_test_procedure.py    ← procédure de test et rapport
├── tests/                       ← 45 tests pytest et RESULTATS_TESTS.md
├── demo/                        ← médias, manifeste simulé du groupe 1, projet, exports
├── docs/                        ← captures d'écran
└── third_party/                 ← emplacement facultatif de ffmpeg.exe
```

### 6.3 Flux d'un export

```mermaid
sequenceDiagram
    participant U as Utilisateur / Groupe 3
    participant E as MixerEditor (thread interface)
    participant W as Worker (QThread)
    participant A as api.mix_project
    participant R as engine.render_project
    participant O as audio_io / FFmpeg
    U->>E: Exporter (chemin, format)
    E->>E: copie du projet (snapshot)
    E->>W: démarrage
    W->>A: mix_project(snapshot, …, progress, cancel)
    A->>A: contrôle de sortie (pas d'écrasement)
    A->>R: rendu
    R->>O: sources en cache (lecture, conversion 48 kHz)
    R-->>A: audio float32 + statistiques
    A->>O: write_wav / write_mp3 (FFmpeg)
    A-->>W: ExportResult + manifeste .json
    W-->>E: signal succeeded
    E-->>U: mixExported(chemin), exportResult(dict)
```

Le rendu travaille sur une **copie** du projet. L'utilisateur peut donc continuer à éditer pendant l'export, sans risque d'incohérence entre threads.

---

## 7. Modèle de données et fichier projet

### 7.1 Objets

| Classe | Champs principaux | Rôle |
|---|---|---|
| `Project` | `name`, `sample_rate` (48 000), `channels` (2), `tracks`, `ducking`, `master`, `metadata`, `path` | Le projet complet |
| `Track` | `name`, `kind` (`TrackKind`), `volume_db`, `pan` (−1…+1), `mute`, `solo`, `duck`, `clips` | Une piste indépendante |
| `Clip` | `source`, `start`, `in_point`, `duration`, `gain_db`, `fade_in`, `fade_out`, `fade_curve`, `loop`, `loop_end`, `loop_crossfade`, `loop_offset`, `muted` | Un segment d'un fichier placé sur la timeline |
| `DuckingSettings` | `enabled`, `depth_db`, `threshold_db`, `attack`, `release`, `hold` | Réglages du ducking |
| `MasterSettings` | `gain_db`, `limiter`, `ceiling_db`, `normalize`, `anti_click_ms` | Bus de sortie |

**Toutes les positions sont en secondes** dans le modèle, ce qui est lisible pour les autres groupes. Le moteur les convertit en échantillons par un **arrondi unique** (`to_samples`), utilisé partout. Deux clips posés bout à bout se touchent donc exactement, sans silence ni chevauchement d'un échantillon.

Un clip ne fait que **référencer** un fichier : le montage est **non destructif**. Couper un clip crée deux références vers le même fichier, et aucun fichier audio n'est jamais réécrit.

### 7.2 Format `.avproj`

Le projet est un fichier JSON lisible, versionné par le champ `schema`, et enregistré de façon atomique (fichier temporaire puis renommage). Les chemins des sources sont **relatifs au dossier du projet**, avec des `/`. On peut donc déplacer ou copier le dossier sur un autre PC.

```json
{
  "schema": "audiovision.mixproject/v1",
  "name": "Démonstration AudioVision — groupe 2",
  "sample_rate": 48000,
  "channels": 2,
  "ducking": {"enabled": true, "depth_db": 10.0, "threshold_db": -40.0,
              "attack": 0.08, "release": 0.6, "hold": 0.3},
  "master": {"gain_db": 0.0, "limiter": true, "ceiling_db": -1.0,
             "normalize": false, "anti_click_ms": 3.0},
  "metadata": {},
  "tracks": [{
      "id": "track_6e984f44", "name": "Voix principale (A)", "kind": "voix_principale",
      "volume_db": 0.0, "pan": -0.1, "mute": false, "solo": false, "duck": null,
      "clips": [{
          "id": "clip_62790e43", "name": "voix_A_partie1",
          "source": "medias/voix_A_partie1.wav", "source_duration": 5.5,
          "start": 2.0, "in_point": 0.0, "duration": 5.5, "gain_db": 0.0,
          "fade_in": 0.0, "fade_out": 0.15, "fade_curve": "equal_power",
          "loop": false, "loop_end": null, "loop_crossfade": 0.05, "loop_offset": 0.0,
          "muted": false }]
  }]
}
```

Le champ `metadata` est libre. Le groupe 3 peut y ranger l'identifiant du projet commun ou le chemin de la vidéo associée.

---

## 8. Le moteur audio : algorithmes

### 8.1 Représentation du son

Le son est représenté en interne par un tableau NumPy `float32` de forme `(échantillons, canaux)`, avec des valeurs nominales dans [−1, 1]. Le calcul en flottant évite toute saturation intermédiaire : on peut additionner des pistes au-delà de 1, et c'est le limiteur final qui ramène le signal sous le plafond.

### 8.2 Chargement et conversion (`audio_io.py`)

1. **Vérification** (`probe`) : existence, fichier non vide, format reconnu, nombre d'échantillons supérieur à zéro. Le module récupère la fréquence, les canaux et la durée.
2. **Lecture** : SoundFile/libsndfile lit WAV, FLAC, OGG, AIFF et MP3. Les autres formats (M4A, AAC, WMA…) sont décodés par FFmpeg vers un WAV flottant temporaire.
3. **Canaux** : un fichier mono est dupliqué sur les deux canaux, la stéréo est ramenée en mono par moyenne, et les canaux supplémentaires d'un multicanal sont répartis à −3 dB.
4. **Rééchantillonnage** vers la fréquence du projet par un **filtre polyphasé** (`scipy.signal.resample_poly`), avec le rapport réduit par le PGCD (22 050 → 48 000 donne ×320/147). La longueur est ajustée à l'échantillon près.
5. **Cache** (`AudioLibrary`) : chaque fichier n'est chargé qu'une fois, même s'il est utilisé par plusieurs clips. Le cache est protégé par un verrou pour les threads.
6. **Peaks** : un résumé min/max par blocs de 256 échantillons est calculé au chargement. La forme d'onde se dessine ainsi instantanément à tous les niveaux de zoom.

### 8.3 Rendu d'un clip

Pour chaque clip, le moteur procède ainsi :

1. extraction de `source[in_point : in_point + durée]` (ou boucle, voir 8.5) ;
2. gain du clip : `g = 10^(gain_dB / 20)` ;
3. fondus entrant et sortant selon la courbe choisie (si leur somme dépasse la durée du clip, ils sont réduits proportionnellement) ;
4. micro-fondus **anti-clic** de 3 ms aux bords qui n'ont pas déjà un fondu (voir 8.4) ;
5. addition dans le tampon de la piste, à la position `round(start × fs)`.

**Courbes de fondu**, avec *t* allant de 0 à 1 (fondu entrant ; le fondu sortant est le miroir) :

| Courbe | Formule | Usage |
|---|---|---|
| Linéaire | `g = t` | Simple, légère baisse perçue au milieu d'un fondu enchaîné |
| Puissance constante (défaut) | `g = sin(t·π/2)` | Fondus enchaînés : `sin² + cos² = 1`, donc pas de creux de volume |
| Logarithmique | `g = (10^(3t) − 1) / 999` | Linéaire en décibels sur 60 dB, naturel pour l'oreille sur les longs fondus |
| Courbe en S | `g = ½ − ½·cos(π·t)` | Départ et arrivée très doux |

### 8.4 Pas de clic aux jonctions

Un **clic** apparaît quand le signal passe brutalement d'une valeur à une autre, par exemple quand on coupe au milieu d'une période. Le module l'évite de trois façons :

- un **micro-fondu de 3 ms** est appliqué automatiquement à chaque bord de clip (réglable dans l'onglet Mixage) ;
- un bord est laissé intact s'il est **continu**, c'est-à-dire si le clip suivant reprend exactement la suite du même fichier (cas d'une coupe laissée en place). Couper un clip ne change donc pas le son, ce que vérifie `test_decoupe_sans_modification_du_son` ;
- le **fondu enchaîné** (`editing.crossfade`) fait chevaucher deux clips avec des courbes à puissance constante, et les clips suivants reculent d'autant pour ne pas créer de trou.

### 8.5 Musique bouclée

`fit_music_to_voices` transforme le premier clip de la piste musique en **clip bouclé** :

- position sur la timeline : de `start` (0 par défaut) jusqu'à `end` (par défaut la fin de la dernière voix plus 1 s de queue) ;
- zone répétée dans le fichier : de `source_in` à `source_out`. On peut ainsi exclure une introduction ou une fin ;
- les répétitions se chevauchent de `loop_crossfade` (80 ms par défaut) avec un fondu enchaîné à puissance constante, ce qui supprime le clic au raccord ;
- un fondu d'entrée et un fondu de sortie habillent l'ensemble.

La période effective de la boucle vaut `longueur_zone − fondu_de_boucle`. Le test `test_3_…` vérifie que le signal se répète exactement avec cette période et qu'aucune fenêtre de 100 ms n'est silencieuse. Après une coupe dans un clip bouclé, `loop_offset` permet à la seconde partie de reprendre la boucle exactement où la première s'est arrêtée.

### 8.6 Volume et panoramique

- Volume de piste : `× 10^(volume_dB / 20)`.
- Panoramique : **loi de balance**. Au centre, les deux canaux restent à 0 dB, ce qui évite toute surprise de niveau. En tournant vers la gauche, le canal droit est atténué par `cos(|pan|·π/2)`, et inversement.
- **Solo** : si au moins une piste est en solo, seules les pistes en solo sont entendues. **Muet** l'emporte sur tout.

### 8.7 Ducking

Le ducking baisse automatiquement la musique et l'ambiance quand quelqu'un parle :

1. **Chaîne de détection** : somme des pistes de voix (après leur volume), puis enveloppe **RMS sur des fenêtres de 10 ms**.
2. **Détection** : la voix est considérée présente si son niveau RMS dépasse le seuil (−40 dBFS par défaut).
3. **Maintien et anticipation** : la présence est étendue de `hold` (0,3 s) après la voix, pour éviter que la musique « pompe » entre deux mots, et de `attack` avant la voix. La musique est ainsi déjà baissée au premier mot. Comme le rendu est hors ligne, le module peut regarder en avance.
4. **Cible** : `10^(−profondeur/20)` pendant la voix (−10 à −12 dB conseillés), 1 sinon.
5. **Lissage asymétrique** par un filtre à un pôle : constante de temps courte en descente (attaque, 80 ms) et plus longue en remontée (relâchement, 0,6 s).
6. La courbe obtenue est interpolée à l'échantillon et multipliée par les pistes de rôle Musique et Ambiance, ou par toute piste dont la case « Ducking » est cochée.

Mesure (`test_2b`) : avec une profondeur de 12 dB, la musique est mesurée à −12,0 dB (± 0,5) pendant la voix, puis revient à son niveau d'origine entre les phrases.

### 8.8 Bus master et limiteur anti-saturation

Toutes les pistes sont additionnées, puis passent par le gain master et, en option, une normalisation de la crête au plafond. Vient ensuite un **limiteur à anticipation** :

- gain requis à chaque échantillon : `r[n] = min(1, plafond / |x[n]|)` ;
- **filtre minimum** sur ±50 ms : le gain descend *avant* la crête (anticipation) et reste bas un moment (maintien) ;
- **moyenne glissante** sur ±5 ms, plus courte que la fenêtre du minimum. La moyenne de valeurs toutes inférieures au gain requis reste inférieure au gain requis : **aucune crête ne peut dépasser le plafond**, tout en évitant les variations brutales de gain qui distordraient le son.

Le plafond par défaut est de **−1 dBFS** : cette marge absorbe les légers dépassements que crée l'encodage MP3. Les statistiques du rendu (crête, RMS, réduction maximale du limiteur, saturation avant limiteur) sont renvoyées dans `ExportResult`.

### 8.9 Export

- **WAV** : SoundFile, en PCM 16 bits, PCM 24 bits (par défaut) ou flottant 32 bits.
- **MP3** : le rendu flottant est écrit dans un WAV temporaire, puis FFmpeg/libmp3lame l'encode (128 à 320 kbit/s, tags ID3v2.3).
- Un **manifeste** `audiovision.mix/v1` (`<fichier>.wav.json`) est écrit à côté pour le groupe 3.

---

## 9. Technologies utilisées

### 9.1 Pile retenue

| Technologie | Version minimale | Rôle dans le module | Pourquoi ce choix |
|---|---|---|---|
| **Python** | 3.10 | Langage de tout le module | Imposé par la règle commune n°1 ; riche écosystème audio et scientifique |
| **PySide6** (Qt 6) | 6.6 | Interface graphique : fenêtres, widgets, dessin de la timeline (`QPainter`), threads (`QThread`), signaux/slots | Recommandé par le cahier des charges ; binding officiel de Qt sous licence LGPL ; c'est aussi la bibliothèque indiquée au groupe 3 (§6.3), ce qui permet d'intégrer le widget sans adaptation |
| **Qt Multimedia** (`QAudioSink`) | inclus dans PySide6 | Pré-écoute : envoi du tampon PCM 16 bits à la carte son, position de lecture | Aucune dépendance supplémentaire ; fonctionne avec les pilotes Windows (WASAPI) |
| **NumPy** | 1.26 | Calcul vectorisé sur les signaux : mixage, gains, fondus, peaks | Les opérations sur des millions d'échantillons prennent quelques millisecondes |
| **SciPy** | 1.11 | `resample_poly` (rééchantillonnage polyphasé) ; `minimum_filter1d` et `uniform_filter1d` (limiteur) | Algorithmes éprouvés et rapides, de meilleure qualité qu'une interpolation linéaire |
| **SoundFile** (libsndfile) | 0.12.1 | Lecture et écriture WAV/FLAC/OGG/MP3, profondeurs 16/24/32 bits | Bibliothèque C de référence, livrée dans la roue pip pour Windows ; aucun compilateur nécessaire |
| **FFmpeg** | 4+ | Encodage MP3 (libmp3lame) ; décodage des formats non gérés par libsndfile (M4A, AAC, WMA…) | Standard de fait, imposé par le cahier des charges ; c'est aussi l'outil du groupe 3 pour la vidéo |
| **imageio-ffmpeg** | 0.5 | Fournit un exécutable FFmpeg installé par pip | Évite une installation manuelle sur les PC de l'école ; utilisé seulement si FFmpeg n'est pas déjà présent |
| **JSON** (bibliothèque standard) | — | Fichier projet `.avproj` et manifestes d'échange | Lisible, versionnable, facile à produire pour les autres groupes |
| **logging** (bibliothèque standard) | — | Journal tournant (2 Mo × 3) dans `%LOCALAPPDATA%\AudioVision\logs` | Exigence « journalisation des opérations » |
| **pytest** | 8 | 45 tests automatiques, y compris l'interface en mode sans écran (`QT_QPA_PLATFORM=offscreen`) | Standard Python, rapports JUnit exploités par la procédure de test |
| **sounddevice** (facultatif) | — | Repli pour la pré-écoute si Qt Multimedia n'a pas de sortie audio | Robustesse sur certaines configurations |

### 9.2 Alternatives étudiées et écartées

| Alternative | Raison du rejet |
|---|---|
| **pydub** | Manipule des entiers et repasse par FFmpeg à chaque opération : lent, et assemblage précis à la milliseconde seulement, pas à l'échantillon |
| **librosa** | Orienté analyse musicale ; dépendances lourdes (numba) et inutiles ici |
| **PyQt6** | Licence GPL ou commerciale ; PySide6 offre la même API en LGPL et c'est le choix du cahier des charges |
| **pyqtgraph** / **QGraphicsView** pour la timeline | Un widget dessiné à la main avec `QPainter` donne un contrôle total (poignées de fondu, aimantation, glisser entre pistes) et ne redessine que la zone visible |
| Mixage en temps réel (moteur de type DAW) | Beaucoup plus complexe (gestion de la latence, threads audio). Le **rendu hors ligne puis lecture** garantit que la pré-écoute est **identique** à l'export et suffit à des projets de quelques minutes |
| Projet en base SQLite | Moins lisible et moins simple à échanger entre groupes que du JSON |

---

## 10. Interfaces avec les groupes 1 et 3

### 10.1 Entrée — contrat Groupe 1 → Groupe 2 (`audiovision.tracks/v1`)

Proposition du groupe 2, conforme au §7.1 du cahier des charges (fichiers WAV, fréquence, canaux, durée, nom de piste) :

```json
{
  "schema": "audiovision.tracks/v1",
  "producer": "groupe1.traitement_vocal",
  "source": "entretien.wav",
  "tracks": [
    {"name": "voix_1", "path": "voix_1_nettoyee.wav", "role": "voix_principale",
     "sample_rate": 16000, "channels": 1, "duration": 63.52},
    {"name": "voix_2", "path": "voix_2_nettoyee.wav", "role": "voix_secondaire",
     "sample_rate": 16000, "channels": 1, "duration": 63.52}
  ]
}
```

- `path` est relatif au dossier du manifeste (ou absolu).
- `role` est facultatif. S'il manque, la première voix devient principale et les suivantes secondaires.
- Les métadonnées déclarées sont **comparées aux fichiers réels**. Les incohérences (fréquence, canaux, durée à ± 50 ms près) sont signalées comme avertissements, et une erreur bloquante (fichier absent, vide ou corrompu) lève `ContractError`.

**Comme le format exact du groupe 1 n'est pas encore connu**, `import_group1_tracks` accepte aussi : un **dossier** de WAV, une **liste de chemins**, une **liste de dictionnaires** `{"path": …}`, ou une **liste d'objets** ayant un attribut `path`, `wav_path` ou `output_path`.

### 10.2 Sortie — contrat Groupe 2 → Groupe 3

**a) Widget intégrable (recommandé)**

```python
from module_mixage.integration.group3_adapter import create_editor_widget

editeur = create_editor_widget(parent=self, workspace=dossier_projet)
self.onglets.addTab(editeur, "Montage audio")

editeur.mixExported.connect(self.module_video.charger_audio)   # str : chemin du WAV final
editeur.exportResult.connect(self.journaliser)                 # dict : ExportResult
editeur.projectChanged.connect(self.marquer_modifie)

# transmettre les voix du groupe 1 vers l'éditeur :
editeur.import_group1("workspace/voix/manifest.json")
```

| Membre de `MixerEditor` | Type | Description |
|---|---|---|
| `mixExported(str)` | signal | Chemin du fichier exporté |
| `exportResult(dict)` | signal | Toutes les données de l'export (voir `ExportResult`) |
| `projectChanged()` / `dirtyChanged(bool)` / `titleChanged(str)` | signaux | Suivi de l'état du projet |
| `import_group1(payload)` | méthode | Import des pistes du groupe 1 (en arrière-plan) |
| `import_files_at(paths, index_piste, t)` | méthode | Import de fichiers quelconques |
| `load_project(path)` / `set_project(p)` / `current_project()` | méthodes | Gestion du projet |
| `export_mix(output, format, **options)` | méthode | Export en arrière-plan |
| `maybe_save()` / `shutdown()` | méthodes | À appeler à la fermeture de l'application |
| `acts` | dict de `QAction` | Actions réutilisables dans les menus de la fenêtre principale |

**b) Mixage en arrière-plan sans interface**

```python
from module_mixage.integration.group3_adapter import MixJob

job = MixJob("workspace/audio/projet.avproj", "workspace/mix/final.wav", format="wav")
job.progress.connect(lambda f, msg: barre.setValue(int(f * 100)))
job.finished_ok.connect(lambda res: video.charger_audio(res["path"]))
job.failed.connect(lambda msg: QMessageBox.warning(self, "Mixage", msg))
job.start()
```

**c) Appel Python direct**

```python
from module_mixage import api
res = api.mix_project("projet.avproj", "mix/final.wav", format="wav",
                      progress=lambda f, m: print(f"{f:.0%} {m}"))
```

| Paramètre de `mix_project` | Défaut | Description |
|---|---|---|
| `project` | — | Objet `Project` ou chemin `.avproj` |
| `output` | — | Fichier de sortie ; l'extension fixe le format si `format` vaut `None` |
| `format` | `None` | `"wav"`, `"mp3"` ou `"both"` |
| `bit_depth` | `"pcm24"` | `"pcm16"`, `"pcm24"` ou `"float32"` |
| `mp3_bitrate` | `192` | kbit/s |
| `overwrite` | `False` | Si `False`, ajoute `_1`, `_2`… quand le fichier existe |
| `progress` | `None` | Fonction appelée avec `(fraction 0..1, message)` |
| `cancel` | `None` | `threading.Event` pour interrompre le rendu |
| `write_manifest` | `True` | Écrit `<sortie>.json` |

**Valeur retournée** : `ExportResult(path, format, duration, sample_rate, channels, peak_dbfs, rms_dbfs, limiter_reduction_db, other_paths, manifest_path, warnings)`.

**Erreurs possibles** (toutes des `MixageError`, avec `str(err)` en français) :

| Exception | Cas |
|---|---|
| `AudioFormatError` | Fichier introuvable, vide, corrompu ou format non pris en charge |
| `FFmpegError` | FFmpeg absent ou en échec (le détail technique est dans `err.details` et dans le journal) |
| `ProjectError` | Projet vide, corrompu, clip ou piste inexistant, paramètre incohérent |
| `ContractError` | Manifeste d'échange non conforme |
| `RenderCancelled` | Annulation demandée par l'utilisateur |

**d) Manifeste de sortie** `audiovision.mix/v1` (`mix_final.wav.json`) :

```json
{"schema": "audiovision.mix/v1", "producer": "groupe2.mixage",
 "path": "mix_final.wav", "format": "wav", "sample_rate": 48000, "channels": 2,
 "duration": 28.1, "peak_dbfs": -2.53, "rms_dbfs": -17.77,
 "other_files": ["mix_final.mp3"], "project": "projet_demo.avproj",
 "created": "2026-12-12T22:01:47"}
```

**e) Ligne de commande** : `python -m module_mixage mix projet.avproj -o final.wav` affiche le résultat en JSON sur la sortie standard.

`module_info()` décrit le module (identifiant `audiovision.mixage`, version, formats, points d'entrée) pour la navigation de l'application intégrée.

### 10.3 Pourquoi 48 kHz stéréo par défaut ?

48 kHz est la fréquence standard de l'audio pour la **vidéo** (MP4/AAC), ce qui évite un rééchantillonnage au groupe 3. La stéréo permet le panoramique. Les voix du groupe 1, souvent en 16 kHz mono à cause des modèles de séparation, sont converties automatiquement à l'import.

### 10.4 Ce qu'il faudra faire quand les autres groupes livreront

| Quand… | Action | Fichier concerné |
|---|---|---|
| Le groupe 1 adopte le manifeste proposé | Rien : l'import fonctionne déjà | — |
| Le groupe 1 renvoie un autre format (objet Python, autre JSON) | Ajouter la conversion dans `specs_from_group1()` et un test avec un exemple réel | `integration/group1_adapter.py`, `tests/test_integration_groupes.py` |
| Le groupe 1 fournit une fonction de traitement | Appeler sa fonction, puis passer son résultat à `import_group1_tracks` | `integration/group1_adapter.py` |
| Le groupe 3 définit un espace de travail commun | Passer `workspace=` à `create_editor_widget` et ranger son identifiant dans `project.metadata` | — |
| Le groupe 3 impose un dossier de journal | Définir `AUDIOVISION_LOG_DIR` avant d'importer le module | — |
| Le groupe 3 livre FFmpeg avec l'installateur | Copier `ffmpeg.exe` dans `third_party/ffmpeg/bin/` ou définir `AUDIOVISION_FFMPEG` | `core/ffmpeg_tools.py` (aucune modification) |
| Remplacer les voix simulées de la démo | Mettre les vrais WAV dans `demo/groupe1_simule/` et mettre à jour `manifest.json` | — |

---

## 11. Qualité : erreurs, journal, sécurité des fichiers, performances

**Messages d'erreur.** Chaque erreur prévue est une sous-classe de `MixageError` avec un message en français destiné à l'utilisateur (par exemple « Le fichier est vide : voix.wav » ou « FFmpeg est introuvable. Installez-le… »). Les détails techniques, comme la sortie de FFmpeg, vont dans `err.details` et dans le journal. Dans l'interface, les erreurs s'affichent dans une boîte non bloquante et dans la barre d'état.

**Journal.** `%LOCALAPPDATA%\AudioVision\logs\mixage.log` est un fichier tournant de 2 Mo × 3 fichiers. On y trouve les chargements (fichier, durée, fréquence, canaux), les rendus (durée, crête, RMS, réduction du limiteur), les exports, les commandes FFmpeg et les erreurs.

**Sécurité des fichiers.**

- Les sources sont ouvertes en **lecture seule** et ne sont jamais réécrites.
- Un export dont la cible est un fichier source du projet est **refusé**.
- Un fichier de sortie existant n'est **pas écrasé** par défaut : le module ajoute un suffixe `_1`, `_2`…
- Le projet est enregistré de façon **atomique**, ce qui évite un projet corrompu en cas de coupure.
- La fermeture d'un projet modifié demande une confirmation.

**Interface réactive.** Le chargement des fichiers, le rendu pour la pré-écoute et l'export s'exécutent dans des `QThread` (`gui/workers.py`) avec progression et annulation. Le rendu travaille sur une copie du projet.

**Annuler / rétablir.** Avant chaque modification, l'état du projet est mémorisé (100 niveaux). Les réglages continus, comme un curseur de volume que l'on fait glisser, sont regroupés en une seule étape d'annulation.

**Performances mesurées** (conteneur Linux à 2 cœurs, sans GPU) :

| Opération | Temps |
|---|---|
| Rendu du projet de démonstration (28 s, 4 pistes, ducking, limiteur) | ≈ 0,2 s |
| Rendu d'un projet de **10 minutes** (voix + musique bouclée + ducking, 48 kHz stéréo) | ≈ 3,5 s |
| Import et rééchantillonnage d'un fichier de 10 minutes | ≈ 0,4 s |

La pré-écoute n'est recalculée que si le projet a changé (cache indexé par le contenu du projet).

---

## 12. Tests et résultats

### 12.1 Procédure

```bash
python scripts/run_test_procedure.py      # Windows : tester_windows.bat
```

La procédure lance les 45 tests pytest (y compris l'interface en mode sans écran), régénère la démonstration, mesure les exports et écrit **`tests/RESULTATS_TESTS.md`**.

### 12.2 Les cinq tests du cahier des charges (§5.4)

| # | Test | Méthode de vérification | Résultat observé |
|---|---|---|---|
| 1 | Assembler trois fichiers successifs et vérifier la continuité | 3 sinusoïdes de durées « irrégulières » (1,3 s ; 0,77 s ; 2,011 s), import bout à bout. Durée totale = somme exacte des échantillons ; sortie identique bit à bit à la concaténation ; aucun silence aux jonctions. Test complémentaire : réordonnancement puis assemblage | ✅ écart maximal < 10⁻⁶, aucun silence aux jonctions |
| 2 | Voix + musique à plusieurs niveaux musicaux | Musique à −6, −12, −18 et −24 dB. Niveau RMS mesuré dans les silences de la voix ; niveau de la voix inchangé | ✅ écart < 0,1 dB pour chaque niveau |
| 2b | Ducking | Voix intermittente + musique, profondeur de 12 dB | ✅ −12,0 dB pendant la voix ; −0,01 dB entre les phrases |
| 3 | Musique plus courte que la voix | Musique de 3 s, voix de 20 s : la musique couvre 21 s (avec la queue), aucune fenêtre de 100 ms silencieuse, répétition exacte à la période attendue. Test complémentaire : début, fin et zone source personnalisés | ✅ |
| 4 | Fondus sans clic | Indicateur de clic : dérivée seconde maximale. Une coupe brute donne > 20 fois la valeur d'une sinusoïde. Avec l'anti-clic, le fondu enchaîné et les fondus, on reste ≤ 2,5 fois cette valeur. Les 4 courbes sont monotones | ✅ |
| 5 | Durée exportée et absence de saturation | 3 pistes à 0,9 de crête (somme d'environ 2,7, qui saturerait). Le WAV fait exactement 3,25 s (156 000 échantillons), crête ≤ −1 dBFS ; le MP3 dure 3,25 s ± 60 ms sans saturation ; manifeste valide | ✅ |

### 12.3 Autres tests (30)

- **Montage** : une coupe ne modifie pas le son (y compris sur un clip bouclé) ; déplacer, dupliquer, supprimer en refermant ; raccourcissement limité par le fichier ; solo, muet, panoramique.
- **Fichiers** : rééchantillonnage 22 050 → 48 000 Hz et mono → stéréo ; import MP3 ; projet aux chemins relatifs toujours valide après déplacement du dossier ; projet corrompu ; originaux jamais modifiés (empreinte SHA-256) ; pas d'écrasement ; messages d'erreur ; annulation du rendu.
- **Intégration** : manifeste du groupe 1, 4 formes d'entrée acceptées, incohérences signalées, contrats invalides, parcours complet groupe 1 → groupe 3, ligne de commande (codes de retour), `module_info`.
- **Interface** (QTest, sans écran) : import bout à bout, déplacement d'un clip vers une autre piste à la souris puis annulation, réglage d'un fondu par la poignée, coupe et assemblage, export depuis l'interface, ajout et suppression de pistes, transmission d'un projet absent au démarrage pour afficher l'erreur.

**Résultat : 45 / 45 tests réussis** (voir `tests/RESULTATS_TESTS.md`).

### 12.4 Vérifications à l'écoute

Ces points ne peuvent pas être automatisés et sont à faire en soutenance (liste M1 à M7 dans `RESULTATS_TESTS.md`) : qualité perçue des transitions, ducking audible et naturel, mise à jour de la pré-écoute, lecture de l'export dans un lecteur externe (VLC, Lecteur Windows Media).

---

## 13. Projet de démonstration

Pour régénérer la démonstration : `python scripts/generate_demo.py`

En attendant les pistes du groupe 1, les **voix sont synthétisées** par formants : impulsions glottiques filtrées par des résonateurs de voyelles, avec syllabes, intonation, consonnes fricatives et pauses. Elles ont la dynamique de la parole (alternance de sons et de silences), ce qui est nécessaire pour tester le ducking. La musique (4 accords, basse, charleston) et la pluie (bruit rose filtré et gouttes) sont elles aussi générées : il n'y a aucun problème de droits d'auteur.

| Piste | Contenu | Ce que la piste démontre |
|---|---|---|
| Voix principale (A) | 3 segments à **22 050 Hz mono** : A1 et A2 assemblés **bout à bout** avec un **fondu enchaîné** de 0,15 s ; A3 **coupé**, sa fin **supprimée** et un fondu de sortie ajouté | Rééchantillonnage, assemblage, transition, coupe |
| Voix secondaire (B) | 2 segments à **44 100 Hz mono** placés en réponse à A, panoramique à droite | Dialogue, panoramique |
| Musique | Boucle de 8 s répétée pour couvrir les voix plus 2,5 s, à −9 dB, fondus de 1,5 s et 3 s, **ducking** de 10 dB | Répétition, ducking |
| Ambiance | Pluie de 6 s bouclée sur la même durée, à −22 dB | Quatrième piste indépendante |

**Exports** : `demo/exports/mix_demo.wav` (28,1 s, 48 kHz stéréo, 24 bits, crête −2,5 dBFS), `mix_demo.mp3` (192 kbit/s) et leurs manifestes JSON. Le dossier `demo/groupe1_simule/` contient un manifeste `audiovision.tracks/v1` qui montre au groupe 1 le format attendu.

---

## 14. Limites connues et évolutions

### 14.1 Limites

- **Pré-écoute** : le projet est rendu en entier avant la lecture, ce qui prend environ 0,35 s par minute de projet. Pour des projets de plus d'une heure, un moteur temps réel par blocs serait préférable.
- **Pas de courbes d'automation** : le volume de piste est fixe sur toute la durée, seul le ducking varie automatiquement. Il est possible d'agir finement par clip (gain et fondus).
- **Mesure de crête** sur les échantillons (*sample peak*) et non en *true peak* (ITU-R BS.1770). La marge de −1 dBFS couvre l'encodage MP3 dans les cas usuels.
- **Pas de normalisation en sonie** (LUFS) : la normalisation se fait sur la crête.
- La **sélection multiple** de clips et le **copier-coller** entre projets ne sont pas encore disponibles.
- Les voix de la démonstration sont **synthétiques**. Les tests réels devront être refaits avec les pistes du groupe 1.

### 14.2 Évolutions proposées

1. Automation du volume par points (enveloppes dessinées sur la piste).
2. Normalisation en sonie (−16 LUFS pour le web, −23 LUFS pour la diffusion) avec la bibliothèque `pyloudnorm`.
3. Moteur de lecture temps réel par blocs, avec vumètres pendant la lecture.
4. Sélection multiple, copier-coller, édition par ondulation (*ripple*) sur toutes les pistes.
5. Effets simples par piste : égaliseur 3 bandes, compresseur, réverbération.
6. Ducking piloté par la détection de parole (VAD) du groupe 1 plutôt que par un seuil RMS.

---

## 15. Glossaire

| Terme | Définition |
|---|---|
| **Clip** | Segment d'un fichier audio placé sur une piste (référence non destructive) |
| **dBFS** | Décibels relatifs à la pleine échelle numérique (0 dBFS = niveau maximal sans saturation) |
| **Ducking** | Baisse automatique d'une piste (musique) quand une autre (voix) est active |
| **Fondu enchaîné** (*crossfade*) | Transition où un son descend pendant que le suivant monte |
| **Limiteur** | Traitement qui empêche le signal de dépasser un plafond |
| **Panoramique** (*pan*) | Position d'une source entre les haut-parleurs gauche et droit |
| **Peaks** | Résumé min/max d'un signal servant à dessiner rapidement sa forme d'onde |
| **RMS** | Valeur efficace : mesure du niveau moyen d'un signal |
| **Rééchantillonnage** | Changement de la fréquence d'échantillonnage (ex. 22 050 → 48 000 Hz) |
| **Rendu hors ligne** | Calcul du mixage complet avant la lecture ou l'export (opposé au temps réel) |
| **Timeline** | Axe temporel horizontal sur lequel les clips sont placés |
| **Trim** | Raccourcir ou rallonger un clip par ses bords |
