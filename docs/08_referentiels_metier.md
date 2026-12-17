# 08 — Référentiels métier

**Source :** `datas/parametres_ctb/`, transmis par le métier (extraction du **17 décembre 2026** depuis le dump `backup/ctb_repo.sql`).
**Analyse :** `notebooks/01_analyse_exploratoire.ipynb`, section 4 (étape 02 bis). Tous les chiffres ci-dessous ont été mesurés.
**Version :** étape 02 bis — décembre 2026.

> Les fichiers de `datas/parametres_ctb/` sont des **sources** : ils ne sont jamais modifiés. Leurs CSV sont exclus de Git (`*.csv` dans `.gitignore`, vérifié avec `git check-ignore`).

## 1. Inventaire

Format commun : CSV UTF-8 sans BOM, fins de ligne CRLF, séparateur `,`, guillemets uniquement autour des libellés contenant une virgule (`prescripteur`). Colonnes `id, code, libelle, description, is_active`, sauf :

- `tranches_age`, qui ajoute `trancheInferieure` et `trancheSuperieure` ;
- `annees_cotisation`, qui ne contient que `id` et `annee`.

Une cellule vide correspond à une valeur `NULL` SQL.

| Référentiel | Rôle métier | Lignes | Clé | Codes dupliqués | Descriptions renseignées | Inactifs | Espaces parasites | Classement |
|---|---|---:|---|---:|---:|---:|---|---|
| `types_poste` | Types de mission | 20 | `code` (001–020) | 0 | 0 | 0 | `002` : double espace | **Directement utile** |
| `modes_benevolat` | Modes de bénévolat | 16 | `code` (001–016) | 0 | 2 | 0 | `008` : double espace | **Directement utile** |
| `types_public` | Publics des postes | 10 | `code` (001–010) | 0 | 1 | 0 | — | **Directement utile** |
| `domaines` | Domaines des associations | 20 | `code` (D01–D20) | 0 | 1 | 0 | — | **Directement utile** |
| `mots_cles` | Disponibilités, bénéficiaires, accessibilité | 18 | `code` (formats mixtes `001`, `01`) | 0 | 1 | 2 | — | Potentiellement utile |
| `annees_cotisation` | Années de cotisation | 10 | `annee` (2017–2026) | 0 | — | — | — | Potentiellement utile |
| `categorie_professionnelle` | Catégorie professionnelle (personne) | 5 | `code` | 0 | 0 | 0 | — | Hors périmètre |
| `niveau_etude` | Niveau d'étude (personne) | 5 | `code` | 0 | 0 | 0 | — | Hors périmètre |
| `situation_sociale` | Situation sociale (personne) | 6 | `code` | 0 | 0 | 0 | `004` « Etudiant » : espace final | Hors périmètre |
| `tranches_age` | Tranche d'âge (personne) | 4 | **`id`** (code `003` dupliqué) | **1** | 1 | 0 | description : espace final | Hors périmètre |
| `prescripteur` | Canal de connaissance du CTB (personne) | 11 | `code` | 0 | 0 | 0 | — | Hors périmètre |

Constats transverses :

- `id` est unique partout. Il ne suit **pas** l'ordre des codes : dans `types_poste`, l'`id` 9 correspond au code `010` ; dans `types_public`, les `id` 6 et 7 correspondent aux codes `007` et `006`. **La jointure se fait toujours par `code`.**
- Hors `description`, aucune valeur n'est manquante.

## 2. Vérification du manifeste `verification.json`

**Structure :**

- `source` et `source_sha256` : le dump d'origine ;
- `tables` : pour chacune des 11 tables, `lignes` (lignes de données, hors en-tête) et `sha256` (sur les octets du fichier) ;
- `codes_dupliques` : `tranches_age` → `003` en double ;
- `compatibilite_csv_pedagogiques` : « codes existants vérifiés ».

