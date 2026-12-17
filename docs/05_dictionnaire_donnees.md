# 05 — Dictionnaire des données sources

**Source :** les quatre CSV de `datas/` (instantané du 9 octobre 2026). Toutes les valeurs ont été mesurées dans `notebooks/01_analyse_exploratoire.ipynb`.
**Version :** étape 02 bis — décembre 2026. Les libellés proviennent des référentiels officiels de `datas/parametres_ctb/` (voir `08_referentiels_metier.md`).

## Conventions

| Colonne du dictionnaire | Signification |
|---|---|
| **Type source** | Type physique dans le CSV. Toutes les colonnes sont lues en texte (`dtype=str`, `na_filter=False`). Entre parenthèses : le type que pandas **inférerait par défaut**, ce qu'il faut éviter pour les codes. |
| **Type métier envisagé** | Type cible à appliquer en Silver, **non encore appliqué**. |
| **Statut** | ✅ *confirmé* : le rôle de la colonne est décrit dans les documents fournis. ⚠️ *à valider* : le sens des **valeurs** (sens du 0/1, codes sans libellé, sentinelles) n'est pas documenté. |
| **Valeurs observées** | Modalités ou plage, avec effectifs. |

Aucune cellule vide ni chaîne sentinelle (`NA`, `null`, `-`, `?`) n'a été trouvée dans les quatre fichiers. Des **manquants implicites** sont cependant possibles (signalés ⚠️).

---

## 1. `benevoles.csv`

**Grain :** une ligne = une fiche bénévole au 9 octobre 2026. **Dimensions :** 911 × 9. **Clé primaire :** `benevole_id`.

| Colonne | Type source | Type métier envisagé | Signification | Statut | Valeurs observées |
|---|---|---|---|---|---|
| `benevole_id` | texte | identifiant (texte) | Identifiant pseudonymisé aléatoire, stable **dans cette édition** uniquement | ✅ | 911 distincts, format `B_` + 32 hexa |
| `annee_accueil` | texte (`int64`) | année (entier) | Année d'accueil au CTB | ✅ | 2022 : 149 · 2023 : 207 · 2024 : 223 · 2025 : 195 · 2026 : 137 (année partielle) |
| `types_souhaites` | texte (`str`) | **ensemble** de codes texte à 3 chiffres | Types de mission souhaités, séparés par `\|` (référentiel `types_poste`) | ✅ | 20 codes `001`–`020`, tous reconnus ; 201 combinaisons, 1 à 9 codes par fiche. `017` = COMPETENCES LINGUISTIQUES (aucun poste). Rares : `012` (6), `017` (7), `018` (11), `019` (13) |
| `modes_souhaites` | texte | **ensemble** de codes texte à 3 chiffres | Modes de bénévolat souhaités, séparés par `\|` (référentiel `modes_benevolat`) | ✅ | 15 codes `001`–`015`, tous reconnus. `001` « Poste Permanent » cité par 896 fiches (98 %). `004`–`015` = **disponibilités pour des activités ponctuelles** en semaine / week-end (collectes, manifestations, courriers-téléphone, emballage cadeaux, quêtes, transport-accompagnement) ; **aucun poste** ne porte ces modes |
| `permis_conduire` | texte (`int64`) | booléen | Permis de conduire déclaré (1 = oui supposé) | ⚠️ | 0 : 596 · 1 : 315 |
| `type_permis` | texte (`int64`) | catégorie codée (texte) | Type de permis | ⚠️ codes non documentés | 0 : 885 · 1 : 23 · 2 : 3. 291 titulaires d'un permis ont `0` : le `0` n'est pas « sans permis » |
| `vehicule_personnel` | texte (`int64`) | booléen | Véhicule personnel déclaré | ⚠️ | 0 : 737 · 1 : 174 |
| `experience_benevolat_declaree` | texte (`int64`) | booléen | Expérience de bénévolat déclarée | ⚠️ sens du 0 (non / non renseigné) | 0 : 899 · 1 : 12 |
| `zone_residence` | texte | catégorie | Zone très grossière | ✅ | `31` : 324 · `inconnue_ou_hors31` : 587 (64 %). ⚠️ mélange manquants et hors département |

