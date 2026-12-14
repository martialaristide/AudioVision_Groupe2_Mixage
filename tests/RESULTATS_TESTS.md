# Résultats des tests — Module 2 (montage et mixage audio)

Dernière relance complète pytest : 14/12/2026 — Python 3.12.2, Windows 11. Les durées des 44 tests précédents et les mesures d'exports proviennent de la procédure générée à 10:30 ; le nouveau test a été mesuré séparément.

**45 / 45 tests réussis.**

## Tests automatiques

| Fichier | Test | Exigence couverte | Résultat | Durée |
|---|---|---|---|---|
| test_cahier_des_charges | `test_1_assemblage_trois_fichiers_continuite` | §5.4-1 Assemblage de 3 fichiers, continuité | ✅ réussi | 1.15 s |
| test_cahier_des_charges | `test_1b_assemblage_apres_reordonnancement_sans_silence` | §5.4-1 Réorganisation + assemblage sans silence | ✅ réussi | 0.30 s |
| test_cahier_des_charges | `test_2_voix_et_musique_plusieurs_niveaux[-6.0]` | §5.4-2 Voix + musique à plusieurs niveaux | ✅ réussi | 0.46 s |
| test_cahier_des_charges | `test_2_voix_et_musique_plusieurs_niveaux[-12.0]` | §5.4-2 Voix + musique à plusieurs niveaux | ✅ réussi | 0.33 s |
| test_cahier_des_charges | `test_2_voix_et_musique_plusieurs_niveaux[-18.0]` | §5.4-2 Voix + musique à plusieurs niveaux | ✅ réussi | 0.16 s |
| test_cahier_des_charges | `test_2_voix_et_musique_plusieurs_niveaux[-24.0]` | §5.4-2 Voix + musique à plusieurs niveaux | ✅ réussi | 0.13 s |
| test_cahier_des_charges | `test_2b_ducking_baisse_la_musique_sous_la_voix` | §5.1 Ducking | ✅ réussi | 0.19 s |
| test_cahier_des_charges | `test_3_musique_plus_courte_que_la_voix_repetition` | §5.4-3 Musique plus courte que la voix (répétition) | ✅ réussi | 0.21 s |
| test_cahier_des_charges | `test_3b_point_de_depart_et_fin_de_la_musique` | §5.1 Point de départ / fin de la musique | ✅ réussi | 0.22 s |
| test_cahier_des_charges | `test_4_fondus_sans_clic` | §5.4-4 Fondus et transitions sans clic | ✅ réussi | 0.05 s |
| test_cahier_des_charges | `test_4b_courbes_de_fondu_monotones[linear]` | §5.1 Courbes de fondu | ✅ réussi | 0.02 s |
| test_cahier_des_charges | `test_4b_courbes_de_fondu_monotones[equal_power]` | §5.1 Courbes de fondu | ✅ réussi | 0.02 s |
| test_cahier_des_charges | `test_4b_courbes_de_fondu_monotones[logarithmic]` | §5.1 Courbes de fondu | ✅ réussi | 0.02 s |
| test_cahier_des_charges | `test_4b_courbes_de_fondu_monotones[s_curve]` | §5.1 Courbes de fondu | ✅ réussi | 0.02 s |
| test_cahier_des_charges | `test_5_export_duree_et_absence_de_saturation` | §5.4-5 Durée exportée et absence de saturation | ✅ réussi | 0.73 s |
| test_edition_et_projet | `test_decoupe_sans_modification_du_son` | Test complémentaire | ✅ réussi | 0.02 s |
| test_edition_et_projet | `test_decoupe_clip_boucle_sans_modification_du_son` | Test complémentaire | ✅ réussi | 0.12 s |
| test_edition_et_projet | `test_deplacer_supprimer_dupliquer_refermer` | Test complémentaire | ✅ réussi | 0.04 s |
| test_edition_et_projet | `test_trim_limite_par_la_source` | Test complémentaire | ✅ réussi | 0.02 s |
| test_edition_et_projet | `test_reechantillonnage_et_canaux` | Test complémentaire | ✅ réussi | 0.02 s |
| test_edition_et_projet | `test_projet_sauvegarde_chemins_relatifs` | Test complémentaire | ✅ réussi | 0.03 s |
| test_edition_et_projet | `test_projet_corrompu` | Test complémentaire | ✅ réussi | 0.01 s |
| test_edition_et_projet | `test_fichiers_originaux_jamais_ecrases` | Test complémentaire | ✅ réussi | 0.04 s |
| test_edition_et_projet | `test_erreurs_lisibles` | Test complémentaire | ✅ réussi | 0.08 s |
| test_edition_et_projet | `test_import_mp3_via_ffmpeg_ou_soundfile` | Test complémentaire | ✅ réussi | 0.15 s |
| test_edition_et_projet | `test_annulation_par_evenement` | Test complémentaire | ✅ réussi | 0.02 s |
| test_edition_et_projet | `test_solo_et_muet` | Test complémentaire | ✅ réussi | 0.02 s |
| test_edition_et_projet | `test_panoramique` | Test complémentaire | ✅ réussi | 0.02 s |
| test_integration_groupes | `test_manifeste_groupe1` | Test complémentaire | ✅ réussi | 0.07 s |
| test_integration_groupes | `test_formes_d_entree_acceptees[dossier]` | Test complémentaire | ✅ réussi | 0.03 s |
| test_integration_groupes | `test_formes_d_entree_acceptees[liste]` | Test complémentaire | ✅ réussi | 0.04 s |
| test_integration_groupes | `test_formes_d_entree_acceptees[dicts]` | Test complémentaire | ✅ réussi | 0.03 s |
| test_integration_groupes | `test_formes_d_entree_acceptees[objets]` | Test complémentaire | ✅ réussi | 0.02 s |
| test_integration_groupes | `test_incoherences_signalees` | Test complémentaire | ✅ réussi | 0.05 s |
| test_integration_groupes | `test_contrat_invalide` | Test complémentaire | ✅ réussi | 0.00 s |
| test_integration_groupes | `test_parcours_complet_groupe1_vers_groupe3` | Test complémentaire | ✅ réussi | 0.20 s |
| test_integration_groupes | `test_ligne_de_commande` | Test complémentaire | ✅ réussi | 7.52 s |
| test_integration_groupes | `test_module_info` | Test complémentaire | ✅ réussi | 0.01 s |
| test_interface | `test_import_place_les_clips_bout_a_bout` | Test complémentaire | ✅ réussi | 0.67 s |
| test_interface | `test_glisser_un_clip_et_annuler` | Test complémentaire | ✅ réussi | 0.15 s |
| test_interface | `test_poignee_de_fondu` | Test complémentaire | ✅ réussi | 0.15 s |
| test_interface | `test_couper_au_clavier_et_assembler` | Test complémentaire | ✅ réussi | 0.17 s |
| test_interface | `test_export_depuis_l_interface` | Test complémentaire | ✅ réussi | 0.20 s |
| test_interface | `test_ajout_suppression_piste` | Test complémentaire | ✅ réussi | 0.15 s |
| test_interface | `test_lancement_transmet_un_projet_absent_pour_afficher_erreur` | Erreur compréhensible au démarrage | ✅ réussi | 0.12 s |

