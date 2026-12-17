# 07 — Schéma des relations

**Version :** étape 02 bis — décembre 2026. Cardinalités **mesurées** dans `notebooks/01_analyse_exploratoire.ipynb`.

## 1. Diagramme

```mermaid
erDiagram
    ASSOCIATIONS ||--o{ POSTES : "propose (0..17 postes)"
    BENEVOLES ||--o{ ORIENTATIONS : "reçoit (0..7)"
    POSTES ||--o{ ORIENTATIONS : "concerne (0..88)"
    ASSOCIATIONS ||--o{ ORIENTATIONS : "association_id redondant (0..252)"

    BENEVOLES {
        string benevole_id PK
        int annee_accueil
        string types_souhaites "ensemble de codes |"
        string modes_souhaites "ensemble de codes |"
        string permis_conduire
        string type_permis
        string vehicule_personnel
        string experience_benevolat_declaree
        string zone_residence
    }
    ASSOCIATIONS {
        string association_id PK
        string association_alias
        string domaine_code
        string domaine_libelle
        string taille_salaries
        string taille_benevoles
        string cotisation_benevole_demandee
        string zone_siege
        string statut_actuel "état au 9/10/2026"
    }
    POSTES {
        string poste_id PK
        string association_id FK
        string type_code
        string type_libelle
        string mode_code
        string mode_libelle
        string publics_codes "ensemble de codes |"
        string permis_requis
        string vehicule_requis
        string capacite_postes
        string statut_actuel "état au 9/10/2026"
    }
    ORIENTATIONS {
        string orientation_id PK
        string benevole_id FK
        string poste_id FK
        string association_id FK "doit égaler postes.association_id"
        int annee_orientation
    }
```

Les colonnes secondaires de `POSTES` (`contact_public`, `competence_pro_souhaitee`, `type_permis_requis`, `formation_assuree`, `frais_rembourses`) sont omises du diagramme par lisibilité ; elles figurent dans `05_dictionnaire_donnees.md`.

## 1 bis. Référentiels métier (étape 02 bis)

Les quatre référentiels utiles sont reliés aux données **par le code**. Pour les champs multivalués (`|`), la relation passe, en Silver, par une table de liaison (un code par ligne).

```mermaid
erDiagram
    REF_DOMAINES ||--o{ ASSOCIATIONS : "domaine_code"
    REF_TYPES_POSTE ||--o{ POSTES : "type_code"
    REF_MODES_BENEVOLAT ||--o{ POSTES : "mode_code (001-003 utilisés)"
    REF_TYPES_PUBLIC ||--o{ POSTE_PUBLIC : "public_code"
    POSTES ||--o{ POSTE_PUBLIC : "publics_codes éclaté"
    REF_TYPES_POSTE ||--o{ BENEVOLE_TYPE_SOUHAITE : "type_code"
    BENEVOLES ||--o{ BENEVOLE_TYPE_SOUHAITE : "types_souhaites éclaté"
    REF_MODES_BENEVOLAT ||--o{ BENEVOLE_MODE_SOUHAITE : "mode_code"
    BENEVOLES ||--o{ BENEVOLE_MODE_SOUHAITE : "modes_souhaites éclaté"

    REF_TYPES_POSTE {
        string code PK "001-020"
        string libelle
        string description
        string is_active
    }
    REF_MODES_BENEVOLAT {
        string code PK "001-016"
        string libelle
        string description
        string is_active
    }
    REF_TYPES_PUBLIC {
        string code PK "001-010"
        string libelle
        string description
        string is_active
    }
    REF_DOMAINES {
        string code PK "D01-D20"
        string libelle
        string description
        string is_active
    }
```

Les tables `POSTE_PUBLIC`, `BENEVOLE_TYPE_SOUHAITE` et `BENEVOLE_MODE_SOUHAITE` sont des tables de liaison **prévues en Silver**. Elles n'existent pas encore.

| Relation | Cardinalité | Couverture mesurée |
|---|---|---|
| `domaines.code` → `associations.domaine_code` | 1 — 0..n | 20 / 20 codes utilisés |
| `types_poste.code` → `postes.type_code` | 1 — 0..n | 19 / 20 (`017` sans poste) |
| `modes_benevolat.code` → `postes.mode_code` | 1 — 0..n | 3 / 16 (`004`–`016` sans poste) |
| `types_public.code` → `postes.publics_codes` (multivalué) | n — n | 10 / 10 |
| `types_poste.code` → `benevoles.types_souhaites` (multivalué) | n — n | 20 / 20 |
| `modes_benevolat.code` → `benevoles.modes_souhaites` (multivalué) | n — n | 15 / 16 (`016` inutilisé) |

**Aucun code orphelin** dans les six relations. La clé des référentiels est `code`, et non `id`. Les cinq référentiels hors périmètre (attributs personnels) ne sont reliés à aucune table du jeu pédagogique.

## 2. Clés

| Table | Clé primaire | Unicité | Clés étrangères |
|---|---|:---:|---|
| `benevoles` | `benevole_id` | ✅ 911 / 911 | — |
| `associations` | `association_id` | ✅ 158 / 158 | — |
| `postes` | `poste_id` | ✅ 277 / 277 | `association_id → associations` |
| `orientations` | `orientation_id` | ✅ 1 749 / 1 749 | `benevole_id → benevoles`, `poste_id → postes`, `association_id → associations` |

## 3. Cardinalités mesurées

| Relation | Cardinalité théorique | Mesure | Orphelins |
|---|---|---|:---:|
| associations → postes | 1 — 0..n | 102 associations ont ≥ 1 poste (1 à 17), **56 n'en ont aucun** | 0 |
| bénévoles → orientations | 1 — 0..n | 874 bénévoles orientés (1 à 7 orientations), **37 sans orientation** | 0 |
| postes → orientations | 1 — 0..n | 212 postes orientés (1 à 88), **65 sans orientation** | 0 |
| associations → orientations | 1 — 0..n | 86 associations orientées (1 à 252), **72 sans orientation** | 0 |
| bénévoles ↔ associations (via orientations) | n — n | 1 705 couples distincts ; 41 couples avec 2 ou 3 orientations (postes différents, même année) | — |

## 4. Chemin de jointure de référence

```text
orientations.poste_id ──► postes.poste_id ──► postes.association_id ──► associations.association_id
       │
       └── orientations.benevole_id ──► benevoles.benevole_id
```

- La colonne `orientations.association_id` est **redondante** : elle concorde à **100 %** (1 749 / 1 749) avec `postes.association_id`. La jointure de référence passe **par le poste** (cas d'usage §6). La concordance doit rester un **contrôle bloquant** à chaque ingestion.
- Les identifiants sont aléatoires et **valables pour cette édition uniquement** : un nouvel export les renouvelle. Aucune jointure n'est possible entre éditions.

## 5. Relations absentes (à connaître)

- **Référentiels livrés séparément** (étape 02 bis) : les libellés sont dénormalisés dans `postes` et `associations`, et les référentiels officiels sont dans `datas/parametres_ctb/`. Le lien se fait par le code et est vérifié à 100 %. Il n'existe pas de table de liaison pour les **mots clés**, ni de colonne de **public souhaité** côté bénévole.
- **Pas de table d'historique** : ni disponibilité des postes dans le temps, ni propositions écartées, ni suivi de placement.
- **Pas de lieu de mission** distinct du siège : seule la zone grossière du siège est disponible.