**Colonnes dérivées en Silver (créées à l'étape 04, doc 11) :** `autorisation_conduire_supposee` = `oui_permis_declare` si `permis_conduire = 1`, `oui_supposee_vehicule_declare` si `permis_conduire = 0` et `vehicule_personnel = 1` (règle RM-04, 16 fiches), sinon `non_etablie` ; `regle_rm04_appliquee` signale les 16 fiches. Les colonnes d'origine sont conservées. Il s'agit d'une supposition métier, pas d'une vérification juridique.

---

## 2. `associations.csv`

**Grain :** une ligne = une association partenaire. **Dimensions :** 158 × 9. **Clé primaire :** `association_id`.

| Colonne | Type source | Type métier envisagé | Signification | Statut | Valeurs observées |
|---|---|---|---|---|---|
| `association_id` | texte | identifiant (texte) | Identifiant pseudonymisé | ✅ | 158 distincts, format `A_` + 32 hexa |
| `association_alias` | texte | texte fictif (affichage) | Alias fictif | ✅ | `Association ` + 8 premiers hexa de l'id : **redondant**, sans valeur prédictive |
| `domaine_code` | texte | catégorie codée | Domaine d'activité (référentiel `domaines`) | ✅ | 20 codes `D01`–`D20`, tous reconnus, bijection avec le libellé. Rares (≤ 5) : D01, D04, D05, D14, D16, D17, D20 |
| `domaine_libelle` | texte | catégorie | Libellé contrôlé du domaine | ✅ identique au référentiel · ⚠️ `ASSOCIATION PARTENAIRE` (D19) ne décrit pas une activité | de CULTURE / SOCIAL (15) à 2 associations |
| `taille_salaries` | texte | ordinal (`0` < `1-9` < `10-49` < `50+`) | Effectif salarié en classes | ✅ · ⚠️ sens du `0` | 0 : 86 · 1-9 : 49 · 10-49 : 14 · 50+ : 9 |
| `taille_benevoles` | texte | ordinal | Effectif bénévole en classes | ✅ · ⚠️ sens du `0` | 0 : 27 · 1-9 : 23 · 10-49 : 69 · 50+ : 39 |
| `cotisation_benevole_demandee` | texte (`int64`) | booléen | Cotisation demandée au bénévole | ⚠️ | 0 : 83 · 1 : 75 |
| `zone_siege` | texte | catégorie | Zone très grossière du siège | ✅ | `31` : 142 · `inconnue_ou_hors31` : 16 |
| `statut_actuel` | texte (`int64`) | catégorie (0/1) | État **au 9/10/2026**, pas historique | ✅ rôle · ⚠️ sens du 0/1 | 0 : 83 · 1 : 75 |

---

## 3. `postes.csv`

**Grain :** une ligne = un poste (mission) proposé par une association. **Dimensions :** 277 × 16. **Clé primaire :** `poste_id`. **Clé étrangère :** `association_id`.

| Colonne | Type source | Type métier envisagé | Signification | Statut | Valeurs observées |
|---|---|---|---|---|---|
| `poste_id` | texte | identifiant | Identifiant pseudonymisé | ✅ | 277 distincts, format `P_` + 32 hexa |
| `association_id` | texte | identifiant (FK) | Association propriétaire | ✅ | 102 associations distinctes |
| `type_code` | texte (`int64` ⚠️ perte des zéros) | catégorie codée | Type de mission (référentiel `types_poste`) | ✅ | 19 codes, tous reconnus (`017` du référentiel non utilisé). Rares (≤ 4) : 008, 012, 013, 016, 019, 020 |
| `type_libelle` | texte | catégorie | Libellé du type | ✅ identique au référentiel | Bijection avec le code. Le **double espace** de `ACCUEIL-PERMANENCE··dans les associations` (40 postes) est **conforme au référentiel officiel** |
| `mode_code` | texte (`int64`) | catégorie codée | Mode de bénévolat (référentiel `modes_benevolat`) | ✅ | `001` : 247 · `002` : 15 · `003` : 15 ; codes `004`–`016` jamais portés par un poste |
| `mode_libelle` | texte | catégorie | Libellé du mode | ✅ identique au référentiel | `001` Poste Permanent (description officielle : « Missions récurrentes ») · `002` Poste Mission · `003` Poste Ponctuel |
| `publics_codes` | texte | **ensemble** de codes texte | Publics concernés, séparés par `\|` (référentiel `types_public`) | ✅ · ⚠️ description de `005` | 10 codes, tous reconnus ; 34 combinaisons, 53 postes multi-publics. `001` Tous Publics : 154 · `005` Enfants-Adolescents : 55 · `006` Familles-Adultes : 45 · `008` Personnes en détresse-Isolées : 32 · `003` Handicapés Physiques : 30 · `007` Personnes Agées : 24 · `002` Handicapés mentaux : 8 · `004` Personnes Hospitalisées : 3 · `010` Délinquants-Détenus : 3 · `009` Marginaux-Toxicos : 1 |
| `contact_public` | texte (`int64`) | booléen | Contact avec le public | ⚠️ | 0 : 72 · 1 : 205 |
| `competence_pro_souhaitee` | texte (`int64`) | booléen | Compétence professionnelle souhaitée | ⚠️ | 0 : 189 · 1 : 88 |
| `permis_requis` | texte (`int64`) | booléen | Permis requis | ⚠️ | 0 : 252 · 1 : 25 |
| `type_permis_requis` | texte (`int64`) | catégorie codée | Type de permis requis | ⚠️ | **constant** : 0 (277) |
| `vehicule_requis` | texte (`int64`) | booléen | Véhicule requis | ⚠️ | 0 : 260 · 1 : 17 (dont 7 sans permis requis) |
| `formation_assuree` | texte (`int64`) | booléen | Formation assurée | ⚠️ | 0 : 167 · 1 : 110 |
| `frais_rembourses` | texte (`int64`) | booléen | Frais remboursés | ⚠️ | 0 : 249 · 1 : 28 |
| `capacite_postes` | texte | ordinal | Capacité en classes | ✅ | **quasi constant** : 1-9 (276) · 10-49 (1) |
| `statut_actuel` | texte (`int64`) | catégorie (0/1) | État **au 9/10/2026**, pas historique | ✅ rôle · ⚠️ sens | 0 : 126 · 1 : 151 |

**Absence de dates :** aucune date de début, de fin ou de création. Le champ `dateCreation` cité par les consignes n'a pas été exporté.

---

## 4. `orientations.csv`

**Grain :** une ligne = un événement d'orientation d'un bénévole vers un poste. **Dimensions :** 1 749 × 5. **Clé primaire :** `orientation_id`. **Clés étrangères :** `benevole_id`, `poste_id`, `association_id`.

| Colonne | Type source | Type métier envisagé | Signification | Statut | Valeurs observées |
|---|---|---|---|---|---|
| `orientation_id` | texte | identifiant | Identifiant pseudonymisé | ✅ | 1 749 distincts, format `O_` + 32 hexa |
| `benevole_id` | texte | identifiant (FK) | Bénévole orienté | ✅ | 874 distincts |
| `poste_id` | texte | identifiant (FK) | Poste concerné | ✅ | 212 distincts |
| `association_id` | texte | identifiant (FK, redondant) | Association du poste ; doit concorder | ✅ | 86 distinctes ; concordance 100 % avec le poste |
| `annee_orientation` | texte (`int64`) | année (entier) | Année de l'orientation (pas d'horodatage) | ✅ | 2022 : 252 · 2023 : 385 · 2024 : 430 · 2025 : 420 · 2026 : 262 (partielle) |