| Périmètre | Fichiers | Résultat |
|---|---|---|
| 11 référentiels | `parametres_ctb/*.csv` | ✅ **Vérifiés** : 11 / 11 empreintes SHA-256 et 11 / 11 nombres de lignes conformes |
| 4 CSV principaux | `benevoles`, `associations`, `postes`, `orientations` | ⚠️ **Non couverts** par le manifeste : aucune empreinte officielle disponible |
| Documentation | `parametres_ctb/README.md`, `verification.json` | Non couverts (normal pour le manifeste lui-même) |
| Dump source | `backup/ctb_repo.sql` | **Non vérifiable**, à juste titre : il contient des données identifiantes et ne doit pas être transmis |

**PC-07 est partiellement résolu :** il l'est pour les référentiels, mais reste ouvert pour les quatre CSV principaux. Leurs volumes (911 / 158 / 277 / 1 749) sont confirmés par le cas d'usage, mais leurs empreintes restent des références **projet**.

## 3. Justification du classement

| Classement | Référentiels | Justification |
|---|---|---|
| **Directement utiles** | `types_poste`, `modes_benevolat`, `types_public`, `domaines` | Chacun est relié par code à une colonne des CSV principaux. Ils fournissent les libellés nécessaires aux **explications** destinées au conseiller et aux contrôles de validité des codes. |
| **Potentiellement utiles** | `mots_cles`, `annees_cotisation` | Information pertinente (disponibilités « après 18h », « week-end », bénéficiaires ; historique de cotisation), mais **aucune colonne** des CSV principaux n'y fait référence : la table de liaison n'a pas été exportée. Utilisables seulement si le métier fournit ces liaisons, après validation de la confidentialité. |
| **Hors périmètre** | `categorie_professionnelle`, `niveau_etude`, `situation_sociale`, `tranches_age`, `prescripteur` | Attributs **personnels** volontairement exclus de l'export pseudonymisé (minimisation). Certains sont sensibles (`situation_sociale` contient « Migrant »). **Ils ne doivent pas être réintroduits.** |

## 4. Relations avec les données principales et résultats des contrôles

Les contrôles portent sur chaque code, y compris dans les champs multivalués séparés par `|`.

| Colonne source | Référentiel | Codes distincts observés | Reconnus | Inconnus | Lignes concernées | Codes du référentiel non utilisés | Divergences de libellé |
|---|---|---:|---:|---|---:|---|---|
| `benevoles.types_souhaites` | `types_poste` | 20 | 20 | — | 0 | — | n.a. (pas de libellé source) |
| `postes.type_code` | `types_poste` | 19 | 19 | — | 0 | `017` | **0** (stricte) |
| `benevoles.modes_souhaites` | `modes_benevolat` | 15 | 15 | — | 0 | `016` | n.a. |
| `postes.mode_code` | `modes_benevolat` | 3 | 3 | — | 0 | `004`–`016` | **0** |
| `associations.domaine_code` | `domaines` | 20 | 20 | — | 0 | — | **0** |
| `postes.publics_codes` | `types_public` | 10 | 10 | — | 0 | — | n.a. |

**Résultat : 100 % des codes reconnus, aucune divergence de libellé.** Le double espace de `ACCUEIL-PERMANENCE  dans les associations` est identique dans le référentiel officiel : ce n'est pas une erreur d'export.

Colonnes des CSV principaux **sans référentiel** :

- `type_permis` et `type_permis_requis` ;
- `zone_residence` et `zone_siege` ;
- `taille_salaries` et `taille_benevoles` ;
- `capacite_postes` ;
- les colonnes 0/1, dont `statut_actuel`.

## 5. Valeurs ambiguës : ce que les référentiels résolvent

