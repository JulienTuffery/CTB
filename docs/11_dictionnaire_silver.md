# 11 — Dictionnaire des données Silver

**Version des schémas :** `1.0.0` (`src/ctb/silver/schemas.py`, source unique de ce dictionnaire). **Lot de référence :** `silver_b8daafb5ca4e61e2` (issu de `lot_b326805bebd8d8fd`).
**Voir aussi :** `docs/10_normalisation_silver.md` (règles), `docs/12_schema_relations_silver.md` (relations), `docs/05_dictionnaire_donnees.md` (données sources).

> Ce dictionnaire décrit des **colonnes**, jamais des valeurs individuelles. Les volumes sont des **faits** mesurés sur le lot de référence.

## Conventions

**Types logiques → types pandas à la relecture** (`lire_table_silver`) :

| Type logique | Type pandas | Usage |
|---|---|---|
| `identifiant` | `string` | identifiants pseudonymisés (jamais une variable prédictive) |
| `code` | `string` | codes catégoriels, zéros initiaux préservés, jamais convertis en nombre |
| `texte` | `string` | texte libre ou ensemble d'origine |
| `categorie` | `string` | modalité textuelle d'un domaine fermé (non ordinale) |
| `annee` | `Int64` | année (entier nullable) |
| `booleen` | `boolean` | indicateur dérivé vrai / faux |
| `entier` | `Int64` | comptage dérivé |

**Origine d'une colonne :**

- `source:<col>` — valeur d'origine **inchangée** (contrôle `SIL-ORIGINAUX`) ;
- `renommee:<col>` — valeur d'origine inchangée sous un nom explicite (`statut_actuel` → `statut_au_dump`, `libelle` → `libelle_officiel`, `id` → `id_source`) ;
- `referentiel:<ref>` — valeur obtenue par jointure **par code** au référentiel ;
- `derivee` — interprétation ajoutée **à côté** des valeurs d'origine (jamais à leur place).

**Vocabulaires des colonnes dérivées :**

| Suffixe / colonne | Modalités | Sens |
|---|---|---|
| `*_lecture` (colonnes 0/1) | `oui`, `non_ou_non_renseigne`, `invalide`, `absente` | `1` lu « oui » (HT-S01) ; `0` **jamais** lu « non » : `non_ou_non_renseigne` est une **convention provisoire**, pas une signification métier confirmée (PC-11, SE-07) |
| `*_statut` (valeurs codées) | `renseignee`, `negative`, `ambigue`, `sentinelle`, `non_applicable`, `absente`, `invalide` | voir doc 10 §4 ; `negative` et `non_applicable` sont déclarés mais **aucune** colonne de ce jeu ne les établit |
| `autorisation_conduire_supposee` | `oui_permis_declare`, `oui_supposee_vehicule_declare`, `non_etablie` | RM-04 ; supposition métier, **pas** une vérification juridique |
| `famille_mode` | `mode_de_poste`, `disponibilite_ponctuelle`, `autre_non_documente` | **classification descriptive** (HT-10) ; ce n'est **pas** une correspondance métier entre 004–015 et 001–003, qui reste non validée (PC-17) |

Sérialisation : CSV UTF-8 sans BOM, LF, `,`, cellule vide = valeur absente, booléens `true`/`false`, lignes triées par clé primaire.

## Référentiels (`referentiels/`)

### `ref_types_poste`

- **Grain :** une ligne = une modalité du référentiel types_poste
- **Clé primaire :** `(code)`
- **Source Bronze :** `parametres_ctb/types_poste.csv`
- **Volume (lot de référence) :** 20 lignes, 9 colonnes

| Colonne | Type | Origine | Nullable | Domaine | Description |
|---|---|---|---|---|---|
| `code` | code | `source:code` | non | — | Code officiel (clé de jointure, texte) |
| `libelle_officiel` | texte | `renommee:libelle` | non | — | Libellé officiel, inchangé (espaces compris) |
| `libelle_affichage` | texte | `derivee` | non | — | Libellé normalisé pour l'affichage (espaces réduits) |
| `description` | texte | `source:description` | oui | — | Description officielle (NA si NULL SQL) |
| `is_active` | code | `source:is_active` | non | `0`, `1` | Valeur d'origine de is_active |
| `est_actif` | booleen | `derivee` | non | — | Vrai si is_active = 1 (colonne booléenne SQL) |
| `id_source` | code | `renommee:id` | non | — | Identifiant interne du référentiel (traçabilité ; jamais de jointure) |
| `fichier_source` | texte | `derivee` | non | — | Fichier du lot Bronze d'où provient la ligne |
| `date_extraction` | texte | `derivee` | non | — | Date d'extraction fournie (17/12/2026), format ISO |