**Sens d'une orientation (RM-06, RM-07) :** proposition du conseiller acceptée par le bénévole. Ce n'est **ni** un début de mission, **ni** un placement réalisé.

---

## 5. Variables à ne pas utiliser comme prédicteurs (constat descriptif)

| Colonne | Raison |
|---|---|
| Tous les `*_id`, `association_alias` | Identifiants aléatoires ou dérivés, renouvelés à chaque export. |
| `statut_actuel` (associations, postes) | État au jour du dump : **fuite temporelle** pour une décision passée. |
| `type_permis_requis` | Constante. |
| `capacite_postes` | Quasi constante (1 seule valeur différente). |
| `poste_id` de l'orientation | Correspond au choix lui-même (consignes §3). |
| `types_souhaites` | **À instruire** : circularité possible avec les orientations (voir rapport qualité §5). Ne pas l'exclure, mais tester les modèles avec et sans cette variable. |

---

## 6. Correspondance avec les référentiels (étape 02 bis)

| Colonne | Référentiel | Clé de jointure | Couverture |
|---|---|---|---|
| `benevoles.types_souhaites` (multivalué) | `types_poste.csv` | `code` | 20 / 20 codes |
| `postes.type_code` | `types_poste.csv` | `code` | 19 / 19 codes |
| `benevoles.modes_souhaites` (multivalué) | `modes_benevolat.csv` | `code` | 15 / 15 codes |
| `postes.mode_code` | `modes_benevolat.csv` | `code` | 3 / 3 codes |
| `associations.domaine_code` | `domaines.csv` | `code` | 20 / 20 codes |
| `postes.publics_codes` (multivalué) | `types_public.csv` | `code` | 10 / 10 codes |
| `type_permis`, `type_permis_requis`, tailles, zones, `capacite_postes`, colonnes 0/1 | **aucun** | — | sens des valeurs non documenté (PC-11) |

La jointure se fait **toujours par `code`**, jamais par `id` (les `id` ne suivent pas l'ordre des codes).