## Mesures sur le projet de démonstration

| Mesure | Valeur observée |
|---|---|
| Pistes / clips du projet de démonstration | 4 pistes, 7 clips |
| Durée attendue (fin du dernier clip) | 28.100 s |
| Durée du WAV exporté | 28.100 s (1348800 échantillons à 48000 Hz) |
| Durée du MP3 exporté | 28.100 s (écart dû au remplissage de l'encodeur) |
| Crête du WAV | -2.53 dBFS (plafond -1 dBFS) |
| Crête du MP3 | -2.79 dBFS |
| Échantillons saturés (valeur absolue ≥ 1) | WAV : 0, MP3 : 0 |

## Vérifications manuelles (à refaire lors de la soutenance)

| # | Action | Résultat attendu |
|---|---|---|
| M1 | Ouvrir `demo/projet_demo.avproj`, appuyer sur Espace | La pré-écoute démarre, la tête de lecture défile |
| M2 | Écouter la transition A1 → A2 (≈ 7,4 s) | Enchaînement sans clic ni silence |
| M3 | Écouter la musique quand B parle | La musique baisse puis remonte (ducking) |
| M4 | Désactiver le ducking (onglet Mixage) et réécouter | La musique reste au même niveau |
| M5 | Glisser le volume « Musique » pendant la lecture | La pré-écoute se met à jour après ~0,4 s |
| M6 | Ctrl+Z après plusieurs modifications | Chaque modification est annulée dans l'ordre |
| M7 | Exporter en WAV + MP3 et ouvrir dans un lecteur externe | Lecture correcte, durée identique |