### `ref_modes_benevolat`

- **Grain :** une ligne = une modalité du référentiel modes_benevolat
- **Clé primaire :** `(code)`
- **Source Bronze :** `parametres_ctb/modes_benevolat.csv`
- **Volume (lot de référence) :** 16 lignes, 10 colonnes

| Colonne | Type | Origine | Nullable | Domaine | Description |
|---|---|---|---|---|---|
| `code` | code | `source:code` | non | — | Code officiel (clé de jointure, texte) |
| `libelle_officiel` | texte | `renommee:libelle` | non | — | Libellé officiel, inchangé (espaces compris) |
| `libelle_affichage` | texte | `derivee` | non | — | Libellé normalisé pour l'affichage (espaces réduits) |
| `description` | texte | `source:description` | oui | — | Description officielle (NA si NULL SQL) |
| `is_active` | code | `source:is_active` | non | `0`, `1` | Valeur d'origine de is_active |
| `est_actif` | booleen | `derivee` | non | — | Vrai si is_active = 1 (colonne booléenne SQL) |
| `id_source` | code | `renommee:id` | non | — | Identifiant interne du référentiel (traçabilité ; jamais de jointure) |
| `famille_mode` | categorie | `derivee` | non | `mode_de_poste`, `disponibilite_ponctuelle`, `autre_non_documente` | Famille du mode : 001–003 modes de poste ; 004–015 disponibilités ponctuelles (CLAUDE.md §5, HT-10) ; 016 autre. Aucune correspondance entre familles (PC-17) |
| `fichier_source` | texte | `derivee` | non | — | Fichier du lot Bronze d'où provient la ligne |
| `date_extraction` | texte | `derivee` | non | — | Date d'extraction fournie (17/12/2026), format ISO |

### `ref_domaines`

- **Grain :** une ligne = une modalité du référentiel domaines
- **Clé primaire :** `(code)`
- **Source Bronze :** `parametres_ctb/domaines.csv`
- **Volume (lot de référence) :** 20 lignes, 9 colonnes

| Colonne | Type | Origine | Nullable | Domaine | Description |
|---|---|---|---|---|---|
| `code` | code | `source:code` | non | — | Code officiel (clé de jointure, texte) |
| `libelle_officiel` | texte | `renommee:libelle` | non | — | Libellé officiel, inchangé (espaces compris) |
| `libelle_affichage` | texte | `derivee` | non | — | Libellé normalisé pour l'affichage (espaces réduits) |
| `description` | texte | `source:description` | oui | — | Description officielle (NA si NULL SQL) |
| `is_active` | code | `source:is_active` | non | `0`, `1` | Valeur d'origine de is_active |
| `est_actif` | booleen | `derivee` | non | — | Vrai si is_active = 1 (colonne booléenne SQL) |
| `id_source` | code | `renommee:id` | non | — | Identifiant interne du référentiel (traçabilité ; jamais de jointure) |
| `fichier_source` | texte | `derivee` | non | — | Fichier du lot Bronze d'où provient la ligne |
| `date_extraction` | texte | `derivee` | non | — | Date d'extraction fournie (17/12/2026), format ISO |

### `ref_types_public`

- **Grain :** une ligne = une modalité du référentiel types_public
- **Clé primaire :** `(code)`
- **Source Bronze :** `parametres_ctb/types_public.csv`
- **Volume (lot de référence) :** 10 lignes, 9 colonnes

| Colonne | Type | Origine | Nullable | Domaine | Description |
|---|---|---|---|---|---|
| `code` | code | `source:code` | non | — | Code officiel (clé de jointure, texte) |
| `libelle_officiel` | texte | `renommee:libelle` | non | — | Libellé officiel, inchangé (espaces compris) |
| `libelle_affichage` | texte | `derivee` | non | — | Libellé normalisé pour l'affichage (espaces réduits) |
| `description` | texte | `source:description` | oui | — | Description officielle (NA si NULL SQL) |
| `is_active` | code | `source:is_active` | non | `0`, `1` | Valeur d'origine de is_active |
| `est_actif` | booleen | `derivee` | non | — | Vrai si is_active = 1 (colonne booléenne SQL) |
| `id_source` | code | `renommee:id` | non | — | Identifiant interne du référentiel (traçabilité ; jamais de jointure) |
| `fichier_source` | texte | `derivee` | non | — | Fichier du lot Bronze d'où provient la ligne |
| `date_extraction` | texte | `derivee` | non | — | Date d'extraction fournie (17/12/2026), format ISO |

