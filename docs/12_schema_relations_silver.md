# 12 — Schéma relationnel Silver

**Lot de référence :** `silver_b8daafb5ca4e61e2` (issu de `lot_b326805bebd8d8fd`). **Schémas :** version `1.0.0`.
**Voir aussi :** `docs/07_schema_relations.md` (relations observées dans les sources), `docs/11_dictionnaire_silver.md` (colonnes).

## 1. Diagramme entité-relation

Les attributs sont limités aux clés et aux colonnes structurantes ; le détail est dans le doc 11.

```mermaid
erDiagram
    ref_types_poste {
        string code PK
        string libelle_officiel
        string libelle_affichage
        boolean est_actif
    }
    ref_modes_benevolat {
        string code PK
        string libelle_officiel
        string famille_mode
        boolean est_actif
    }
    ref_domaines {
        string code PK
        string libelle_officiel
        boolean est_actif
    }
    ref_types_public {
        string code PK
        string libelle_officiel
        string description
        boolean est_actif
    }
    benevoles {
        string benevole_id PK
        Int64 annee_accueil
        string types_souhaites "ensemble d'origine"
        string modes_souhaites "ensemble d'origine"
        string autorisation_conduire_supposee "RM-04"
    }
    associations {
        string association_id PK
        string domaine_code FK
        string statut_au_dump
    }
    postes {
        string poste_id PK
        string association_id FK
        string type_code FK
        string mode_code FK
        string publics_codes "ensemble d'origine"
        string groupe_caracteristiques_identiques
    }
    orientations {
        string orientation_id PK
        string benevole_id FK
        string poste_id FK
        string association_id FK
        Int64 annee_orientation
    }
    benevoles_types_souhaites {
        string benevole_id PK, FK
        string type_code PK, FK
        boolean code_reconnu
    }
    benevoles_modes_souhaites {
        string benevole_id PK, FK
        string mode_code PK, FK
        boolean code_reconnu
    }
    postes_publics {
        string poste_id PK, FK
        string public_code PK, FK
        boolean code_reconnu
    }

    associations ||--o{ postes : "propose"
    ref_domaines ||--o{ associations : "domaine_code"
    ref_types_poste ||--o{ postes : "type_code"
    ref_modes_benevolat ||--o{ postes : "mode_code"
    benevoles ||--o{ orientations : "est orienté"
    postes ||--o{ orientations : "fait l'objet de"
    associations ||--o{ orientations : "association_id (redondante, RM-14)"
    benevoles ||--o{ benevoles_types_souhaites : "souhaite"
    ref_types_poste |o--o{ benevoles_types_souhaites : "type_code (si reconnu)"
    benevoles ||--o{ benevoles_modes_souhaites : "souhaite"
    ref_modes_benevolat |o--o{ benevoles_modes_souhaites : "mode_code (si reconnu)"
    postes ||--o{ postes_publics : "s'adresse à"
    ref_types_public |o--o{ postes_publics : "public_code (si reconnu)"
```

## 2. Clés et cardinalités

| Relation | Clé | Cardinalité | Contrôle | Gravité | Résultat (lot de référence) |
|---|---|---|---|---|---|
| `postes.association_id` → `associations` | `association_id` | n : 1 | `SIL-FK` | bloquant | 0 orphelin |
| `associations.domaine_code` → `ref_domaines` | `code` | n : 1 | `SIL-FK` (RV-03) | bloquant | 0 orphelin |
| `postes.type_code` → `ref_types_poste` | `code` | n : 1 | `SIL-FK` (RV-03) | bloquant | 0 orphelin |
| `postes.mode_code` → `ref_modes_benevolat` | `code` | n : 1 | `SIL-FK` (RV-03) | bloquant | 0 orphelin |
| `orientations.benevole_id` → `benevoles` | `benevole_id` | n : 1 | `SIL-FK` | bloquant | 0 orphelin |
| `orientations.poste_id` → `postes` | `poste_id` | n : 1 | `SIL-FK` | bloquant | 0 orphelin |
| `orientations.association_id` → `associations` | `association_id` | n : 1 | `SIL-FK` + `RM-14` (concordance avec l'association du poste) | bloquant | 0 orphelin, 0 discordance |
| liaisons → entité | `benevole_id` / `poste_id` | n : 1 | `SIL-FK` | bloquant | 0 orphelin |
| liaisons → référentiel | `code` | n : 0..1 | `RV-04` | **majeur** : un code inconnu est conservé avec `code_reconnu = false` | 0 code inconnu |

Toutes les clés primaires sont uniques (`SIL-PK`, bloquant ; RV-02 pour les référentiels). Les liaisons ont une **clé composite** `(entité, code)` : un code répété dans le même champ produit une seule ligne, avec `occurrences_source > 1` (aucun cas dans le lot de référence).

## 3. Règles de jointure

- **Par `code`, jamais par `id`** (RV-07, SE-10) : l'`id` d'un référentiel est conservé dans `id_source` pour la traçabilité seulement. Exemple de piège : `types_poste` id 9 ↔ code `010`.
- **Codes en texte** dans toutes les tables : `"007"` et `"7"` ne joignent pas, ce qui est voulu.
- **Aucune correspondance** entre les modes `004`–`015` (disponibilités ponctuelles, présents dans `benevoles_modes_souhaites`) et les modes `001`–`003` des postes (HT-10, PC-17). Une jointure `benevoles_modes_souhaites` ⨝ `postes` sur `mode_code` ne dit donc rien d'une incompatibilité.
- `orientations.association_id` est **redondant** avec `postes.association_id` : la concordance est contrôlée (RM-14) mais la colonne n'est pas supprimée.

## 4. Reconstruction des ensembles

Chaque champ multivalué d'origine reste dans sa table (`types_souhaites`, `modes_souhaites`, `publics_codes`). Le contrôle `SIL-LIAISON-RECONSTRUCTION` vérifie, pour chaque entité, que l'**ensemble** des codes de la liaison est égal à l'ensemble des codes non vides du champ d'origine. L'ordre d'origine est restituable par `rang_source`, et les doublons internes par `occurrences_source`.

```text
benevoles.types_souhaites = "001|007"   ⇄   benevoles_types_souhaites : (B, 001, rang 1), (B, 007, rang 2)
```

## 5. Ce que le schéma ne représente pas

- Pas de table de **couples** bénévole × poste ni de **label** : c'est le périmètre de Gold.
- Pas d'historique : une fiche bénévole, une association ou un poste décrit l'état **au 9/10/2026** ; seules les orientations sont datées (par année).
