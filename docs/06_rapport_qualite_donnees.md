# 06 — Rapport de qualité des données

**Périmètre :** les quatre CSV de `datas/`, analysés en lecture seule.
**Source des chiffres :** `notebooks/01_analyse_exploratoire.ipynb`, exécuté intégralement dans l'environnement uv (Python 3.13.14, pandas 3.1.2).
**Version :** étape 02 bis — décembre 2026 (intégration des référentiels de `datas/parametres_ctb/`).

> Tous les chiffres ci-dessous ont été **mesurés**. Aucune anomalie n'a été corrigée. Les fichiers sources sont inchangés : empreintes SHA-256 identiques avant et après l'analyse.

## 1. Intégrité physique

| Fichier | Octets | SHA-256 (référence projet) | Lignes | Colonnes | Attendu | Conforme |
|---|---:|---|---:|---:|---:|:---:|
| `benevoles.csv` | 68 311 | `5fcf6764579b61c873a2c710245356bc9aaa85377f82b2dbd78dc04418fbcffc` | 911 | 9 | 911 | ✅ |
| `associations.csv` | 14 554 | `e82965375ee63025343a220adcae528ac864ac83a69281b151a84ee069360240` | 158 | 9 | 158 | ✅ |
| `postes.csv` | 40 825 | `c8ceb7690695c6af7bb02f694c7550198ad03a0fcf4b7496eee150f2614645a0` | 277 | 16 | 277 | ✅ |
| `orientations.csv` | 255 424 | `b1907ecb72906ded4ad466792bd12be0b31c935b513f37324fc539ee145fe0d8` | 1 749 | 5 | 1 749 | ✅ |

- Format : ASCII/UTF-8 sans BOM, fins de ligne **CRLF**, séparateur `,`, aucun guillemet, nombre de champs constant.
- ⚠️ Le `verification.json` fourni à l'étape 02 bis (`datas/parametres_ctb/`) **ne couvre que les 11 référentiels**, qui sont tous conformes (voir `08_referentiels_metier.md`). Pour les 4 CSV ci-dessus, les empreintes restent des **références projet** : aucune empreinte officielle n'est disponible (PC-07 partiellement résolu).

## 2. Tableau des contrôles

77 contrôles ont été exécutés : **68 OK, 2 anomalies, 7 informations**. À l'étape 02, on comptait 68 contrôles, dont 6 anomalies. L'intégration des référentiels a levé 4 anomalies et ajouté 9 contrôles. Le détail complet figure dans le notebook (§4). Les contrôles non nominaux et les contrôles bloquants sont résumés ci-dessous.

