# 10 — Normalisation Silver

**Version :** étape 04 bis — décembre 2026 (création à l'étape 04 ; immutabilité, versionnement, validation humaine et règles d'entrée de Gold à l'étape 04 bis). **Transformations :** `1.0.0`. **Schémas :** `1.0.0`.
**Code :** `src/ctb/silver/`. **Lanceur :** `scripts/construire_silver.py`. **Tests :** `tests/test_silver.py`. **Notebook :** `notebooks/03_normalisation_silver.ipynb`.
**Références :** consignes §2 et §4 ; `docs/04_regles_metier.md` ; `docs/08_referentiels_metier.md` §7 (RV-01 à RV-08) ; `docs/09_ingestion_bronze.md` §11 (SE-01 à SE-11).
**Voir aussi :** `docs/11_dictionnaire_silver.md` (colonnes), `docs/12_schema_relations_silver.md` (relations).

> Silver **type, normalise et relie** les données d'un lot Bronze vérifié. Il **ne supprime aucune ligne**, **ne corrige aucune valeur d'origine**, **n'impute rien**, **n'encode rien** et **ne crée aucun label**. Les interprétations sont ajoutées dans des colonnes distinctes.

Chaque information est qualifiée : **fait** (constaté sur le lot), **décision métier** (validée par le CTB, doc 04), **hypothèse** (choix de l'équipe, à valider).

---

## 1. Architecture

| Module | Rôle |
|---|---|
| `silver/config.py` | Versions (`VERSION_TRANSFORMATIONS`, `VERSION_SCHEMAS`), vocabulaires des colonnes dérivées, `CONFIGURATION_REGLES` et son empreinte |
| `silver/schemas.py` | Schéma explicite des 11 tables (grain, clé primaire, clés étrangères, type, origine, domaine de chaque colonne) ; `conformer`, `serialiser_csv`, `lire_table_silver` |
| `silver/lecture.py` | Validation du lot Bronze (SE-01, SE-02, RV-01) et lecture en texte (SE-09) |
| `silver/regles.py` | Règles en fonctions pures : lecture 0/1, statut des valeurs, RM-04, incohérence permis, libellé d'affichage, famille de mode, éclatement des ensembles, groupes de postes identiques |
| `silver/transformations.py` | Construction des 11 tables à partir du lot |
| `silver/controles.py` | Contrôles qualité, réconciliation Bronze → Silver, mesure des anomalies |
| `silver/manifeste.py` | Identité du lot, manifeste, rapport qualité |
| `silver/pipeline.py` | Orchestration : validation, transformation, contrôles, idempotence, finalisation atomique, registre |
| `silver/__main__.py`, `scripts/construire_silver.py` | Ligne de commande (code retour 0 / 1) |

Le module réutilise le socle Bronze **sans le modifier** : `ResultatControle`, gravités et `determiner_statut` (`bronze/controles.py`), `construire_rapport` et `ecrire_json` atomique (`bronze/manifeste.py`), `environnement` (`bronze/provenance.py`), `calculer_sha256` (`integrite.py`).

**Dépendances :** aucune ajoutée (pandas déjà présent).

### 1.1 Structure d'un lot Silver

```text
datas/silver/
├── .gitkeep                         # seul fichier versionné
├── registre_silver.jsonl            # une ligne par exécution (ajout seul)
├── _echecs/                         # rapports des constructions rejetées (aucune table)
└── silver_<16 hexa>/                # lecture seule
    ├── referentiels/                # ref_types_poste, ref_modes_benevolat, ref_domaines, ref_types_public
    ├── tables/                      # benevoles, associations, postes, orientations
    ├── liaisons/                    # benevoles_types_souhaites, benevoles_modes_souhaites, postes_publics
    ├── manifest.json
    └── quality_report.json
```

## 2. Format de stockage : CSV + schéma explicite

**Choix technique (hypothèse validable) : CSV**, et non Parquet.

| Critère | CSV + schéma du manifeste | Parquet |
|---|---|---|
| Dépendance | aucune | `pyarrow` (≈ 40 Mo), **absent** de `uv.lock` (fait vérifié) : ajout à justifier |
| Types | restaurés par `lire_table_silver` depuis le schéma (`string`, `Int64`, `boolean`) | stockés dans le fichier |
| Reproductibilité à l'octet | oui : tri par clé primaire, LF, UTF-8 sans BOM, NA = cellule vide, booléens `true`/`false` | dépend des métadonnées d'écriture (version, compression) |
| Volume | ≈ 1 Mo au total : performance sans enjeu | avantage réel seulement sur de gros volumes |
| Lisibilité | lisible directement | outil nécessaire |

La reproductibilité à l'octet est **nécessaire** à l'idempotence (§7) : deux exécutions identiques doivent produire les mêmes empreintes. Le risque du CSV (perte de type) est couvert par une relecture **obligatoirement typée** : `lire_table_silver` vérifie d'abord l'empreinte SHA-256 du fichier contre le manifeste, puis applique le schéma. L'aller-retour mémoire → CSV → mémoire est vérifié identique sur le lot réel. Parquet resterait envisageable en Gold si les volumes le justifient, après validation.

## 3. Lecture du lot Bronze (SE-01, SE-02, RV-01)

Silver ne lit **jamais** `datas/*.csv` (test : les sources de `datas/` sont supprimées dans un projet fictif et Silver fonctionne quand même). Avant toute transformation, `valider_lot_bronze` exécute :

| Contrôle | Gravité | Vérification |
|---|---|---|
| `BRZ-LOT-EXISTE` | bloquant | le répertoire du lot existe |
| `BRZ-MANIFESTE` | bloquant | `manifest.json` lisible, identifiant conforme |
| `BRZ-EMPREINTE-CONTENU` | bloquant | l'identifiant du lot correspond à son empreinte de contenu |
| `BRZ-STATUT` | bloquant | statut `VALIDE`, ou `VALIDE_AVEC_RESERVES` **avec** une fiche de validation humaine conforme (ci-dessous ; option `--fiche-validation`) ; `REJETE` refusé |
| `BRZ-EMPREINTE-FICHIER` | bloquant | SHA-256 de **chacun des 19 fichiers** copiés = manifeste Bronze |
| `BRZ-FICHIERS-NECESSAIRES` | bloquant | les 9 fichiers utiles sont présents |
| `RV-01` | bloquant | les 4 référentiels utiles sont conformes à `verification.json` (SHA-256 et lignes) |
| `BRZ-INTACT` | bloquant | en fin de construction, les empreintes de **tous** les fichiers du lot Bronze sont inchangées |

**Fiche de validation humaine** (`verifier_fiche_validation` ; 14 cas unitaires et un test d'intégration). Elle est acceptée seulement si :

1. elle s'appelle exactement `<identifiant_lot>.md` : la fiche d'un autre lot ne peut pas être réutilisée ;
2. elle cite l'identifiant du lot (motif `lot_` + 16 hexa, mot entier) et **aucun autre** identifiant de lot ;
3. elle contient **une seule** ligne `Décision : …` ;
4. cette décision commence par « accept » et ne contient pas « refus ».

Sont refusées : fiche absente, mal nommée, citant un autre lot ou plusieurs lots, décision absente ou vide, « refusé », « non accepté », modèle non rempli « accepté / refusé », deux lignes de décision contradictoires. Le nom et le SHA-256 de la fiche acceptée sont inscrits dans le manifeste (`lot_bronze.validation_humaine`).

Les fichiers sont lus **une fois** en mémoire depuis le lot ; les octets lus sont ceux dont l'empreinte a été vérifiée. Lecture : `dtype=str`, `keep_default_na=False`, `na_filter=False` (SE-09) : aucune valeur n'est devinée comme manquante.

## 4. Typage et statut des valeurs

**Principe :** les colonnes d'origine sont conservées **telles quelles** (contrôle bloquant `SIL-ORIGINAUX` : chaque colonne `source:` ou `renommee:` restitue exactement le texte Bronze). Seuls changent :

- les **années** (`annee_accueil`, `annee_orientation`) : `Int64`, après contrôle du format `\d{4}` ;
- le **renommage** explicite : `statut_actuel` → `statut_au_dump` (SE-08), `libelle` → `libelle_officiel`, `id` → `id_source`.

Les identifiants et les codes restent du **texte** (zéros initiaux préservés, contrôle `SIL-FORMAT-CODE` : `^\d{3}$`, `^D\d{2}$`). **Aucun code** n'est converti en nombre ni en ordinal ; les classes de taille et de capacité restent des modalités textuelles non ordonnées.

**Distinction demandée** entre les situations d'une valeur, matérialisée par les colonnes `*_lecture` et `*_statut` :

| Situation | Représentation Silver | Exemple dans ce jeu | Nature |
|---|---|---|---|
| **absent** | cellule vide → `<NA>` ; statut `absente` | `description` des référentiels (NULL SQL) | fait |
| **inconnu** (code hors référentiel) | ligne conservée, `code_reconnu = false` (RV-04) | aucun dans le lot | règle RV-04 |
| **non applicable** | statut `non_applicable` | **aucune** colonne : aucune règle validée ne l'établit | déclaré, non utilisé |
| **négatif** | statut `negative` | **aucune** colonne : le `0` n'est pas confirmé comme « non » (PC-11) | déclaré, non utilisé |
| **sentinelle** | valeur conservée ; statut `sentinelle` | `zone_* = inconnue_ou_hors31` (manquant **et** hors département confondus) | fait (doc 05) |
| **ambigu** | valeur conservée ; statut `ambigue` | `0` des tailles, `type_permis = 0`, `type_permis_requis = 0` | fait : sens non documenté |
| **invalide** | valeur conservée ; lecture / statut `invalide` | aucun dans le lot (contrôle `SIL-DOMAINE`) | contrôle |

**Colonnes 0/1 (SE-07, hypothèse HT-S01).** `1` est lu `oui` (déclaré / exigé / assuré), lecture naturelle du nom de colonne. `0` est lu **`non_ou_non_renseigne`**, jamais `non` ni manquant (contrôle bloquant `REGLE-SE07`). La valeur d'origine `0`/`1` reste dans la colonne d'origine. Aucune imputation.

> **Convention provisoire, pas une signification métier.** `non_ou_non_renseigne` est une **étiquette technique d'attente** : elle dit seulement que le sens du `0` n'est pas connu (non, ou pas renseigné). Le CTB ne l'a **pas** confirmée (PC-11 ouvert). Elle ne doit pas être lue comme « non » dans une analyse ni dans une variable Gold sans décision métier. Si le métier tranche, la lecture change avec une nouvelle `VERSION_TRANSFORMATIONS`. La même réserve vaut pour les statuts `ambigue` (tailles `0`, `type_permis = 0`).

## 5. Référentiels (SE-06, SE-10, RV-01 à RV-08)

Quatre référentiels seulement : `ref_types_poste` (20), `ref_modes_benevolat` (16), `ref_domaines` (20), `ref_types_public` (10). Les 5 référentiels d'attributs personnels ne sont **ni lus ni produits** (contrôle bloquant `SE-06`).

- `libelle_officiel` : **inchangé**, doubles espaces compris (`002` « ACCUEIL-PERMANENCE␣␣dans les associations », `008` « Courriers␣␣Téléphone semaine »). `libelle_affichage` : espaces multiples réduits (RV-08).
- `description` : **inchangée**. La description « handicapé » du public `005` « Enfants-Adolescents » est **conservée telle quelle** (incohérence apparente signalée dans le doc 08, non corrigée).
- `is_active` d'origine conservé ; `est_actif` booléen dérivé. RV-06 (mineur) : aucun code inactif utilisé (fait).
- `id_source` conservé pour la traçabilité ; **toutes les jointures se font par `code`** (RV-07).
- `famille_mode` (`ref_modes_benevolat`) : `001`–`003` → `mode_de_poste`, `004`–`015` → `disponibilite_ponctuelle`, `016` → `autre_non_documente`. Deux notions à ne pas confondre :
  - **classification descriptive** (implémentée) : elle range chaque code dans une famille d'après son libellé et le fait qu'aucun poste ne porte 004–015 (HT-10) ;
  - **correspondance métier** entre 004–015 et 001–003, ou avec des types de mission (**non validée**, PC-17, non implémentée) : aucun mode 004–015 n'est rapproché d'un mode de poste. Un bénévole ne souhaitant que des modes 004–015 n'est donc **pas** « incompatible » avec un poste 001–003 (voir §10, point 1).
- RV-05 (majeur) : `type_libelle`, `mode_libelle`, `domaine_libelle` des tables sont **strictement** égaux au libellé officiel (fait : 0 divergence). La comparaison « normalisée » de RV-05 n'est donc pas nécessaire.

## 6. Règles par table

### 6.1 `benevoles` (911 lignes, toutes conservées)

| Règle | Colonnes | Nature | Effectif (lot réel) |
|---|---|---|---|
| **RM-04** : véhicule déclaré sans permis déclaré → autorisation de conduire **supposée** | `autorisation_conduire_supposee`, `regle_rm04_appliquee` | **décision métier** ; supposition, **pas une vérification juridique** | 16 fiches `oui_supposee_vehicule_declare` ; 315 `oui_permis_declare` ; 580 `non_etablie` |
| Incohérence `permis_conduire = 0` et `type_permis ≠ 0` | `incoherence_permis_type_permis` | signalement **distinct** de RM-04 (PC-11), non corrigé | 2 |
| `type_permis` : codes non documentés | `type_permis_statut` | `0` = `ambigue` (885 fiches, dont des titulaires du permis) ; `1`, `2` = `renseignee` mais **sens inconnu** | fait |
| Zone sentinelle | `zone_residence_statut` | `sentinelle` | 587 |

`permis_conduire`, `vehicule_personnel` et `type_permis` d'origine sont **conservés** à côté des colonnes dérivées (SE-05). Le contrôle bloquant `REGLE-RM04` recalcule la règle indépendamment.

### 6.2 `associations` (158 lignes, toutes conservées)

- `statut_actuel` renommé `statut_au_dump` : état au **9/10/2026**, sens de `0`/`1` non documenté, **jamais** une disponibilité historique (SE-08, RM-08). Aucune association n'est filtrée sur ce statut.
- Tailles : `0` = `ambigue` (zéro **ou** non renseigné ; 86 pour les salariés, 27 pour les bénévoles). Aucune conversion ordinale.
- `domaine_libelle_affichage` joint **par code** à `ref_domaines`.

### 6.3 `postes` (277 lignes, toutes conservées)

- **Postes identiques** hors `poste_id` (SE-04, PC-13 non tranché) : **conservés**, signalés comme doublons **potentiels** par `groupe_caracteristiques_identiques` (`GPI-` + 10 hexa d'une empreinte des caractéristiques ; vide si le poste est unique) et `taille_groupe_caracteristiques_identiques`. Fait : **32 postes en 15 groupes**, soit **17 postes en excès** (= anomalie Bronze `ANO-POSTES-IDENTIQUES`).
- **Incohérence de statut** : `statut_poste_1_association_0` vrai si le poste est au statut 1 et son association au statut 0. Fait : **1** poste. Signalé, non corrigé.
- **Aucune date inventée** : les postes n'ont pas de date de création ni de clôture dans les sources ; Silver n'en déduit aucune.
- Les 40 libellés à double espace (`ANO-ESPACE-DOUBLE-POSTES`) sont conservés dans `type_libelle` ; la version normalisée est dans `type_libelle_affichage`.

### 6.4 `orientations` (1 749 lignes, toutes conservées)

- Grain : **un événement** d'orientation (proposition du conseiller acceptée par le bénévole) ; ni placement ni début de mission.
- Les **44** orientations supplémentaires d'un bénévole vers une association déjà orientée (postes différents) ne sont **pas** des doublons : elles sont conservées (SE-03, HT-07). Contrôle bloquant `SIL-ORIENTATIONS-CONSERVEES`.
- `association_concorde_avec_poste` : contrôle RM-14 (association de l'orientation = association du poste) ; fait : 0 discordance.
- **Aucun label, aucune cible, aucun négatif** n'est créé (contrôle bloquant `SIL-PERIMETRE`). L'absence d'orientation reste « non observée ».

## 7. Tables de liaison

| Table | Source | Grain | Clé primaire | Clés étrangères | Lignes (lot réel) |
|---|---|---|---|---|---|
| `benevoles_types_souhaites` | `benevoles.types_souhaites` | un code distinct par bénévole | `(benevole_id, type_code)` | `benevoles` (bloquant), `ref_types_poste` (majeur, RV-04) | 1 548 |
| `benevoles_modes_souhaites` | `benevoles.modes_souhaites` | idem | `(benevole_id, mode_code)` | `benevoles`, `ref_modes_benevolat` | 1 301 |
| `postes_publics` | `postes.publics_codes` | un code distinct par poste | `(poste_id, public_code)` | `postes`, `ref_types_public` | 355 |

Règles d'éclatement (`regles.eclater_ensemble`) :

- découpage sur `|` ; les codes restent du texte ;
- **jeton vide** (`a||b`) : ignoré et compté (`SIL-ENSEMBLE-JETONS`, mineur) — fait : 0 ;
- **doublon interne** (`001|001`) : **une** ligne, `occurrences_source = 2`, compté — fait : 0 ;
- **code inconnu** : ligne **conservée**, `code_reconnu = false`, RV-04 majeur (lot `VALIDE_AVEC_RESERVES`) — fait : 0 ;
- `rang_source` : position de la première occurrence, pour restituer l'ordre d'origine ;
- le champ d'origine reste dans la table d'entité (SE-05).

**Reconstruction sans perte** (`SIL-LIAISON-RECONSTRUCTION`, bloquant) : pour chaque entité, l'ensemble des codes de la liaison est égal à l'ensemble des codes non vides du champ d'origine. Le volume attendu est vérifié (`SIL-VOLUME` : codes non vides − doublons internes).

## 8. Contrôles qualité

Gravités et statut identiques à Bronze : un **bloquant** en échec → `REJETE`, aucun lot publié, rapport dans `_echecs/` ; un **majeur** en échec → `VALIDE_AVEC_RESERVES` (ou `REJETE` avec `--strict`) ; **mineur** et **information** : signalés.

| Famille | Contrôles | Gravité |
|---|---|---|
| Entrée | `BRZ-*`, `RV-01`, `BRZ-INTACT` | bloquant |
| Schéma | `SIL-SCHEMA` (colonnes, ordre, types), `SIL-NON-NUL` | bloquant |
| Domaines | `SIL-DOMAINE`, `SIL-FORMAT-CODE`, `SIL-ANNEE` (2015–2026) | majeur |
| Clés | `SIL-PK` (dont RV-02), `SIL-FK` (dont RV-03), `RV-04` (codes des liaisons) | bloquant / bloquant / majeur |
| Conservation | `SIL-VOLUME`, `SIL-ORIGINAUX`, `SIL-LIAISON-RECONSTRUCTION`, `SIL-ORIENTATIONS-CONSERVEES` | bloquant |
| Règles | `REGLE-RM04`, `REGLE-SE07`, `RM-14`, `SE-06`, `SIL-PERIMETRE` | bloquant |
| Référentiels | `RV-05` (majeur), `RV-06` (mineur) | — |
| Anomalies | `SIL-ANO-*` : effectif mesuré en Silver = effectif mesuré par Bronze (`ingestion_report.json`) | mineur |
| Ensembles | `SIL-ENSEMBLE-JETONS` (mineur), `SIL-ENSEMBLE-ORDRE` (information) | — |
| Écriture | `SIL-ECRITURE`, `SIL-MANIFESTE`, `SIL-LOT-EXISTANT`, `SIL-FINALISATION` | bloquant |

**Tableau de réconciliation Bronze → Silver** (fait, lot de référence ; également dans `manifest.json` et `quality_report.json`) :

| Table Silver | Source Bronze | Lignes Bronze | Lignes Silver | Explication |
|---|---|---|---|---|
| `ref_types_poste` | `parametres_ctb/types_poste.csv` | 20 | 20 | aucune ligne supprimée ni ajoutée |
| `ref_modes_benevolat` | `parametres_ctb/modes_benevolat.csv` | 16 | 16 | idem |
| `ref_domaines` | `parametres_ctb/domaines.csv` | 20 | 20 | idem |
| `ref_types_public` | `parametres_ctb/types_public.csv` | 10 | 10 | idem |
| `benevoles` | `benevoles.csv` | 911 | 911 | idem |
| `associations` | `associations.csv` | 158 | 158 | idem |
| `postes` | `postes.csv` | 277 | 277 | idem |
| `orientations` | `orientations.csv` | 1 749 | 1 749 | idem |
| `benevoles_types_souhaites` | `benevoles.csv:types_souhaites` | 911 | 1 548 | éclatement : 1 548 codes, 0 doublon interne, 0 jeton vide |
| `benevoles_modes_souhaites` | `benevoles.csv:modes_souhaites` | 911 | 1 301 | éclatement : 1 301 codes |
| `postes_publics` | `postes.csv:publics_codes` | 277 | 355 | éclatement : 355 codes |

**Anomalies connues** (signalées, non corrigées ; effectifs Silver = Bronze) : `ANO-ORI-MULTI-ASSO` 44, `ANO-COH-PERMIS` 2, `ANO-COH-STATUT` 1, `ANO-POSTES-IDENTIQUES` 17, `ANO-ESPACE-DOUBLE-POSTES` 40.

## 9. Identité, idempotence, atomicité

**Identité** : `silver_` + 16 hexa du SHA-256 du JSON canonique de :

1. l'empreinte de contenu du lot Bronze ;
2. `VERSION_TRANSFORMATIONS` ;
3. `VERSION_SCHEMAS` ;
4. l'empreinte de `CONFIGURATION_REGLES`.

L'identité ne dépend **ni de la date, ni du commit** : une modification de documentation ne crée pas de lot. Le commit, l'état Git, les versions (Python, pandas, uv, `uv.lock`) et une empreinte du code Silver sont **enregistrés** dans le manifeste (provenance, pas identité).

**Ré-exécution :**

| Situation | Comportement |
|---|---|
| lot absent | création |
| lot présent, sorties recalculées **identiques** (empreintes) | `deja_present` : rien n'est réécrit (date de modification inchangée, testé) |
| lot présent, sorties **différentes** (transformation modifiée sans changement de version) | **rejet bloquant** `SIL-LOT-EXISTANT` : le lot existant n'est pas touché ; incrémenter `VERSION_TRANSFORMATIONS` ou `VERSION_SCHEMAS` |
| lot présent, sorties identiques mais **métadonnées déterministes** du manifeste différentes (schémas décrits, règles appliquées, configuration, format, version du schéma de manifeste, entrées, réconciliation) | **rejet bloquant** `SIL-LOT-EXISTANT` (ajouté à l'étape 04 bis) |
| lot présent, tout identique, mais **code Silver** différent (empreinte informative) | `deja_present` + signal informatif `SIL-CODE-MODIFIE` |
| version ou configuration modifiée | nouvel identifiant, nouveau lot ; l'ancien est conservé |

**Ce qui est détecté** (tests `test_silver.py`) : transformation modifiée qui change une table ; description de schéma modifiée sans changement des CSV ; règle ou métadonnée du manifeste modifiée ; version du schéma de manifeste modifiée ; configuration des règles modifiée (nouvelle identité).

**Limites de la stratégie (assumées pour rester simple) :**

- l'incrément des versions reste **manuel** : la protection repose sur la comparaison avec un lot **existant** du même identifiant. Sur une machine où ce lot n'existe pas (binôme, répertoire neuf), un code modifié sans incrément produit un lot de **même identifiant mais de contenu différent** de celui de la machine de référence. La comparaison des empreintes des 11 tables avec le manifeste de référence (§15) le révèle ; elle n'est pas automatique ;
- un changement de code **sans effet** sur les sorties ni sur le manifeste (refactorisation, commentaire) n'exige pas de nouvelle version : il est seulement signalé (`SIL-CODE-MODIFIE`, information) ;
- les messages des contrôles et le rapport qualité ne font pas partie de la comparaison : une reformulation de message n'invalide pas un lot ;
- l'environnement (versions de pandas, Python) n'entre pas dans l'identité : un changement de comportement de pandas qui modifierait les sorties serait détecté comme une sortie différente (rejet), pas anticipé.

**Atomicité** : écriture dans `.tmp_<id>_<aléa>/`, relecture et comparaison des empreintes (`SIL-ECRITURE`), manifeste relu (`SIL-MANIFESTE`), rapport, passage en lecture seule, puis `os.rename` vers `silver_<id>/`. En cas d'incident, le répertoire temporaire est supprimé et aucun lot partiel n'existe (testé).

**Manifeste** (`manifest.json`, schéma `1.0.0`) : `identifiant_silver`, `empreinte_identite` (composantes), `statut_final`, `lot_bronze` (identifiant, empreinte, statut, validation humaine, dates fournies), `horodatage_creation_utc`, `entrees` (chemin, SHA-256, lignes), `sorties` (table, catégorie, chemin, lignes, colonnes, octets, SHA-256), `format_stockage`, `schemas` (11 tables), `reconciliation`, `regles_appliquees` (avec effectifs), `configuration_regles`, `versions`, `environnement` (Python, uv, `uv.lock`, système, Git), `anomalies`. Le rapport `quality_report.json` reprend le format Bronze, avec `couche`, `lot_bronze`, `anomalies` et `reconciliation`.

## 10. Points signalés (contradictions ou décisions non tranchées)

Conformément à CLAUDE.md §1, ces points sont **signalés et non tranchés** :

1. **Familles de modes.** CLAUDE.md §5 et HT-10 posent que `004`–`015` sont des disponibilités ponctuelles, alors que le doc 08 et PC-17 laissent ouverte la question d'un rapprochement avec des types de mission. Silver retient le **classement seul** (`famille_mode`) sans aucune correspondance ; tout rapprochement reste à valider par le métier.
2. **Nommage RM-04.** Les docs antérieurs citaient `peut_conduire_deduit` à titre d'exemple. Silver utilise `autorisation_conduire_supposee`, à **trois** modalités, plus `regle_rm04_appliquee`, pour distinguer le permis déclaré de la supposition et rappeler qu'il ne s'agit pas d'une vérification juridique. Harmonisé à l'étape 04 bis dans les docs 04, 05, 06, 08 et 09.
3. **Nommage des liaisons.** Les docs 06 et 08 proposaient `benevole_type_souhaite`, `benevole_mode_souhaite`, `poste_public` ; les noms implémentés sont `benevoles_types_souhaites`, `benevoles_modes_souhaites`, `postes_publics`. Harmonisé à l'étape 04 bis (de même `groupe_caracteristiques_identiques` et `statut_au_dump`).
4. **Lecture du `0`.** HT-S01 (lecture de `1` = « oui ») est une hypothèse ; le `0` reste `non_ou_non_renseigne` tant que PC-11 n'est pas tranché. Si le métier confirme « 0 = non », il suffira d'ajouter un statut `negative` (nouvelle `VERSION_TRANSFORMATIONS`).
5. **Public `005`.** Description « handicapé » pour « Enfants-Adolescents » : conservée telle quelle, à faire confirmer.
6. **`type_permis` `1` / `2`.** Aucun référentiel ne les documente ; ils sont conservés et marqués `renseignee`, sans signification inventée.

## 11. Commandes et résultats réellement obtenus (17 décembre 2026)

```bash
uv run python scripts/construire_silver.py --lot-bronze lot_b326805bebd8d8fd   # 1re exécution : cree, VALIDE
uv run python scripts/construire_silver.py --lot-bronze lot_b326805bebd8d8fd   # 2e exécution : deja_present
uv run pytest
```

- Lot créé : `silver_b8daafb5ca4e61e2`, statut **`VALIDE`** ; 145 contrôles exécutés (102 bloquants, 28 majeurs, 12 mineurs, 3 informatifs), **0 non conforme**.
- Seconde exécution : `deja_present`, aucune réécriture.
- Lot Bronze `lot_b326805bebd8d8fd` : 21 fichiers aux empreintes identiques avant et après les deux exécutions.

## 12. Limites

- `statut_au_dump` et les fiches décrivent l'état **au 9/10/2026** : Silver ne reconstruit pas d'historique.
- Les colonnes `*_lecture` et `*_statut` reposent sur des **hypothèses** (HT-S01, SE-07) ; les valeurs d'origine permettent de les réviser.
- L'empreinte du code Silver dans le manifeste est **informative** : seule une version incrémentée change l'identité. Une transformation modifiée sans incrément est détectée **uniquement** si elle change les sorties (rejet `SIL-LOT-EXISTANT`).
- Les 4 CSV métier ne sont **pas** couverts par `verification.json` : leur intégrité repose sur le manifeste Bronze (empreintes à l'ingestion), pas sur une vérification officielle.

## 13. Confidentialité et Git

`datas/silver/*` est exclu par `.gitignore` (seul `.gitkeep` est versionné ; tests `test_donnees_silver_exclues_de_git`). Le notebook 03 n'affiche que des agrégats ; ses sorties sont effacées avant commit. Les docs 10 à 12 ne contiennent aucun identifiant ni aucune ligne individuelle.

## 14. Immutabilité des lots Silver

**Opération exceptionnelle documentée (17 décembre 2026, étape 04).** Le premier lot `silver_b8daafb5ca4e61e2` a été **supprimé puis reconstruit** pendant le développement : la description du schéma de `benevoles` dans son manifeste omettait la source Bronze (`source_bronze`). Les 11 tables étaient identiques ; l'identité, qui ne dépend pas de cette description, est restée la même. Cette suppression a été **acceptée exceptionnellement** par l'équipe (étape 04 bis), car le lot n'était ni validé ni partagé. Le registre `registre_silver.jsonl` (ajout seul) conserve les lignes des deux constructions.

Ce cas a motivé le contrôle `SIL-LOT-EXISTANT` sur les métadonnées déterministes (§9) : la même correction serait aujourd'hui **refusée** sans incrément de `VERSION_SCHEMAS`.

**Règle à partir de l'étape 04 bis :** le lot `silver_b8daafb5ca4e61e2`, validé, est le **lot Silver de référence**. Un lot Silver validé n'est **jamais** supprimé, modifié ni reconstruit en place. Toute évolution passe par une nouvelle version, donc un nouveau lot ; la suppression d'un lot exige une validation explicite et une trace dans ce document (CLAUDE.md §3).

## 15. Règles d'entrée pour Gold (établies à l'étape 04 bis)

Ces règles s'appliqueront à l'étape 05. **Aucun Gold n'est construit à ce stade.**

| Id | Règle | Nature | Fondement |
|---|---|---|---|
| GE-01 | Gold lit **exclusivement** un lot Silver `VALIDE` (manifeste vérifié, empreintes des tables contrôlées par `lire_table_silver`) et reporte son `identifiant_silver`. | Décision de l'étape 04 bis | traçabilité, CLAUDE.md §3 |
| GE-02 | Gold ne lit **jamais** les CSV sources de `datas/` ni un lot Bronze directement. | Décision de l'étape 04 bis | SE-01 |
| GE-03 | Les identifiants (`*_id`, `association_alias`, `groupe_caracteristiques_identiques`, `orientation_id`) servent aux **jointures et à la traçabilité**, jamais de prédicteurs. | CLAUDE.md §7 | identifiants aléatoires |
| GE-04 | Une orientation est une **proposition acceptée par le bénévole** : ni placement, ni début de mission. Le signal positif est défini à ce grain. | CLAUDE.md §6 | doc 04 |
| GE-05 | Une association (ou un poste) **non orientée** pour une décision reste **non étiquetée** (« non observée »), jamais un négatif. Tout échantillonnage de non-étiquetés est documenté et sa sensibilité mesurée. | CLAUDE.md §6 | — |
| GE-06 | `statut_au_dump` (associations, postes) décrit l'état au **9/10/2026** : il ne permet **pas** de reconstruire les disponibilités historiques ni de filtrer les candidats d'une décision passée. | RM-08, SE-08 | fuite temporelle |
| GE-07 | Les **postes identiques** (`groupe_caracteristiques_identiques`) ne doivent pas multiplier artificiellement les chances d'une association : agrégation au niveau association ou dédoublonnage des candidats documenté, à décider en Gold. | SE-04, PC-13 | 32 postes en 15 groupes |
| GE-08 | Les **souhaits** (`types_souhaites`, `modes_souhaites`) ont pu être saisis ou ajustés **après** une orientation : risque de **fuite**. Les évaluations sont faites **avec et sans** ces variables. | PC-09, doc 06 | 78,9 % de concordance exacte |
| GE-09 | Les modes `004`–`015` ne sont **pas** rapprochés des modes `001`–`003` (ni de types de mission) sans table de correspondance validée par le métier ; `famille_mode` est une classification descriptive. | HT-10, PC-17 | §5 |
| GE-10 | La géographie disponible (`zone_* = 31` ou `inconnue_ou_hors31`) ne permet **aucun calcul de distance réelle** ; aucune distance ne sera simulée. | doc 05 | sentinelle |
| GE-11 | Les conventions provisoires de Silver (`non_ou_non_renseigne`, `ambigue`) ne sont pas converties en « non » ni imputées hors d'un pipeline ajusté sur le train. | SE-07, CLAUDE.md §7 | §4 |

## 16. Validation de la reproductibilité (étape 04 bis, 17 décembre 2026)

**Protocole.** Après le commit `a87bbca` (`feat: normalisation Silver et contrôles qualité des données`), dépôt **propre** (aucun fichier modifié ni non suivi), construction Silver depuis **le même lot Bronze** `lot_b326805bebd8d8fd` dans un **répertoire temporaire distinct** (`--silver <temporaire>`), puis seconde exécution dans ce même répertoire. Le lot de référence n'a été ni supprimé ni modifié (empreinte de son `manifest.json` vérifiée identique avant et après). Le répertoire temporaire a été supprimé après les contrôles.

**Résultats (synthèse non sensible) :**

| Vérification | Résultat |
|---|---|
| Identité du lot | `silver_b8daafb5ca4e61e2`, identique ; composantes identiques |
| Statut | `VALIDE` (102 bloquants, 28 majeurs, 12 mineurs, 3 informatifs ; 0 non conforme) |
| Empreintes des 11 tables | identiques au lot de référence (tableau ci-dessous) |
| Volumes et nombre de colonnes | identiques |
| Schémas, entrées, réconciliation, règles appliquées, configuration, format | identiques (métadonnées déterministes du manifeste) |
| Types restaurés (`lire_table_silver`) | conformes au schéma pour toutes les colonnes |
| Tables relues | identiques entre le nouveau lot, la référence et un recalcul en mémoire |
| Contrôles qualité | mêmes identifiants, gravités, résultats et valeurs observées |
| Valeurs d'origine (`SIL-ORIGINAUX`), RM-04, SE-07, reconstruction des liaisons | conformes |
| Effectifs des règles | RM-04 16 ; incohérences permis 2 ; postes identiques 32 en 15 groupes ; statut 1 |
| Idempotence (2ᵉ exécution) | `deja_present`, aucune réécriture |
| Lot Bronze | 21 fichiers inchangés ; 19 copies conformes à son manifeste ; 19 sources `datas/` identiques |
| Provenance Git du nouveau manifeste | commit `a87bbca`, branche `feature/silver`, état `propre` |

| Table | Lignes | Colonnes | SHA-256 (16 premiers caractères) |
|---|---|---|---|
| `ref_types_poste` | 20 | 9 | `b198c6e40f266200` |
| `ref_modes_benevolat` | 16 | 10 | `6faef7cf44789923` |
| `ref_domaines` | 20 | 9 | `d0db6d1d223c33a6` |
| `ref_types_public` | 10 | 9 | `d0443f5bc00a5e35` |
| `benevoles` | 911 | 17 | `5d5fc166ea9e3ea4` |
| `associations` | 158 | 14 | `3a6553b416fd1e1b` |
| `postes` | 277 | 28 | `357b51d55c0c1acd` |
| `orientations` | 1 749 | 6 | `3f484d70bb927b71` |
| `benevoles_types_souhaites` | 1 548 | 5 | `dadc25d086423878` |
| `benevoles_modes_souhaites` | 1 301 | 5 | `65fbe956943db81b` |
| `postes_publics` | 355 | 5 | `54099e9897bf5762` |

**Différences attendues (propres à l'exécution) :** horodatage ; provenance Git ; empreinte informative du code Silver.

**Point de provenance à connaître.** Le lot de référence a été créé **avant** le commit, avec le code de travail (manifeste : commit `61550b0`, état `modifie`). La reconstruction depuis le commit `a87bbca`, dépôt propre, produit **les mêmes tables et les mêmes métadonnées déterministes** : le contenu du lot de référence est donc **reproductible depuis un code versionné**. Son manifeste n'a pas été réécrit (immutabilité, §14) ; cette section fait foi pour le rattachement au commit `a87bbca`. L'empreinte de code diffère parce que le contrôle de la fiche de validation et la détection des métadonnées modifiées ont été durcis à l'étape 04 bis, sans effet sur les sorties.

**Commandes pour reproduire (binôme) :**

```bash
uv run python scripts/construire_silver.py --lot-bronze lot_b326805bebd8d8fd
```

Résultat attendu : `silver_b8daafb5ca4e61e2`, `VALIDE`, et les 11 empreintes ci-dessus, à comparer avec le `manifest.json` produit (`sorties[].sha256`).
