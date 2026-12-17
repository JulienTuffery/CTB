# CTB — Aide à la présélection d'associations pour les conseillers

Projet de TP réalisé dans le cadre d'une formation certifiante en intelligence artificielle.

## 1. Contexte métier

Le **Centre Toulousain du Bénévolat (CTB)** met en relation des personnes souhaitant s'engager bénévolement avec des associations partenaires qui proposent des missions (postes). Un conseiller accueille le candidat, renseigne sa fiche et ses souhaits, examine les missions disponibles puis enregistre des **orientations** vers des associations.

Une orientation est une proposition du conseiller acceptée par le bénévole. Elle **ne prouve pas** qu'une mission a commencé. Le jeu de données ne conserve ni les propositions écartées, ni les placements réalisés.

## 2. Objectif du projet

Concevoir une solution de recommandation qui présente au conseiller, pour une fiche bénévole prête, une **liste courte de 3 à 5 associations distinctes**, chacune accompagnée :

- d'une **mission** pertinente ;
- d'une **explication** compréhensible et vérifiable (souhaits satisfaits, contraintes compatibles, informations incertaines signalées).

Le modèle **assiste** la présélection : le conseiller garde la décision (accepter, retirer, ajouter). Une suggestion n'est jamais une orientation confirmée. Le score produit n'est **pas** une « chance de placement ».

Le livrable principal du TP est une **feuille de route ML** allant de l'ingestion des données jusqu'au choix argumenté d'une première méthode de classement et de ses métriques (voir `datas/02_Consignes_feuille_de_route_ML.md`).

## 3. Sources de données

Instantané de la base métier du **9 octobre 2026**, pseudonymisé et minimisé. Fichiers dans `datas/` (non versionnés dans Git) :

| Fichier | Lignes attendues | Clé | Contenu |
|---|---:|---|---|
| `benevoles.csv` | 911 | `benevole_id` | Année d'accueil, souhaits de types et de modes (séparés par `\|`), permis, véhicule, expérience déclarée, zone de résidence. |
| `associations.csv` | 158 | `association_id` | Alias fictif, domaine, tailles par classes, cotisation, zone du siège, statut actuel. |
| `postes.csv` | 277 | `poste_id`, `association_id` | Type, mode, publics, contraintes (permis, véhicule, compétence), formation, frais, capacité, statut actuel. |
| `orientations.csv` | 1 749 | `orientation_id` | Lien bénévole → poste → association, année de l'orientation. |

Jointure clé : `orientations.poste_id → postes.poste_id → associations.association_id`.

**Référentiels métier** (`datas/parametres_ctb/`, extraction du 17 décembre 2026, non versionnés) :

- 11 CSV de modalités, accompagnés d'un `README.md` et d'un manifeste `verification.json` ;
- 4 sont utilisés par le projet : `types_poste`, `modes_benevolat`, `types_public`, `domaines` ;
- 5 sont hors périmètre, car ce sont des attributs personnels exclus de l'export ;
- le détail figure dans [`docs/08_referentiels_metier.md`](docs/08_referentiels_metier.md).