## Tables d'entités et d'événements (`tables/`)

### `benevoles`

- **Grain :** une ligne = une fiche bénévole au 9/10/2026
- **Clé primaire :** `(benevole_id)`
- **Source Bronze :** `benevoles.csv`
- **Volume (lot de référence) :** 911 lignes, 17 colonnes

| Colonne | Type | Origine | Nullable | Domaine | Description |
|---|---|---|---|---|---|
| `benevole_id` | identifiant | `source:benevole_id` | non | — | Identifiant pseudonymisé (édition courante) |
| `annee_accueil` | annee | `source:annee_accueil` | non | — | Année d'accueil au CTB |
| `types_souhaites` | texte | `source:types_souhaites` | non | — | Ensemble d'origine (codes séparés par \|) ; éclaté dans benevoles_types_souhaites |
| `modes_souhaites` | texte | `source:modes_souhaites` | non | — | Ensemble d'origine ; éclaté dans benevoles_modes_souhaites |
| `permis_conduire` | code | `source:permis_conduire` | non | `0`, `1` | Valeur d'origine 0/1 (permis déclaré si 1) |
| `permis_conduire_lecture` | categorie | `derivee` | non | `oui`, `non_ou_non_renseigne`, `invalide`, `absente` | Lecture : « oui » si 1 ; « non_ou_non_renseigne » si 0 (sens du 0 non confirmé, PC-11) |
| `type_permis` | code | `source:type_permis` | non | — | Code d'origine du type de permis (non documenté) |
| `type_permis_statut` | categorie | `derivee` | non | `renseignee`, `negative`, `ambigue`, `sentinelle`, `non_applicable`, `absente`, `invalide` | Statut de la valeur de type_permis : 0 = ambigue (291 titulaires d'un permis ont 0) ; 1, 2 = codes non documentés |
| `incoherence_permis_type_permis` | booleen | `derivee` | non | — | Vrai si permis_conduire = 0 et type_permis ≠ 0 (signalée, non corrigée ; PC-11) |
| `vehicule_personnel` | code | `source:vehicule_personnel` | non | `0`, `1` | Valeur d'origine 0/1 (véhicule déclaré si 1) |
| `vehicule_personnel_lecture` | categorie | `derivee` | non | `oui`, `non_ou_non_renseigne`, `invalide`, `absente` | Lecture : « oui » si 1 ; « non_ou_non_renseigne » si 0 (sens du 0 non confirmé, PC-11) |
| `autorisation_conduire_supposee` | categorie | `derivee` | non | `oui_permis_declare`, `oui_supposee_vehicule_declare`, `non_etablie` | RM-04 : « oui_permis_declare » si permis = 1 ; « oui_supposee_vehicule_declare » si permis = 0 et véhicule = 1 ; sinon « non_etablie ». Supposition métier, PAS une vérification juridique |
| `regle_rm04_appliquee` | booleen | `derivee` | non | — | Vrai si l'autorisation résulte uniquement de la règle RM-04 (véhicule sans permis déclaré) |
| `experience_benevolat_declaree` | code | `source:experience_benevolat_declaree` | non | `0`, `1` | Valeur d'origine 0/1 (expérience déclarée si 1) |
| `experience_benevolat_declaree_lecture` | categorie | `derivee` | non | `oui`, `non_ou_non_renseigne`, `invalide`, `absente` | Lecture : « oui » si 1 ; « non_ou_non_renseigne » si 0 (sens du 0 non confirmé, PC-11) |
| `zone_residence` | categorie | `source:zone_residence` | non | `31`, `inconnue_ou_hors31` | Zone d'origine |
| `zone_residence_statut` | categorie | `derivee` | non | `renseignee`, `negative`, `ambigue`, `sentinelle`, `non_applicable`, `absente`, `invalide` | Statut de la valeur de zone_residence : « inconnue_ou_hors31 » = sentinelle (manquants et hors département) |

### `associations`

- **Grain :** une ligne = une association partenaire
- **Clé primaire :** `(association_id)`
- **Source Bronze :** `associations.csv`
- **Volume (lot de référence) :** 158 lignes, 14 colonnes
- **Clés étrangères :** `domaine_code` → `ref_domaines.code` (bloquant)

| Colonne | Type | Origine | Nullable | Domaine | Description |
|---|---|---|---|---|---|
| `association_id` | identifiant | `source:association_id` | non | — | Identifiant pseudonymisé |
| `association_alias` | texte | `source:association_alias` | non | — | Alias fictif dérivé de l'identifiant (affichage ; jamais une variable) |
| `domaine_code` | code | `source:domaine_code` | non | — | Code du domaine (ref_domaines) |
| `domaine_libelle` | texte | `source:domaine_libelle` | non | — | Libellé d'origine (contrôlé RV-05) |
| `domaine_libelle_affichage` | texte | `referentiel:domaines` | non | — | Libellé d'affichage du référentiel |
| `taille_salaries` | categorie | `source:taille_salaries` | non | `0`, `1-9`, `10-49`, `50+` | Classe d'effectif salarié (non ordinale en Silver) |
| `taille_salaries_statut` | categorie | `derivee` | non | `renseignee`, `negative`, `ambigue`, `sentinelle`, `non_applicable`, `absente`, `invalide` | Statut de la valeur de taille_salaries : « 0 » = ambigue (zéro ou non renseigné) |
| `taille_benevoles` | categorie | `source:taille_benevoles` | non | `0`, `1-9`, `10-49`, `50+` | Classe d'effectif bénévole |
| `taille_benevoles_statut` | categorie | `derivee` | non | `renseignee`, `negative`, `ambigue`, `sentinelle`, `non_applicable`, `absente`, `invalide` | Statut de la valeur de taille_benevoles : « 0 » = ambigue |
| `cotisation_benevole_demandee` | code | `source:cotisation_benevole_demandee` | non | `0`, `1` | Valeur d'origine 0/1 (cotisation demandée si 1) |
| `cotisation_benevole_demandee_lecture` | categorie | `derivee` | non | `oui`, `non_ou_non_renseigne`, `invalide`, `absente` | Lecture : « oui » si 1 ; « non_ou_non_renseigne » si 0 (sens du 0 non confirmé, PC-11) |
| `zone_siege` | categorie | `source:zone_siege` | non | `31`, `inconnue_ou_hors31` | Zone d'origine du siège |
| `zone_siege_statut` | categorie | `derivee` | non | `renseignee`, `negative`, `ambigue`, `sentinelle`, `non_applicable`, `absente`, `invalide` | Statut de la valeur de zone_siege : « inconnue_ou_hors31 » = sentinelle |
| `statut_au_dump` | code | `renommee:statut_actuel` | non | `0`, `1` | Statut observé au 9/10/2026 (sens 0/1 non documenté) ; jamais une disponibilité historique (SE-08) |

### `postes`

- **Grain :** une ligne = un poste (mission) d'une association
- **Clé primaire :** `(poste_id)`
- **Source Bronze :** `postes.csv`
- **Volume (lot de référence) :** 277 lignes, 28 colonnes
- **Clés étrangères :** `association_id` → `associations.association_id` (bloquant) ; `type_code` → `ref_types_poste.code` (bloquant) ; `mode_code` → `ref_modes_benevolat.code` (bloquant)

| Colonne | Type | Origine | Nullable | Domaine | Description |
|---|---|---|---|---|---|
| `poste_id` | identifiant | `source:poste_id` | non | — | Identifiant pseudonymisé |
| `association_id` | identifiant | `source:association_id` | non | — | Association propriétaire |
| `type_code` | code | `source:type_code` | non | — | Type de mission (ref_types_poste) |
| `type_libelle` | texte | `source:type_libelle` | non | — | Libellé d'origine (contrôlé RV-05) |
| `type_libelle_affichage` | texte | `referentiel:types_poste` | non | — | Libellé d'affichage |
| `mode_code` | code | `source:mode_code` | non | — | Mode de bénévolat (ref_modes_benevolat) |
| `mode_libelle` | texte | `source:mode_libelle` | non | — | Libellé d'origine (contrôlé RV-05) |
| `mode_libelle_affichage` | texte | `referentiel:modes_benevolat` | non | — | Libellé d'affichage |
| `publics_codes` | texte | `source:publics_codes` | non | — | Ensemble d'origine ; éclaté dans postes_publics |
| `contact_public` | code | `source:contact_public` | non | `0`, `1` | Valeur d'origine 0/1 (contact avec le public si 1) |
| `contact_public_lecture` | categorie | `derivee` | non | `oui`, `non_ou_non_renseigne`, `invalide`, `absente` | Lecture : « oui » si 1 ; « non_ou_non_renseigne » si 0 (sens du 0 non confirmé, PC-11) |
| `competence_pro_souhaitee` | code | `source:competence_pro_souhaitee` | non | `0`, `1` | Valeur d'origine 0/1 (compétence souhaitée si 1) |
| `competence_pro_souhaitee_lecture` | categorie | `derivee` | non | `oui`, `non_ou_non_renseigne`, `invalide`, `absente` | Lecture : « oui » si 1 ; « non_ou_non_renseigne » si 0 (sens du 0 non confirmé, PC-11) |
| `permis_requis` | code | `source:permis_requis` | non | `0`, `1` | Valeur d'origine 0/1 (permis requis si 1) |
| `permis_requis_lecture` | categorie | `derivee` | non | `oui`, `non_ou_non_renseigne`, `invalide`, `absente` | Lecture : « oui » si 1 ; « non_ou_non_renseigne » si 0 (sens du 0 non confirmé, PC-11) |
| `type_permis_requis` | code | `source:type_permis_requis` | non | — | Code d'origine (constant à 0, non documenté) |
| `type_permis_requis_statut` | categorie | `derivee` | non | `renseignee`, `negative`, `ambigue`, `sentinelle`, `non_applicable`, `absente`, `invalide` | Statut de la valeur de type_permis_requis : 0 = ambigue ; autres codes non documentés |
| `vehicule_requis` | code | `source:vehicule_requis` | non | `0`, `1` | Valeur d'origine 0/1 (véhicule requis si 1) |
| `vehicule_requis_lecture` | categorie | `derivee` | non | `oui`, `non_ou_non_renseigne`, `invalide`, `absente` | Lecture : « oui » si 1 ; « non_ou_non_renseigne » si 0 (sens du 0 non confirmé, PC-11) |
| `formation_assuree` | code | `source:formation_assuree` | non | `0`, `1` | Valeur d'origine 0/1 (formation assurée si 1) |
| `formation_assuree_lecture` | categorie | `derivee` | non | `oui`, `non_ou_non_renseigne`, `invalide`, `absente` | Lecture : « oui » si 1 ; « non_ou_non_renseigne » si 0 (sens du 0 non confirmé, PC-11) |
| `frais_rembourses` | code | `source:frais_rembourses` | non | `0`, `1` | Valeur d'origine 0/1 (frais remboursés si 1) |
| `frais_rembourses_lecture` | categorie | `derivee` | non | `oui`, `non_ou_non_renseigne`, `invalide`, `absente` | Lecture : « oui » si 1 ; « non_ou_non_renseigne » si 0 (sens du 0 non confirmé, PC-11) |
| `capacite_postes` | categorie | `source:capacite_postes` | non | `1-9`, `10-49`, `50+` | Classe de capacité (non ordinale en Silver) |
| `statut_au_dump` | code | `renommee:statut_actuel` | non | `0`, `1` | Statut observé au 9/10/2026 (sens non documenté) ; jamais une disponibilité historique |
| `statut_poste_1_association_0` | booleen | `derivee` | non | — | Vrai si le poste est au statut 1 et son association au statut 0 (signalé, non corrigé) |
| `groupe_caracteristiques_identiques` | code | `derivee` | oui | — | Identifiant de groupe des postes identiques hors poste_id (doublons métier POTENTIELS, conservés) ; NA si le poste est unique |
| `taille_groupe_caracteristiques_identiques` | entier | `derivee` | non | — | Nombre de postes du groupe (1 si unique) |

### `orientations`

- **Grain :** une ligne = un événement d'orientation (proposition acceptée par le bénévole ; pas une prise de poste)
- **Clé primaire :** `(orientation_id)`
- **Source Bronze :** `orientations.csv`
- **Volume (lot de référence) :** 1749 lignes, 6 colonnes
- **Clés étrangères :** `benevole_id` → `benevoles.benevole_id` (bloquant) ; `poste_id` → `postes.poste_id` (bloquant) ; `association_id` → `associations.association_id` (bloquant)

| Colonne | Type | Origine | Nullable | Domaine | Description |
|---|---|---|---|---|---|
| `orientation_id` | identifiant | `source:orientation_id` | non | — | Identifiant pseudonymisé de l'événement |
| `benevole_id` | identifiant | `source:benevole_id` | non | — | Bénévole orienté |
| `poste_id` | identifiant | `source:poste_id` | non | — | Poste proposé |
| `association_id` | identifiant | `source:association_id` | non | — | Association (redondante, contrôlée) |
| `annee_orientation` | annee | `source:annee_orientation` | non | — | Année de l'orientation (pas d'horodatage) |
| `association_concorde_avec_poste` | booleen | `derivee` | non | — | Vrai si association_id = association du poste (RM-14) |