| Sujet | Avant (étape 02) | Après (02 bis) | Statut |
|---|---|---|---|
| Modes `004`–`015` | Codes inconnus des postes ; référentiel incertain | **Disponibilités pour des activités ponctuelles, en semaine ou le week-end** : collectes alimentaires (004/005), manifestations (006/007), courriers-téléphone (008/009), emballage cadeaux (010/011), quêtes (012/013), transport-accompagnement (014/015). Même référentiel que les postes, mais **aucun poste** ne les porte. | ✅ Sens résolu |
| Mode `001` | « Poste Permanent » | Description officielle : « **Missions récurrentes** ». | ✅ Fait documenté (éclaire PC-01 sans le résoudre) |
| Mode `016` | Absent des données | « Coopérateur » (« Actionnaire de la coopérative »). Non utilisé ; semble hors bénévolat. | ⚠️ À confirmer |
| Type `017` | Sans libellé | **COMPETENCES LINGUISTIQUES**. Souhaité par 7 bénévoles, aucun poste. | ✅ Résolu |
| Publics `001`–`010` | Sans libellé | Tous libellés (Tous Publics, Handicapés mentaux / physiques, Personnes hospitalisées, Enfants-Adolescents, Familles-Adultes, Personnes âgées, Personnes en détresse-isolées, Marginaux-Toxicos, Délinquants-Détenus). | ✅ Résolu |
| Public `005` | — | Libellé « Enfants-Adolescents », description « handicapé ». Restriction, ou description obsolète ? | ⚠️ À valider |
| Domaine `D20` | — | Description « COOPERATIVE ». | Information |
| Valeurs `0` (`type_permis`, tailles, statuts, expérience) | Sens inconnu | **Aucun référentiel** ne définit de code `0` ni ne couvre ces colonnes. | ❌ Non résolu (PC-11) |
| Catégories obsolètes | — | 2 modalités inactives (`mots_cles` 001, 002), dans un référentiel non relié aux données. **Tous les codes utilisés sont actifs.** | ✅ Sans impact |
| Double espace `ACCUEIL-PERMANENCE··dans les associations` | Anomalie mineure | Conforme au référentiel officiel. | ✅ Requalifié en information |

## 6. Anomalies identifiées dans les référentiels

1. **Code dupliqué** : `tranches_age` utilise le code `003` pour deux tranches (40–55 et 55–99). C'est un fait signalé par le manifeste et le README. Ce référentiel est hors périmètre.
2. **Espaces parasites** :
   - double espace dans `types_poste` `002` et `modes_benevolat` `008` (alors que `009` n'en a qu'un) ;
   - espace final dans `situation_sociale` `004` et dans une description de `tranches_age`.
3. **Formats de codes hétérogènes** dans `mots_cles` : `001`, `002` (inactifs, 3 chiffres), puis `01`–`16` (actifs, 2 chiffres).
4. **Écart de dates d'extraction** : référentiels au 17/12/2026, données au 9/10/2026. Les référentiels peuvent avoir évolué entre les deux dates. Aucune divergence n'est observée sur les codes utilisés.

## 7. Règles de validation envisagées pour Silver

| Id | Règle | Gravité en cas d'échec |
|---|---|---|
| RV-01 | Empreintes et nombres de lignes des référentiels conformes à `verification.json` | Bloquante |
| RV-02 | Unicité de `code` dans chaque référentiel utilisé (`types_poste`, `modes_benevolat`, `types_public`, `domaines`) | Bloquante |
| RV-03 | Chaque code de `postes.type_code`, `postes.mode_code`, `associations.domaine_code` existe dans son référentiel | Bloquante |
| RV-04 | Chaque code élémentaire de `types_souhaites`, `modes_souhaites`, `publics_codes` existe dans son référentiel | Majeure : ligne conservée et code marqué « inconnu » |
| RV-05 | `type_libelle`, `mode_libelle`, `domaine_libelle` identiques au libellé du référentiel (comparaison stricte, puis normalisée) | Majeure : divergence journalisée |
| RV-06 | Code utilisé marqué `is_active = 1` | Non bloquante : modalité obsolète signalée |
| RV-07 | Jointure **par `code`**, jamais par `id` | Règle de conception |
| RV-08 | Libellés d'affichage normalisés (espaces) dans une colonne **dérivée** ; libellé officiel conservé | Règle de conception |