Documents de référence : `datas/01_CTB_cas_usage.md` (cas d'usage) et `datas/02_Consignes_feuille_de_route_ML.md` (consignes du formateur, **référence principale**).

> Ces deux documents du formateur ne sont **pas versionnés**, faute d'autorisation explicite de partage. Ils sont transmis avec les données (voir section 8).

> ⚠️ **Confidentialité** : les données sont **pseudonymisées, pas anonymes**. Elles ne doivent pas être publiées, partagées hors du cadre de la formation ni versionnées dans Git.

## 4. Principales limites scientifiques

- **Pas de négatifs fiables** : une association non orientée n'est ni un échec ni une incompatibilité ; elle est « non observée ».
- **Pas de vérité terrain sur le placement** : on apprend à retrouver des choix de conseillers, pas des réussites de missions.
- **Disponibilité historique inconnue** : `statut_actuel` décrit l'état au jour du dump, pas l'état lors des orientations 2022–2026 ; le catalogue des postes candidats à chaque époque n'est pas reconstituable.
- **Granularité temporelle à l'année** : découpage temporel possible mais grossier.
- **Géographie très grossière** : zone `31` / `inconnue_ou_hors31` uniquement, pas de distance.
- **Textes libres exclus** : pas d'adéquation sémantique fine mesurable.
- **Concentration historique** des orientations sur une partie des partenaires : risque de recommander toujours les mêmes associations.
- **Pas de retour des conseillers** ni de questionnaire de satisfaction à ce jour : l'évaluation hors ligne est partielle.

Les règles métier validées, hypothèses et points ouverts sont détaillés dans [`docs/04_regles_metier.md`](docs/04_regles_metier.md).

## 5. Architecture du projet

```text
CTB/
├── datas/                 # Données (non versionnées)
│   ├── *.csv, *.md        # Sources originales — NE JAMAIS MODIFIER
│   ├── parametres_ctb/    # Référentiels métier + verification.json — NE JAMAIS MODIFIER
│   ├── bronze/            # Lots d'ingestion lot_<id>/ : copie fidèle, manifest.json, ingestion_report.json
│   ├── silver/            # Lots silver_<id>/ : tables/, referentiels/, liaisons/, manifest.json, quality_report.json
│   └── gold/              # Exemples canoniques « décision × association candidate »
├── docs/                  # Documentation métier et technique
├── notebooks/             # Exploration et restitution (Jupyter)
├── src/ctb/               # Code Python réutilisable (integrite.py, bronze/, silver/)
├── scripts/               # Points d'entrée en ligne de commande (ingerer_bronze.py, construire_silver.py)
├── tests/                 # Tests pytest
├── reports/               # Rapports et figures générés (non versionnés)
├── models/                # Modèles entraînés (non versionnés)
├── pyproject.toml         # Configuration du projet et dépendances (uv)
├── uv.lock                # Versions exactes verrouillées
├── .python-version        # Version de Python (3.13)
├── CLAUDE.md              # Règles de travail du projet
└── README.md
```

## 6. Étapes prévues du TP

| Étape | Contenu | Statut |
|---|---|---|
| 01 | Initialisation du projet, environnement, documentation métier | ✅ réalisée |
| 02 | Compréhension des données (EDA) : `notebooks/01_analyse_exploratoire.ipynb`, `docs/05` à `07` | ✅ réalisée |
| 02 bis | Intégration des référentiels métier : section 4 du notebook, `docs/08_referentiels_metier.md` | ✅ réalisée |
| 03 | Ingestion **Bronze** : `src/ctb/bronze/`, `notebooks/02_ingestion_bronze.ipynb`, `docs/09_ingestion_bronze.md` (provenance validée et règles d'entrée de Silver : §7 bis et §11) | ✅ réalisée et validée |
| 04 | Normalisation **Silver** : `src/ctb/silver/`, `notebooks/03_normalisation_silver.ipynb`, `docs/10` à `12` (typage explicite, référentiels, tables de liaison, anomalies signalées sans suppression ; reproductibilité et règles d'entrée de Gold : doc 10 §16 et §15) | ✅ réalisée et validée (fusion dans `main` en attente) |
| 05 | Construction **Gold** : candidats, labels (positifs / non étiquetés), dictionnaire, risques de fuite | à faire |
| 06 | Variables : correspondances bénévole–mission, encodages, pipeline reproductible | à faire |
| 07 | Référence métier puis baseline ML (régression logistique), challengers éventuels | à faire |
| 08 | Métriques : Recall@k, Precision@k observée, NDCG@5, couverture, concentration | à faire |
| 09 | Feuille de route finale, explicabilité, revue par les conseillers, mise en service progressive | à faire |

Chaque étape est validée avant de passer à la suivante.

### Ingestion Bronze (étape 03)

```bash
uv run python scripts/ingerer_bronze.py            # crée le lot, ou constate qu'il existe déjà (idempotent)
uv run python scripts/ingerer_bronze.py --strict   # un écart majeur (volume, schéma, empreinte projet) rejette le lot
```

Le lot est écrit dans `datas/bronze/lot_<identifiant>/`. Son identifiant dépend **uniquement du contenu** des 19 sources : relancer la commande sur les mêmes fichiers ne crée pas de nouveau lot. Les règles, les contrôles et le format du manifeste sont décrits dans [`docs/09_ingestion_bronze.md`](docs/09_ingestion_bronze.md).

### Normalisation Silver (étape 04)

```bash
uv run python scripts/construire_silver.py --lot-bronze lot_b326805bebd8d8fd            # crée le lot Silver, ou constate qu'il existe (idempotent)
uv run python scripts/construire_silver.py --lot-bronze lot_b326805bebd8d8fd --strict   # un contrôle majeur en échec rejette le lot
```

Silver lit **uniquement** le lot Bronze indiqué (jamais `datas/*.csv`), après avoir vérifié son manifeste, son statut et ses empreintes. Le lot est écrit dans `datas/silver/silver_<identifiant>/` ; son identifiant dépend du lot Bronze, de la version des transformations, de la version des schémas et de la configuration des règles. Un lot Bronze `VALIDE_AVEC_RESERVES` n'est accepté qu'avec une fiche `docs/validations/<lot>.md` portant une unique ligne « Décision : accepté » et ne citant que ce lot. Voir [`docs/10_normalisation_silver.md`](docs/10_normalisation_silver.md), [`docs/11_dictionnaire_silver.md`](docs/11_dictionnaire_silver.md) et [`docs/12_schema_relations_silver.md`](docs/12_schema_relations_silver.md).

## 7. Utilisation de l'environnement Python

Prérequis : [uv](https://docs.astral.sh/uv/) installé. Python 3.13 est fixé par `.python-version` (uv le télécharge si besoin).

```bash
# Créer / synchroniser l'environnement à l'identique du uv.lock
uv sync

# Lancer les tests
uv run pytest

# Lancer JupyterLab
uv run jupyter lab

# Exécuter un script ou une commande Python dans l'environnement
uv run python -c "import pandas; print(pandas.__version__)"

# Ajouter une dépendance (après validation)
uv add <paquet>            # dépendance du projet
uv add --dev <paquet>      # dépendance de développement
```

Dépendances initiales :

- projet : `pandas`, `numpy`, `matplotlib`, `seaborn`, `scikit-learn` ;
- développement : `jupyterlab`, `ipykernel`, `pytest`.

## 8. Travail en binôme : récupérer le projet

> ⚠️ Le dépôt Git ne contient **aucune donnée** : ni CSV métier, ni référentiels, ni documents du formateur, ni données Bronze, Silver ou Gold, ni modèles, ni rapports générés. Les notebooks y sont versionnés **sans sorties d'exécution**.

### 8.1 Cloner le dépôt

Le dépôt est **privé** : le binôme doit d'abord accepter l'invitation de collaborateur reçue de GitHub, puis s'authentifier avec son propre compte (Git Credential Manager sous Windows, ou jeton personnel / SSH). Ne jamais transmettre d'identifiant ni de jeton par messagerie.

```bash
git clone https://github.com/JulienTuffery/CTB.git CTB
cd CTB
```

### 8.2 Installer uv

```bash
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Vérifier ensuite avec `uv --version`. Le projet a été initialisé avec uv 0.11.27.

### 8.3 Recréer l'environnement Python

```bash
uv sync --locked                          # installe Python 3.13 si besoin, puis les versions exactes de uv.lock
uv run pytest tests/test_confidentialite.py   # garde-fous de confidentialité (ne nécessitent pas les données)
```

`--locked` fait échouer la commande si `uv.lock` ne correspond pas à `pyproject.toml`, au lieu de le modifier silencieusement.

> ℹ️ À ce stade, `uv run pytest` (suite complète) signale **6 échecs attendus** : les tests `test_presence_des_fichiers_sources` vérifient la présence des fichiers de `datas/`, qui ne sont pas encore récupérés. La suite complète doit passer **après** l'étape 8.4.

### 8.4 Récupérer les données (source autorisée uniquement)

Les données sont **pseudonymisées, pas anonymes**. Elles se récupèrent **uniquement** auprès du formateur ou de l'espace de formation autorisé, jamais par messagerie publique, dépôt Git ou stockage public. Il faut récupérer :

- les 4 CSV métier : `benevoles.csv`, `associations.csv`, `postes.csv`, `orientations.csv` ;
- les 2 documents du formateur : `01_CTB_cas_usage.md`, `02_Consignes_feuille_de_route_ML.md` ;
- le répertoire des référentiels `parametres_ctb/` (11 CSV, `README.md`, `verification.json`).

Arborescence attendue après récupération :

```text
CTB/
└── datas/
    ├── benevoles.csv
    ├── associations.csv
    ├── postes.csv
    ├── orientations.csv
    ├── 01_CTB_cas_usage.md
    ├── 02_Consignes_feuille_de_route_ML.md
    ├── parametres_ctb/
    │   ├── README.md
    │   ├── verification.json
    │   ├── annees_cotisation.csv
    │   ├── categorie_professionnelle.csv
    │   ├── domaines.csv
    │   ├── modes_benevolat.csv
    │   ├── mots_cles.csv
    │   ├── niveau_etude.csv
    │   ├── prescripteur.csv
    │   ├── situation_sociale.csv
    │   ├── tranches_age.csv
    │   ├── types_poste.csv
    │   └── types_public.csv
    ├── bronze/.gitkeep
    ├── silver/.gitkeep
    └── gold/.gitkeep
```

Pour contrôler l'intégrité des fichiers reçus, comparer leurs empreintes avec les références suivantes :

- pour les 4 CSV : les empreintes projet de `docs/06_rapport_qualite_donnees.md` ;
- pour les référentiels : `verification.json`. La section 4 du notebook le fait automatiquement.

```bash
sha256sum datas/*.csv     # Git Bash / Linux ; macOS : shasum -a 256 datas/*.csv
```

```powershell
Get-FileHash -Algorithm SHA256 datas\*.csv   # Windows PowerShell (empreintes en majuscules)
```

### 8.5 Lancer JupyterLab et exécuter les tests

```bash
uv run jupyter lab        # ouvrir notebooks/01_analyse_exploratoire.ipynb puis « Run All »
uv run python scripts/ingerer_bronze.py   # reconstruire le lot Bronze (même identifiant si mêmes données)
uv run pytest             # suite complète : environnement, présence des données, confidentialité — tout doit passer
```

### 8.5 bis Reproduire Bronze puis Silver (branche `feature/silver`)

```bash
git fetch origin
git switch feature/silver                 # crée la branche locale qui suit origin/feature/silver
uv sync --locked                          # environnement identique au uv.lock
uv run python scripts/ingerer_bronze.py   # attendu : lot_b326805bebd8d8fd, VALIDE (si les données reçues sont identiques)
uv run python scripts/construire_silver.py --lot-bronze lot_b326805bebd8d8fd   # attendu : silver_b8daafb5ca4e61e2, VALIDE
uv run python scripts/construire_silver.py --lot-bronze lot_b326805bebd8d8fd   # attendu : deja_present (idempotence)
uv run pytest
```

Si l'identifiant Bronze diffère, les fichiers reçus ne sont **pas** identiques à ceux de l'équipe : ne pas poursuivre et comparer les empreintes (§8.4). Les empreintes attendues des 11 tables Silver figurent dans [`docs/10_normalisation_silver.md`](docs/10_normalisation_silver.md) §16 ; les comparer à `sorties[].sha256` du `manifest.json` produit. Les lots Bronze et Silver restent **locaux** (ignorés par Git) et ne doivent jamais être partagés.

Avant tout commit, **effacer les sorties** du notebook :

```bash
uv run jupyter nbconvert --clear-output --inplace notebooks/*.ipynb
```

### 8.6 Vérifier que les données ne seront pas ajoutées à Git

```bash
git status --short --ignored            # les données doivent apparaître en « !! » (ignorées)
git check-ignore -v datas/benevoles.csv # doit afficher la règle .gitignore correspondante
git add --dry-run .                     # liste ce qui SERAIT ajouté : aucun fichier de datas/ hormis les .gitkeep
uv run pytest tests/test_confidentialite.py
```

Les règles de collaboration sont décrites dans [`CONTRIBUTING.md`](CONTRIBUTING.md).