## Tables de liaison (`liaisons/`)

### `benevoles_types_souhaites`

- **Grain :** une ligne = un code distinct présent dans types_souhaites pour une ligne de benevoles
- **Clé primaire :** `(benevole_id, type_code)`
- **Source Bronze :** `benevoles.csv:types_souhaites`
- **Volume (lot de référence) :** 1548 lignes, 5 colonnes
- **Clés étrangères :** `benevole_id` → `benevoles.benevole_id` (bloquant) ; `type_code` → `ref_types_poste.code` (majeur, si code_reconnu)

| Colonne | Type | Origine | Nullable | Domaine | Description |
|---|---|---|---|---|---|
| `benevole_id` | identifiant | `source:benevole_id` | non | — | Clé de benevoles |
| `type_code` | code | `derivee` | non | — | Code élémentaire issu de l'éclatement de types_souhaites (texte) |
| `rang_source` | entier | `derivee` | non | — | Position (à partir de 1) de la première occurrence dans le champ |
| `occurrences_source` | entier | `derivee` | non | — | Nombre d'occurrences du code dans le champ (doublon interne si > 1) |
| `code_reconnu` | booleen | `derivee` | non | — | Vrai si le code existe dans ref_types_poste (RV-04) |

### `benevoles_modes_souhaites`