| Id | Description | Anomalies | Résultat | Gravité envisagée | Commentaire |
|---|---|---:|:---:|---|---|
| VOL-* | Volumes conformes aux références | 0 | OK | bloquante | 4 tables |
| PK-UNI-* / PK-NUL-* | Clés primaires uniques et non vides | 0 | OK | bloquante | 4 tables |
| FMT-ID-* | Identifiants au format `X_` + 32 hexa | 0 | OK | majeure | 8 colonnes |
| DUP-STRICT-* | Doublons stricts | 0 | OK | majeure | 4 tables |
| FK-ORI-BEN | `orientations.benevole_id → benevoles` | 0 | OK | bloquante | |
| FK-ORI-POS | `orientations.poste_id → postes` | 0 | OK | bloquante | |
| FK-POS-ASS | `postes.association_id → associations` | 0 | OK | bloquante | |
| FK-ORI-ASS | `orientations.association_id → associations` | 0 | OK | bloquante | |
| CONC-ORI-POS-ASS | Association de l'orientation = association du poste | 0 | OK | bloquante | 1 749 / 1 749 concordantes |
| DUP-METIER-ORI-BP | Orientation répétée bénévole × poste | 0 | OK | majeure | |
| VAL-BIN-* | Colonnes 0/1 strictement binaires | 0 | OK | mineure | |
| VAL-ANNEE-* | Années dans [2015 ; 2026] | 0 | OK | majeure | |
| FMT-CODE-* | Codes à 3 chiffres (`\|`), domaines `Dnn` | 0 | OK | majeure | |
| ENS-DUP / ENS-ORDRE | Ensembles sans répétition et triés | 0 | OK | mineure | |
| REF-BIJ-* | Bijection code ↔ libellé (domaine, type, mode) | 0 | OK | majeure | |
| TEMP-ORI-AVANT-ACC | Orientation antérieure à l'accueil | 0 | OK | majeure | |
| **COH-STATUT** | Poste au statut 1 dans une association au statut 0 | **1** | ANOMALIE | mineure | Sens des statuts non documenté |
| REF-MANIFESTE | Référentiels conformes à `verification.json` | 0 | OK | bloquante | 11 / 11 (empreintes et lignes) |
| REF-TYPES-BEN / REF-TYPES-POS | Codes de types présents dans `types_poste` | 0 | OK | majeure | 20 et 19 codes reconnus |
| REF-MODES-BEN / REF-MODES-POS | Codes de modes présents dans `modes_benevolat` | 0 | OK | majeure | 15 et 3 codes reconnus |
| REF-DOMAINES | Codes de domaines présents dans `domaines` | 0 | OK | majeure | 20 codes reconnus |
| REF-PUBLICS | Codes de publics présents dans `types_public` | 0 | OK | majeure | 10 codes reconnus (était une anomalie à l'étape 02) |
| LIB-TYPES-POS / LIB-MODES-POS / LIB-DOMAINES | Libellés identiques au référentiel | 0 | OK | majeure | Comparaison stricte |
| **COH-PERMIS** | `permis_conduire = 0` et `type_permis ≠ 0` | **2** | ANOMALIE | mineure | Ces 2 fiches déclarent aussi un véhicule |
| ESP-DOUBLE-POS | Espaces doubles internes | 40 | INFO | information | `ACCUEIL-PERMANENCE··dans les associations` : **identique au libellé officiel** (anomalie à l'étape 02, requalifiée) |
| REF-TYPES-SANS-POSTE | Types souhaités qu'aucun poste ne porte | 1 | INFO | information | `017` COMPETENCES LINGUISTIQUES (7 bénévoles) |
| REF-MODES-SANS-POSTE | Modes souhaités qu'aucun poste ne porte | 12 | INFO | information | `004`–`015` : disponibilités ponctuelles semaine / week-end |
| DUP-METIER-POS | Postes identiques hors `poste_id` | 17 | INFO | information | 32 postes en 15 groupes ; descriptions supprimées, peut-être des missions distinctes |
| DUP-METIER-BEN | Fiches identiques hors `benevole_id` | 277 | INFO | information | Attendu vu la faible granularité ; ce ne sont pas des doublons de personnes |
| DUP-METIER-ORI-BA | Orientations supplémentaires vers une association déjà orientée | 44 | INFO | information | 41 couples, postes différents, même année : événements distincts |
| TEMP-ORI-APRES-ACC | Orientation postérieure à l'accueil | 7 | INFO | information | 6 à +1 an, 1 à +4 ans |

## 3. Valeurs manquantes, sentinelles, colonnes peu informatives

- **0 % de manquants explicites** (aucune cellule vide, aucune chaîne `NA`/`null`/`?`).
- **Manquants implicites probables (à valider) :**
  - `inconnue_ou_hors31` : 587 bénévoles (64 %) et 16 associations. C'est un regroupement **volontaire** de manquants et de départements extérieurs (fait documenté). La part varie selon l'année d'accueil, de 52 % à 74 % ;
  - `0` dans `taille_salaries` (86), `taille_benevoles` (27) et `type_permis` (885) : « zéro » ou « non renseigné » ;
  - `experience_benevolat_declaree = 0` (899) : « non » ou « non renseigné ».
- **Colonnes constantes ou quasi constantes :** `type_permis_requis` (100 % `0`), `capacite_postes` (276 / 277 `1-9`). Mode souhaité `001` cité par 98 % des bénévoles ; mode de poste `001` pour 89 % des postes.

## 4. Constats descriptifs principaux

| Thème | Constat mesuré |
|---|---|
| Bénévoles | 911 fiches, accueil 2022–2026 (2026 partielle). Types souhaités : 1 code pour 449 fiches, 2 pour 337 ; 201 combinaisons. `007` (TRI-DISTRIBUTION) cité par 35 %. 315 permis, 174 véhicules, **16 véhicules sans permis** (règle RM-04 : 315 → 331 autorisés à conduire en simulation). |
| Associations | 158 associations, 20 domaines. **56 sans poste** (35 %), **72 sans orientation** (46 %), dont 16 ont pourtant au moins un poste. 34 associations au statut actuel `0` ont été orientées. |
| Postes | 277 postes, 19 types, 3 modes, 10 codes de publics (libellés par le référentiel `types_public`). **Aucune date.** 65 postes jamais orientés. **75 postes au statut `0` ont été orientés** ; 400 orientations (23 %) visent un poste aujourd'hui au statut `0`. |
| Orientations | 1 749 événements, 874 bénévoles, 212 postes, 86 associations. **1 705 couples bénévole–association** (conforme au cas d'usage), 1 749 couples bénévole–poste. 2 orientations en moyenne par bénévole orienté (max. 7). 37 bénévoles sans orientation. |
| Temporalité | **99,6 %** des orientations ont lieu l'année de l'accueil ; aucune avant ; 4 bénévoles orientés sur deux années consécutives. |
| Concentration | 86 / 158 associations orientées (54,4 %). La première reçoit **14,4 %** des orientations ; top 5 : **44,3 %** ; top 10 : **58,3 %** ; top 20 : **75,6 %**. Gini : 0,828 (158 associations), 0,684 (86 orientées). Le domaine SOCIAL reçoit 40 % des orientations. |

## 5. Correspondances fiche ↔ poste orienté

Taux mesurés sur les 1 749 orientations, comparés à l'ensemble des 252 347 paires bénévole × poste. Ces paires servent de **point de comparaison descriptif, pas de négatifs**.

| Critère | Orientations | Toutes les paires | Lecture |
|---|---|---|---|
| Type souhaité = type du poste | **99,0 %** (18 exceptions) | 13,0 % | Critère quasi toujours respecté, bien que non éliminatoire (RM-01) |
| Mode souhaité = mode du poste | 97,0 % | 88,6 % | Peu discriminant ; inconnu : 0 % |
| Permis (poste exigeant) | 99 orientations, dont **74 sans permis déclaré** (72 après RM-04) | — | Contrainte souvent non satisfaite : confirme RM-03, ou sens du champ à vérifier |
| Véhicule (poste exigeant) | 101 orientations, dont **84 sans véhicule** | — | Idem |
| Zone (`31` des deux côtés) | 33,2 % correspondance · **66,8 % inconnu** | 34,3 % / 65,7 % | Non interprétable pour 2 orientations sur 3 |

**⚠️ Risque de circularité :** pour **78,9 %** des bénévoles orientés, l'ensemble des types souhaités est **exactement égal** à l'ensemble des types des postes orientés. Deux hypothèses sont possibles. Soit le conseiller filtre par type et s'en écarte très rarement. Soit les souhaits sont saisis ou ajustés **au moment de l'orientation, voire après**. Dans le second cas, `types_souhaites` serait une **fuite d'information**. Ce point est ajouté aux questions métier (PC-09).

## 6. Limites scientifiques

1. **Pas de négatifs fiables :** les propositions écartées ne sont pas conservées ; une association non orientée est « non observée ».
2. **Pas de vérité terrain :** une orientation n'est pas un placement.
3. **Pas d'historique de disponibilité :** aucune date de poste, et `statut_actuel` est postérieur aux décisions. Le catalogue réellement disponible à chaque décision est **inconnu**.
4. **Granularité annuelle :** aucun ordre intra-annuel ; 2026 est partielle.
5. **Géographie :** zone binaire, majoritairement inconnue ; aucune distance possible.
6. **Référentiels :** désormais complets pour les types, modes, domaines et publics (02 bis). Restent non documentés `type_permis`, tailles, zones et statuts. Les souhaits `004`–`015` et `017` n'ont **aucun poste correspondant**. Les référentiels sont extraits deux mois après les données (PC-19).
7. **Circularité possible** entre souhaits de type et orientations.
8. **Biais de popularité** marqué ; 46 % des associations sans historique.
9. **Pseudonymisation, pas anonymisation :** identifiants stables dans l'édition, combinaisons rares de profils.

## 7. Décisions métier applicables

| Règle | Application constatée ou prévue |
|---|---|
| RM-01 / RM-02 | Les souhaits ne filtrent pas les candidats ; 18 orientations hors type souhaité existent. |
| RM-03 | Permis et véhicule non éliminatoires ; confirmé par les données (contraintes souvent non satisfaites). |
| RM-04 | 16 fiches concernées ; colonne dérivée à créer en Silver, données originales conservées. |
| RM-06 / RM-07 | Signal positif = orientation ; aucun vocabulaire de « placement ». |
| RM-08 | Associations non orientées = non étiquetées. |
| RM-09 / RM-10 | Mesurer couverture et concentration ; le top 5 concentre déjà 44 % des orientations. |
| RM-14 | Concordance vérifiée à 100 %. |

## 8. Recommandations pour Bronze

1. Copier les 4 CSV **à l'identique** dans `datas/bronze/` (octets inchangés). Ne pas les réécrire via pandas.
2. Écrire un **manifeste d'ingestion** : date de l'export (9/10/2026), date et identifiant du lot, nom, taille, SHA-256 et nombre de lignes de chaque fichier, version du code. Il remplace provisoirement `verification.json`.
3. Rejouer les **contrôles bloquants** (volumes, clés primaires, clés étrangères, concordance association) comme **garde-fous** : en cas d'échec, l'ingestion s'arrête.
4. Journaliser les **anomalies non bloquantes** (espaces doubles, codes hors référentiel, incohérences permis/statut) **sans les corriger**.

## 9. Recommandations pour Silver

1. **Lecture en texte** (`dtype=str`, `na_filter=False`), puis **typage explicite** colonne par colonne :
   - années en entier ;
   - 0/1 en booléen, une fois le sens validé ;
   - classes en catégories **ordonnées** ;
   - codes **toujours en texte**.
2. **Normalisation des libellés :** espaces multiples réduits dans une colonne **normalisée**, la valeur d'origine étant conservée.
3. **Tables de liaison** pour les ensembles :
   - `benevoles_types_souhaites (benevole_id, type_code)` ;
   - `benevoles_modes_souhaites (benevole_id, mode_code)` ;
   - `postes_publics (poste_id, public_code)`.

   (Noms implémentés à l'étape 04, doc 11.)
4. **Référentiels (étape 02 bis) :** tables `ref_type_poste` (20), `ref_mode_benevolat` (16), `ref_domaine` (20) et `ref_public` (10), chargées depuis `datas/parametres_ctb/` après vérification du manifeste. Jointure **par `code`**. Règles de validation RV-01 à RV-08 : voir `08_referentiels_metier.md`.
5. **Sentinelles :** coder `inconnue_ou_hors31` comme une modalité explicite « inconnue » (ne pas la remplacer par NaN sans le documenter). Ajouter des indicateurs `*_est_inconnu` si nécessaire.
6. **Règle RM-04 :** colonnes dérivées `autorisation_conduire_supposee` et `regle_rm04_appliquee`, avec la règle tracée (étape 04).
7. **Doublons :**
   - doublons stricts : aucun (contrôle maintenu) ;
   - orientations multiples vers une même association : **conservées** (événements distincts) ;
   - postes identiques hors id : **conservés et signalés** (`groupe_caracteristiques_identiques`, étape 04).
8. **Statuts actuels :** conservés, renommés de façon explicite (`statut_au_dump`, étape 04) pour éviter tout usage historique.
9. **Documenter** chaque transformation (entrée, règle, sortie) et versionner le manifeste Silver.

## 10. Questions métier ouvertes (issues de l'EDA)

Ces questions complètent `docs/04_regles_metier.md` (PC-09 à PC-14) :

1. **Quand les souhaits de type et de mode sont-ils saisis ?** Peuvent-ils être modifiés après une orientation ? (circularité, PC-09)
2. ~~Les modes souhaités `004`–`015` relèvent-ils d'un autre référentiel que les modes de poste ? (PC-10)~~ **Résolu (02 bis)** : même référentiel ; disponibilités ponctuelles.
3. Sens des valeurs : `statut_actuel` 0/1, `type_permis` 0/1/2, `0` des tailles, `experience_benevolat_declaree = 0`. (PC-11)
4. Pourquoi des orientations vers des postes exigeant un permis ou un véhicule concernent-elles majoritairement des bénévoles qui n'en déclarent pas ? (PC-12)
5. Les 32 postes identiques en 15 groupes sont-ils des doublons de saisie ou des missions distinctes ? (PC-13)
6. Le domaine `ASSOCIATION PARTENAIRE` (7 associations, aucune orientation) désigne-t-il une catégorie d'activité ? (PC-14)

Points traités à l'étape 02 bis : la question 2 (modes `004`–`015`) est **résolue** (PC-10), et le mapping des codes (PC-02) est **résolu**. De nouvelles questions sur les référentiels (PC-15 à PC-19) figurent dans `08_referentiels_metier.md`.