## 8. Stratégie d'intégration proposée (non implémentée)

### Bronze

- Copier `datas/parametres_ctb/` **à l'octet près** dans une sous-arborescence Bronze dédiée (ex. `datas/bronze/<lot>/parametres_ctb/`), avec le `README.md` et le `verification.json`.
- Le manifeste d'ingestion Bronze du lot consigne :
  - pour les données : date d'export (9/10/2026), empreintes **projet** des 4 CSV ;
  - pour les référentiels : date d'extraction (17/12/2026), empreinte du `verification.json` et résultat de RV-01.
- L'ingestion s'arrête si RV-01 échoue (référentiel altéré).

### Silver

- Tables de référence `ref_type_poste`, `ref_mode_benevolat`, `ref_public`, `ref_domaine`, avec ces colonnes :
  - `code` (texte) ;
  - `libelle_officiel` ;
  - `libelle_affichage` (normalisé) ;
  - `description` ;
  - `est_actif` ;
  - `famille_mode` (pour les modes : `mode_de_poste` pour 001–003, `disponibilite_ponctuelle` pour 004–015, `autre_non_documente` pour 016). C'est une **classification descriptive** : elle ne vaut **pas** correspondance métier entre 004–015 et 001–003, qui reste **non validée** (PC-17).
- Tables de liaison `benevoles_types_souhaites`, `benevoles_modes_souhaites`, `postes_publics` (noms implémentés à l'étape 04), avec clé étrangère vers le référentiel (RV-03, RV-04).
- Les colonnes `*_libelle` des CSV principaux sont conservées pour la traçabilité. Le libellé de référence est celui du référentiel.
- Les référentiels « hors périmètre » ne sont **pas** chargés en Silver.

### Versionnement conjoint

- **Une version de données = un couple** (export des 4 CSV, extraction des référentiels), identifié par un **lot**. Les deux sources ont des dates différentes : les deux dates sont tracées.
- Le manifeste de lot (Bronze) contient :
  - les empreintes des 4 CSV ;
  - les empreintes des 11 référentiels ;
  - l'empreinte de `verification.json` ;
  - la version du code de transformation (commit Git) ;
  - la version de `uv.lock`.
- Chaque table Silver ou Gold, chaque expérience et chaque rapport référence **l'identifiant de lot**. Une nouvelle extraction de référentiels crée un **nouveau lot**, même si les données ne changent pas.
- Code, manifestes et documentation sont versionnés dans Git. Les données (CSV) restent hors Git ; un outil comme DVC avec stockage à accès restreint pourra être proposé ultérieurement (non installé, à valider).

## 9. Points restant à clarifier

| Id | Question |
|---|---|
| PC-07 | Obtenir un `verification.json` couvrant les **4 CSV principaux**. |
| PC-11 | Sens des `0` (`type_permis`, tailles, `experience_benevolat_declaree`) et de `statut_actuel` : aucun référentiel ne les couvre. |
| PC-15 | Public `005` « Enfants-Adolescents » : la description « handicapé » restreint-elle le public ? |
| PC-16 | Mode `016` « Coopérateur » : fait-il partie du bénévolat ? Peut-il apparaître dans de futurs exports ? |
| PC-17 | Les disponibilités `004`–`015` doivent-elles être rapprochées de certains types de mission (ex. transport-accompagnement) ? Si oui, selon quelle table validée par le métier ? |
| PC-18 | La table de liaison des **mots clés** (associations ou postes) peut-elle être exportée sans risque pour la confidentialité ? |
| PC-19 | Les référentiels (17/12/2026) sont-ils identiques à ceux en vigueur au 9/10/2026 et pendant 2022–2026 ? |