- **Grain :** une ligne = un code distinct présent dans modes_souhaites pour une ligne de benevoles
- **Clé primaire :** `(benevole_id, mode_code)`
- **Source Bronze :** `benevoles.csv:modes_souhaites`
- **Volume (lot de référence) :** 1301 lignes, 5 colonnes
- **Clés étrangères :** `benevole_id` → `benevoles.benevole_id` (bloquant) ; `mode_code` → `ref_modes_benevolat.code` (majeur, si code_reconnu)

| Colonne | Type | Origine | Nullable | Domaine | Description |
|---|---|---|---|---|---|
| `benevole_id` | identifiant | `source:benevole_id` | non | — | Clé de benevoles |
| `mode_code` | code | `derivee` | non | — | Code élémentaire issu de l'éclatement de modes_souhaites (texte) |
| `rang_source` | entier | `derivee` | non | — | Position (à partir de 1) de la première occurrence dans le champ |
| `occurrences_source` | entier | `derivee` | non | — | Nombre d'occurrences du code dans le champ (doublon interne si > 1) |
| `code_reconnu` | booleen | `derivee` | non | — | Vrai si le code existe dans ref_modes_benevolat (RV-04) |

### `postes_publics`

- **Grain :** une ligne = un code distinct présent dans publics_codes pour une ligne de postes
- **Clé primaire :** `(poste_id, public_code)`
- **Source Bronze :** `postes.csv:publics_codes`
- **Volume (lot de référence) :** 355 lignes, 5 colonnes
- **Clés étrangères :** `poste_id` → `postes.poste_id` (bloquant) ; `public_code` → `ref_types_public.code` (majeur, si code_reconnu)

| Colonne | Type | Origine | Nullable | Domaine | Description |
|---|---|---|---|---|---|
| `poste_id` | identifiant | `source:poste_id` | non | — | Clé de postes |
| `public_code` | code | `derivee` | non | — | Code élémentaire issu de l'éclatement de publics_codes (texte) |
| `rang_source` | entier | `derivee` | non | — | Position (à partir de 1) de la première occurrence dans le champ |
| `occurrences_source` | entier | `derivee` | non | — | Nombre d'occurrences du code dans le champ (doublon interne si > 1) |
| `code_reconnu` | booleen | `derivee` | non | — | Vrai si le code existe dans ref_types_public (RV-04) |

## Colonnes volontairement absentes

- **Aucun label, cible, négatif ni score** : Silver ne construit aucun exemple d'apprentissage (CLAUDE.md §6).
- **Aucune disponibilité historique** : `statut_au_dump` décrit l'état au 9/10/2026 (SE-08).
- **Aucun attribut issu des 5 référentiels hors périmètre** (SE-06).
- **Aucun encodage** (one-hot, ordinal) ni imputation : réservés à un pipeline scikit-learn ajusté sur le train (CLAUDE.md §7).
