# 09 — Ingestion Bronze

**Version :** étape 03 bis — décembre 2026 (création à l'étape 03 ; validation de la provenance et règles d'entrée de Silver à l'étape 03 bis).
**Code :** `src/ctb/bronze/` et `src/ctb/integrite.py`. **Tests :** `tests/test_bronze.py`, `tests/test_integrite.py`. **Notebook :** `notebooks/02_ingestion_bronze.ipynb`.
**Références :** consignes §2 et §4 ; `docs/06_rapport_qualite_donnees.md` §8 ; `docs/07_schema_relations.md` §4 ; `docs/08_referentiels_metier.md` §8.

> Bronze **copie, contrôle et trace**. Il ne réalise **aucune transformation métier** : pas de typage, de normalisation, de déduplication, d'éclatement des souhaits ni de correction d'anomalie. Les 19 fichiers de `datas/` et `datas/parametres_ctb/` ne sont **jamais** modifiés, déplacés ni supprimés.

Dans ce document, chaque information est qualifiée : **fait** (constaté), **décision métier** (validée par le CTB) ou **hypothèse / choix technique** (choix de l'équipe, à valider).

---

## 1. Architecture

### 1.1 Modules

| Module | Rôle | Justification du nom et de l'emplacement |
|---|---|---|
| `ctb/integrite.py` | Empreinte SHA-256, structure d'un CSV (en-tête, enregistrements, champs, fins de ligne, BOM), lecture en texte | **Transverse** : Silver et Gold contrôleront aussi des empreintes et des structures. C'est pourquoi le module est au niveau du paquet, et non dans `bronze/`. |
| `ctb/bronze/catalogue.py` | Déclaration des 19 sources, de leurs catégories, des en-têtes, des volumes fournis, des empreintes projet, des dates fournies et des anomalies connues | **Uniquement des déclarations**, avec l'origine de chaque valeur. Une nouvelle édition se met à jour ici, sans toucher à la logique. |
| `ctb/bronze/controles.py` | Mesure d'une source ; contrôles par fichier, référentiels, dates, relations, anomalies ; gravités ; statut du lot | Il sépare ce qui **mesure** de ce qui **orchestre**. Les contrôles sont testables isolément. |
| `ctb/bronze/lot.py` | Identifiant de lot dérivé du contenu | Un seul endroit pour la règle d'identité (section 5). |
| `ctb/bronze/provenance.py` | Python, uv, empreinte de `uv.lock`, commit, branche et état Git | Informations **observées** ; `None` avec une raison si elles ne sont pas disponibles. |
| `ctb/bronze/manifeste.py` | Construction, écriture atomique et validation du manifeste et du rapport | Il sépare le **format** des sorties de leur **production**. |
| `ctb/bronze/ingestion.py` | Orchestration : contrôles, idempotence, copie temporaire, vérification, finalisation atomique, registre | Point d'entrée `ingerer_bronze(...)`, appelé par la ligne de commande et par le notebook. |
| `ctb/bronze/__main__.py` | Interface en ligne de commande (journal console, code retour) | — |
| `scripts/ingerer_bronze.py` | Lanceur : ajoute `src/` au chemin d'import puis appelle `ctb.bronze.__main__` | `pyproject.toml` déclare `package = false` : `ctb` n'est pas installé. Un script de quelques lignes évite de modifier la configuration du projet. |

Dépendances : **bibliothèque standard uniquement** (`hashlib`, `csv`, `json`, `shutil`, `subprocess`). Aucune dépendance n'a été ajoutée. Le notebook utilise `pandas`, qui était déjà présent, pour **afficher** les métadonnées.

### 1.2 Structure d'un lot

```text
datas/bronze/
├── .gitkeep                       # seul fichier versionné
├── registre_ingestions.jsonl      # une ligne par exécution (ajout seul)
├── _echecs/                       # rapports des ingestions rejetées (aucune donnée copiée)
│   └── echec_<horodatage>_<lot|sans_identifiant>_<aléa>.json
└── lot_<16 hexa>/                 # un lot = un contenu (lecture seule)
    ├── sources/                   # copie à l'octet près, arborescence relative préservée
    │   ├── benevoles.csv  associations.csv  postes.csv  orientations.csv
    │   ├── 01_CTB_cas_usage.md  02_Consignes_feuille_de_route_ML.md
    │   └── parametres_ctb/        # 11 CSV + README.md + verification.json
    ├── manifest.json              # ce que contient le lot
    └── ingestion_report.json      # comment le lot a été contrôlé
```

Pendant la création, le lot est construit dans `datas/bronze/.tmp_<lot>_<aléa>/`. Il n'est renommé en `lot_<…>` qu'une fois **complet et vérifié**.

---

## 2. Règles d'ingestion

| Id | Règle | Nature |
|---|---|---|
| BR-01 | Les 19 sources déclarées sont copiées **à l'octet près** (`shutil.copyfile`). Elles ne sont jamais relues ni réécrites par pandas. | Fait / choix technique (docs/06 §8.1) |
| BR-02 | L'arborescence relative est préservée (`sources/parametres_ctb/…`). | Consigne |
| BR-03 | Chaque source est lue **une seule fois** en binaire. L'empreinte, les comptages et les contrôles portent sur les **mêmes octets**. Après la copie, l'empreinte de chaque copie est recalculée **depuis le disque**. | Choix technique |
| BR-04 | Les CSV sont analysés **en texte** (module `csv`, sans conversion de type) et **uniquement pour compter**. Les codes gardent leurs zéros initiaux. | CLAUDE.md §5 |
| BR-05 | Les anomalies métier connues sont **mesurées et tracées**, jamais corrigées. Aucune orientation multiple n'est supprimée. Aucune valeur de permis, de véhicule, de statut ou de référentiel n'est modifiée. | Consigne / décision de l'étape |
| BR-06 | Les 5 référentiels d'attributs personnels sont copiés (ils sont couverts par le manifeste officiel, et le lot doit être intègre). Ils sont marqués `hors_perimetre` dans le manifeste et ne doivent **pas** être chargés en Silver. | CLAUDE.md §5, docs/08 §3 |
| BR-07 | Un fichier non déclaré, placé à côté des sources, est signalé et **n'est pas** ingéré. | Choix technique |
| BR-08 | Les copies, le manifeste et le rapport sont mis en **lecture seule**. | Choix technique (protection contre les erreurs, pas une sécurité) |
| BR-09 | Un lot existant n'est **jamais réécrit**. | Consigne |
| BR-10 | Un lot n'est publié que s'il est complet. Sinon, aucun répertoire `lot_*` n'apparaît. | Consigne |

---

## 3. Contrôles bloquants et non bloquants

### 3.1 Gravités et statut du lot

| Gravité | Effet |
|---|---|
| **bloquant** | Le lot est **rejeté** (`REJETE`) : le répertoire temporaire est supprimé, et un rapport d'échec est écrit dans `_echecs/`. |
| **majeur** | Le lot est publié avec le statut **`VALIDE_AVEC_RESERVES`**. Avec `--strict`, il est rejeté. |
| **mineur** | Le contrôle est tracé dans le rapport, sans effet sur le statut. |
| **information** | Constat tracé pour mémoire. |

Règle de statut : `REJETE` si un contrôle bloquant échoue (ou un contrôle majeur en mode strict) ; sinon `VALIDE_AVEC_RESERVES` si un contrôle majeur échoue ; sinon `VALIDE`.

### 3.2 Catalogue des contrôles

| Identifiant | Contrôle | Gravité | Portée |
|---|---|---|---|
| `SRC-PRESENCE` | Fichier obligatoire présent | bloquant | 19 fichiers |
| `SRC-LISIBLE` | Fichier lisible | bloquant | 19 |
| `SRC-TAILLE` | Fichier non vide | bloquant | 19 |
| `SRC-ENCODAGE` | Contenu UTF-8 valide | majeur | 19 |
| `CSV-BOM` | Présence d'un BOM (signalée seulement si présent) | information | 15 CSV |
| `CSV-ENTETE` | En-tête identique au schéma attendu (noms et ordre) | majeur | 15 CSV |
| `CSV-CHAMPS` | Nombre de champs constant | majeur | 15 CSV |
| `CSV-VOLUME` | Volume égal à la référence **fournie** (911 / 158 / 277 / 1 749) | majeur | 4 CSV métier |
| `EMP-PROJET` | Empreinte égale à la **référence projet** de l'étape 02 (non officielle) | majeur | 4 CSV métier |
| `SRC-INATTENDU` | Aucun fichier non déclaré à côté des sources | mineur | `datas/`, `parametres_ctb/` |
| `REF-MANIFESTE-LECTURE` | `verification.json` lisible et structuré | bloquant | 1 |
| `REF-OFFICIEL-EMPREINTE` | SHA-256 égal à `verification.json` | bloquant | 11 référentiels |
| `REF-OFFICIEL-LIGNES` | Nombre de lignes égal à `verification.json` | bloquant | 11 |
| `REF-OFFICIEL-COUVERTURE` | Toutes les tables officielles sont déclarées au catalogue | mineur | 1 |
| `ANO-REF-CODES-DUPLIQUES` | Codes dupliqués **déclarés** par le manifeste officiel (`tranches_age` → `003`) | information | 1 |
| `META-DATE-EXPORT` / `META-DATE-REFERENTIELS` | La date fournie figure dans le document d'origine | mineur | 2 |
| `REL-PK-*` | Clé primaire unique et non vide | bloquant | 4 tables |
| `REL-FK-ORI-BEN`, `REL-FK-ORI-POS`, `REL-FK-ORI-ASS`, `REL-FK-POS-ASS` | Aucune référence orpheline | bloquant | 4 relations |
| `REL-CONC-ORI-POS-ASS` | Association de l'orientation = association du poste (RM-14) | bloquant | 1 |
| `ANO-*` (5) | Effectif d'une anomalie connue égal à celui de l'étape 02 | mineur | voir 3.4 |
| `LOT-EXISTANT` | Un lot de même identifiant existe et diffère ou est altéré | bloquant | si applicable |
| `CPY-COPIE` | Copie réussie | bloquant | 19 |
| `CPY-EMPREINTE` | Empreinte de la copie = empreinte de la source | bloquant | 19 |
| `SRC-STABILITE` | Sources inchangées entre la mesure et la fin de la copie | bloquant | 1 |
| `MAN-ECRITURE` | Manifeste écrit, relu et complet | bloquant | 1 |
| `LOT-FINALISATION` | Incident inattendu pendant la création (écriture, renommage…) | bloquant | si applicable |

### 3.3 Justification des gravités

- **Bloquants : ce que la consigne impose.** Fichier absent, fichier illisible, empreinte **officielle** non conforme, échec de copie, copie différente de la source, manifeste impossible à produire. On y ajoute :
  - le fichier vide ;
  - une source modifiée pendant l'ingestion ;
  - un lot existant incohérent.

  Dans tous ces cas, le lot ne serait **pas** une copie fidèle et vérifiable.
- **Contrôles relationnels bloquants.** Le rapport qualité (docs/06 §8.3) et le schéma des relations (docs/07 §4) demandent de rejouer les clés et la concordance comme **garde-fous bloquants**. Une jointure cassée rendrait Silver et Gold incohérents. Ces contrôles lisent les données mais ne les transforment pas.
- **Écarts de volume, de schéma et d'empreinte projet : majeurs, pas bloquants** (*choix technique, à valider*).
  - Les références de volume et d'empreinte décrivent **l'édition du 9/10/2026**, et les empreintes projet ne sont **pas officielles**.
  - Un nouvel export légitime aura d'autres volumes et d'autres empreintes. Le bloquer empêcherait de l'archiver fidèlement, alors que c'est le rôle de Bronze.
  - Un écart signale donc un **changement à analyser**, pas une corruption certaine. Le lot est conservé, mais son statut `VALIDE_AVEC_RESERVES` doit **empêcher Silver de le consommer sans revue humaine**.
  - Le mode `--strict` rend ces écarts bloquants si on veut une politique plus stricte.
  - L'en-tête est traité de la même façon : un changement de schéma casse Silver, mais pas la fidélité de la copie.
- **Mineurs.** Fichier non déclaré, date non attestée, évolution d'une anomalie connue : ces cas méritent l'attention sans remettre en cause la copie.

### 3.4 Anomalies métier connues (tracées, non corrigées)

| Identifiant | Description | Effectif de l'étape 02 | Référence |
|---|---|---:|---|
| `ANO-ORI-MULTI-ASSO` | Orientations supplémentaires d'un bénévole vers une association déjà orientée (événements distincts, **conservés**) | 44 | docs/06 DUP-METIER-ORI-BA, HT-07 |
| `ANO-COH-PERMIS` | `permis_conduire = 0` et `type_permis ≠ 0` | 2 | docs/06 COH-PERMIS, PC-11 |
| `ANO-COH-STATUT` | Poste au statut 1 dans une association au statut 0 | 1 | docs/06 COH-STATUT, PC-11 |
| `ANO-POSTES-IDENTIQUES` | Postes identiques hors `poste_id` (lignes en surplus) | 17 | docs/06 DUP-METIER-POS, PC-13 |
| `ANO-ESPACE-DOUBLE-POSTES` | Double espace dans `type_libelle` (conforme au référentiel) | 40 | docs/06 ESP-DOUBLE-POS |
| `ANO-REF-CODES-DUPLIQUES` | `tranches_age` : code `003` en double (déclaré par `verification.json`) | 1 code | docs/08 §6 |

Le contrôle est « conforme » si l'effectif est **inchangé**. Un écart (mineur) signale une évolution des données. Dans les deux cas, **rien n'est corrigé**.

---

## 4. Manifeste (`manifest.json`, schéma 1.0.0)

| Section | Contenu | Nature |
|---|---|---|
| `version_schema_manifeste`, `identifiant_lot`, `empreinte_contenu_lot` (algorithme, valeur, méthode), `statut_final` | Identité et statut du lot | Calculé |
| `observe.horodatage_ingestion_utc` | Date et heure de **création** du lot (UTC, ISO 8601) | Observé |
| `observe.environnement` | Version de Python ; version de uv ; SHA-256 de `uv.lock` ; système ; commit, branche et état Git (`propre` / `modifie`) | Observé (`None` avec une raison si indisponible) |
| `observe.parametres_execution` | Mode strict, contrôles métier, nombre de sources | Observé |
| `fourni.date_export_metier` | `2026-10-09`, origine `datas/01_CTB_cas_usage.md` (« 9 octobre 2026 »), attestée dans la source ingérée | Fourni |
| `fourni.date_extraction_referentiels` | `2026-12-17`, origine `datas/parametres_ctb/README.md` (« 17 décembre 2026 ») | Fourni |
| `fourni.manifeste_officiel_referentiels` | Périmètre (11 référentiels), source déclarée, SHA-256 du dump **non vérifiable**, codes dupliqués déclarés | Fourni |
| `non_disponible` | Empreintes officielles des 4 CSV, heure exacte des extractions, vérification du dump, sens des codes 0/1/2, historique de disponibilité | Absent (avec la raison) |
| `resume` | Nombre de fichiers, octets, répartition par catégorie, copies vérifiées | Calculé |
| `fichiers[]` | Pour chacun des 19 fichiers : voir ci-dessous | — |

Chaque entrée de `fichiers[]` contient :

- `chemin_relatif`, `chemin_dans_lot`, `categorie` (`donnees_metier` / `referentiel` / `document_associe`), `role`, `perimetre_usage` ;
- `observe` : `taille_octets`, `sha256`, `lignes_donnees` (CSV, hors en-tête ; `null` pour les autres fichiers), `colonnes`, `fins_de_ligne`, `bom_utf8`, `utf8_valide`, `copie_verifiee_octet_pres` ;
- `references` :
  - `officielle` : SHA-256 et lignes issus de `verification.json`, **uniquement pour les 11 référentiels** ;
  - `projet_non_officielle` : empreinte et taille de l'étape 02, **pour les 4 CSV métier** ;
  - `volume_fourni` ;
- `verification` :
  - `nature`, parmi `conforme_officiel`, `non_conforme_officiel`, `conforme_reference_projet_non_officielle`, `ecart_reference_projet`, `aucune_reference_disponible` ;
  - `controles_executes` et `controles_en_echec`.

> Une empreinte de référence **projet** n'est **jamais** présentée comme officielle : elle figure dans un champ distinct, avec son origine.

Le **rapport** (`ingestion_report.json`, schéma 1.0.0) contient :

- l'issue (`cree` / `rejete`) et le statut global ;
- le message et la règle de statut ;
- la synthèse par gravité ;
- la liste des anomalies : contrôles non conformes ou non évalués, et anomalies connues avec un effectif non nul ;
- **tous** les contrôles, avec pour chacun : identifiant, libellé, gravité, résultat, message, fichier, valeur observée et valeur attendue.

---

## 5. Stratégie de versionnement et idempotence

### 5.1 Identité d'un lot

- **Empreinte de contenu** = SHA-256 du texte formé des lignes `chemin_relatif<TAB>sha256`, triées par chemin.
- **Identifiant** = `lot_` + 16 premiers caractères hexadécimaux (64 bits). L'empreinte complète (256 bits) est conservée dans le manifeste.
- L'identifiant **ne dépend ni** de la date d'exécution, **ni** de la machine, **ni** du code. Une modification d'un octet, d'un nom de fichier ou de la liste des fichiers produit un nouvel identifiant.
- Un lot associe toujours **un export métier et une extraction de référentiels**, comme le prévoit le doc 08 §8. Une nouvelle extraction des référentiels crée donc un nouveau lot, même si les CSV métier sont identiques.

### 5.2 Comportement à la ré-exécution

| Situation | Comportement | Issue |
|---|---|---|
| Sources identiques, lot existant intact | Les contrôles sont rejoués, puis le lot est vérifié (manifeste, empreinte de contenu, empreinte de chaque copie). **Aucune copie, aucune réécriture.** | `deja_present` |
| Sources identiques, lot existant altéré ou incomplet | **Rejet** (`LOT-EXISTANT`) : le lot n'est pas réécrit. Une intervention manuelle est nécessaire (supprimer le lot puis ré-ingérer). | `rejete` |
| Une source modifiée | Nouvel identifiant, nouveau lot (si les contrôles passent). L'ancien lot est conservé. | `cree` |
| Contrôle bloquant en échec | Aucun lot ; rapport dans `_echecs/` | `rejete` |

**Date du lot et date d'exécution.** L'horodatage du manifeste est celui de la **création** du lot. Chaque exécution, y compris idempotente ou rejetée, ajoute une ligne au **registre** `registre_ingestions.jsonl`. Cette ligne contient l'horodatage, l'identifiant, l'issue, le statut, le commit et l'état Git.

### 5.3 Atomicité

1. Copie dans `.tmp_<lot>_<aléa>/`.
2. Vérification de chaque copie et de la stabilité des sources.
3. Écriture du manifeste via un fichier `.tmp`, puis `os.replace`. Relecture et validation.
4. Écriture du rapport.
5. `os.rename(.tmp_…, lot_…)`, atomique sur un même volume local.

En cas d'échec, à n'importe quelle étape, le répertoire temporaire est supprimé. Un répertoire `.tmp_*` qui subsisterait après un arrêt brutal (coupure de courant, par exemple) n'est **jamais** considéré comme un lot : seuls les répertoires `lot_*` contenant un manifeste valide le sont.

### 5.4 Trois notions distinctes : données, code, exécution

| Notion | Ce qui l'identifie | Où elle est enregistrée | Ce qui la fait changer |
|---|---|---|---|
| **Identité du lot de données** | `identifiant_lot` et `empreinte_contenu_lot` (SHA-256 des 19 couples chemin / empreinte) | Nom du répertoire, `manifest.json` | Uniquement le contenu, les noms ou la liste des sources |
| **Version du code** | Commit Git, branche, état `propre` / `modifie`, empreinte de `uv.lock`, versions de Python et de uv | `manifest.json` → `observe.environnement` (à la **création** du lot) | Un nouveau commit, une modification non commitée, un changement d'environnement |
| **Exécution du pipeline** | Horodatage UTC de l'exécution et issue (`cree`, `deja_present`, `rejete`) | `manifest.json` → `observe.horodatage_ingestion_utc` (création) ; `registre_ingestions.jsonl` (chaque exécution) ; `_echecs/` (rejets) | Chaque lancement |

Conséquences :

- un même lot de données peut être produit par **plusieurs versions du code** et lors de **plusieurs exécutions**. L'identifiant reste le même tant que les sources sont identiques ;
- le manifeste d'un lot décrit la version du code et l'exécution **qui l'ont créé**. Il n'est jamais réécrit, même si le code évolue ensuite ;
- pour attester qu'une version du code donnée produit le même lot, on réalise une **ingestion de validation** dans un répertoire distinct (`--bronze <répertoire temporaire>`), puis on compare. C'est ce qui a été fait à l'étape 03 bis (section 7 bis).

---

## 6. Commandes d'exécution

```bash
uv run python scripts/ingerer_bronze.py            # ingestion (code retour 0 si lot créé ou déjà présent)
uv run python scripts/ingerer_bronze.py --strict   # un contrôle majeur rejette le lot
uv run pytest tests/test_bronze.py tests/test_integrite.py   # tests du pipeline (jeu fictif)
uv run pytest                                      # suite complète
uv run jupyter lab                                 # notebooks/02_ingestion_bronze.ipynb, puis « Run All »
uv run jupyter nbconvert --clear-output --inplace notebooks/*.ipynb   # avant tout commit
```

Options de la ligne de commande : `--sources` (défaut `datas/`) et `--bronze` (défaut `datas/bronze/`).

Ingestion de validation, sans toucher au lot de `datas/bronze/` :

```bash
uv run python scripts/ingerer_bronze.py --bronze <répertoire temporaire hors du dépôt>
```

---

## 7. Résultats réellement obtenus (17 décembre 2026)

Résultats de l'exécution réelle sur les 19 sources, sur la branche `feature/bronze`, avec le dépôt **modifié** (code Bronze pas encore commité) à partir du commit `66bf916`.

| Élément | Résultat |
|---|---|
| Identifiant du lot | **`lot_b326805bebd8d8fd`** |
| Empreinte de contenu | `b326805bebd8d8fdae5382227a85107c946490fa82041b906e37b3acc2a6b34d` |
| Création (UTC) | 2026-12-17T13:51:03Z |
| Statut | **VALIDE** |
| Fichiers copiés et vérifiés | 19 / 19 (4 données métier : 379 114 octets ; 11 référentiels : 4 150 octets ; 4 documents associés : 23 699 octets ; total : 406 963 octets) |
| Référentiels conformes à `verification.json` | 11 / 11 (empreintes et lignes) |
| Volumes métier | 911 / 158 / 277 / 1 749, conformes |
| Empreintes des 4 CSV | Identiques aux références **projet** de l'étape 02 (non officielles) |
| Dates fournies | Attestées dans les deux documents d'origine |
| Contrôles | 196 : 129 bloquants, 57 majeurs, 9 mineurs, 1 informatif. **Aucun échec bloquant, majeur ou mineur.** Le seul contrôle informatif signale les codes dupliqués de `tranches_age`, déclarés par le manifeste officiel. |
| Anomalies connues | Effectifs inchangés : 44 / 2 / 1 / 17 / 40 |
| Environnement | Python 3.13.14 ; uv 0.11.27 ; SHA-256 de `uv.lock` : `0c315f38a18af893…` |
| Deuxième exécution (ligne de commande) | `deja_present` : même identifiant, un seul lot, manifeste non réécrit |
| Exécution du notebook (2 appels) | `deja_present` à chaque fois |
| Sources originales | 19 / 19 inchangées (empreinte et date de modification, comparées avant et après) |
| Vérification indépendante | `cmp` octet à octet des 19 copies ; recalcul de l'identifiant à partir des copies ; comparaison directe à `verification.json` |

Ces résultats sont **reproductibles** avec les commandes de la section 6.

---

## 7 bis. Validation de la provenance et de la reproductibilité (étape 03 bis)

**Problème.** Le lot `lot_b326805bebd8d8fd` de `datas/bronze/` a été créé avant le commit du code Bronze : son manifeste indique `66bf916` avec l'état `modifie`.

**Démarche.** Ce lot initial n'a été **ni supprimé ni modifié** (même date de modification du manifeste). Une seconde ingestion a été réalisée dans les conditions suivantes :

- **après** le commit `d60f14e` (code Bronze), depuis un répertoire de travail **propre** ;
- sur les **mêmes sources**, non modifiées ;
- dans un **répertoire temporaire distinct**, hors du dépôt, grâce à l'option `--bronze`, qui existait déjà : **aucune modification de code n'a été nécessaire**.

Les deux lots ont ensuite été comparés champ par champ.

| Élément comparé | Lot initial (`datas/bronze/`) | Lot de validation (temporaire) | Résultat |
|---|---|---|---|
| Identifiant du lot | `lot_b326805bebd8d8fd` | `lot_b326805bebd8d8fd` | ✅ identique |
| Empreinte de contenu | `b326805b…a6b34d` | `b326805b…a6b34d` | ✅ identique |
| Statut | VALIDE | VALIDE | ✅ identique |
| Empreintes des 19 fichiers | — | — | ✅ 19 / 19 identiques ; copies identiques octet par octet |
| Descriptions des fichiers, sections `fourni`, `non_disponible`, `resume` | — | — | ✅ identiques |
| 196 contrôles (identifiant, fichier, gravité, résultat, valeur observée, valeur attendue, message) | — | — | ✅ identiques |
| Résultats métier (`REL-*`, `ANO-*` : 44 / 2 / 1 / 17 / 40) | — | — | ✅ identiques |
| Python / uv / `uv.lock` | 3.13.14 / 0.11.27 / `0c315f38…` | idem | ✅ identiques |
| **Commit Git** | `66bf916` (sans le code Bronze) | **`d60f14e`** (contient `src/ctb/bronze/`) | Différence **attendue** (version du code) |
| **État Git** | `modifie` | **`propre`** | Différence **attendue** |
| **Horodatage** | 2026-12-17T13:51:03Z | 2026-12-17T14:05:06Z | Différence **attendue** (exécution) |

**Conclusion.** Le code du commit `d60f14e`, exécuté depuis un dépôt propre, reproduit **exactement** le lot `lot_b326805bebd8d8fd` : mêmes données, mêmes contrôles, mêmes résultats. Le lot initial reste la référence de `datas/bronze/`, avec son manifeste d'origine. La présente synthèse atteste de sa reproductibilité avec du code versionné.

Le lot de validation, qui contenait une copie complète des données, a été **supprimé** après comparaison. Seule cette synthèse non sensible est conservée.

---

## 8. Limites

1. **Pas d'empreinte officielle pour les 4 CSV métier (PC-07).** On détecte un écart par rapport à l'étape 02, mais on ne prouve pas la conformité à l'export d'origine.
2. **Dates fournies, non observées.** Bronze vérifie seulement que les documents les mentionnent.
3. **Provenance du code figée à la création.** Le lot initial a été créé avec un dépôt `modifie` : le commit `66bf916` ne contient pas le code Bronze qui l'a produit. Une exécution idempotente ne met pas cette information à jour, et le manifeste n'est jamais réécrit. Cette limite est **levée par la validation de la section 7 bis** : le commit `d60f14e` reproduit le lot à l'identique, depuis un dépôt propre.
4. **Fichiers lus en mémoire.** C'est adapté au CTB (< 1 Mo par fichier). Des fichiers volumineux nécessiteraient une lecture en flux.
5. **Atomicité locale.** `os.rename` est atomique sur un même volume, pas forcément sur un partage réseau ou un service de synchronisation.
6. **Lecture seule.** C'est une protection contre les erreurs, pas un contrôle d'accès.
7. **Données dupliquées.** Chaque lot contient une copie complète. Les données restent pseudonymisées : la confidentialité de `datas/bronze/` est la même que celle de `datas/`.
8. **Comptage Git approximatif.** Le champ `nombre_fichiers_modifies_ou_non_suivis` compte les **entrées** de `git status --porcelain`, où un dossier non suivi n'occupe qu'une ligne. Il valait 6 pour le lot initial, alors que 17 fichiers étaient concernés. L'état `propre` / `modifie` reste exact. Correction proposée pour plus tard : utiliser `--untracked-files=all`.
9. **Catalogue figé.** Les en-têtes, volumes et empreintes de référence décrivent l'édition actuelle. Une nouvelle édition demandera de mettre à jour `catalogue.py`, de façon explicite et tracée dans Git.
10. **Aucune interprétation.** Les codes non documentés (PC-11) et les anomalies sont transmis tels quels à Silver.

---

## 9. Confidentialité et Git

- Tout ce qui est sous `datas/bronze/` est ignoré par Git (règle `datas/bronze/*`), sauf `.gitkeep`. Cela couvre les lots, les manifestes, les rapports, le registre et `_echecs/`. C'est vérifié par `git check-ignore` dans `tests/test_bronze.py`.
- Les manifestes et rapports ne contiennent aucune ligne de données. Ils contiennent cependant des noms de colonnes, des effectifs et des empreintes : ils restent **hors Git** par précaution.
- Les tests utilisent un jeu **fictif**. Ses identifiants (`B_t1`…) ne respectent pas le format réel, et le garde-fou `test_aucun_identifiant_pseudonymise_dans_les_textes_suivis` reste donc pertinent.

---

## 10. DVC : intérêt et limites (non installé)

| Avantages | Limites |
|---|---|
| Versionne des **pointeurs** de données (empreintes) dans Git, sans les données elles-mêmes | Nouvel outil, nouvelles commandes, courbe d'apprentissage pour le binôme |
| Associe chaque commit à une version de données précise, ce qui facilite la reproductibilité Silver / Gold / expériences | Nécessite un **stockage distant à accès restreint** (stockage objet, serveur SSH…). Il n'en existe aucun dans le cadre de la formation, et des données pseudonymisées ne peuvent pas aller sur n'importe quel stockage. |
| `dvc.yaml` décrit le pipeline (Bronze → Silver → Gold) et ne relance que les étapes impactées | Redondance partielle avec le manifeste Bronze, qui fournit déjà l'identité par le contenu |
| Partage des données entre membres du binôme par `dvc pull`, au lieu d'échanges manuels | Le fichier `.dvc` versionné expose les empreintes et la structure des fichiers (risque faible, mais à évaluer) |
| Cache dédupliqué : des lots identiques ne coûtent rien | Gouvernance : qui administre le stockage, combien de temps on garde les données, comment on les supprime |

**Recommandation :** ne pas l'introduire maintenant. Le manifeste Bronze et l'identifiant de lot apportent déjà la traçabilité nécessaire. Si un stockage restreint est autorisé par la formation, DVC pourrait ensuite versionner `datas/bronze/lot_*` sans modifier le code Bronze. Cette décision est **à valider**.

---

## 11. Règles d'entrée pour Silver (établies à l'étape 03 bis)

Ces règles s'appliquent à l'étape 04. **Aucune transformation Silver n'est réalisée à ce stade.**

| Id | Règle | Nature | Fondement |
|---|---|---|---|
| SE-01 | Silver lit **exclusivement** un lot Bronze (`datas/bronze/lot_*/sources/`), jamais `datas/` directement. Avant toute lecture, il vérifie le manifeste et les empreintes des copies. Chaque sortie Silver reporte l'`identifiant_lot`. | Décision de l'étape 03 bis | Traçabilité ; CLAUDE.md §3 |
| SE-02 | Seul un lot au statut **`VALIDE`** est consommé automatiquement. Un lot **`VALIDE_AVEC_RESERVES`** exige une **validation humaine documentée** avant usage. Un lot `REJETE` n'existe pas en tant que lot. | Décision de l'étape 03 bis | Section 3.3 |
| SE-03 | **Aucune orientation multiple n'est supprimée automatiquement.** Deux orientations d'un même bénévole vers deux postes d'une même association sont deux événements. Elles ne comptent comme une seule association que dans une liste courte ou une métrique. | Consigne du formateur §2 ; HT-07 | `ANO-ORI-MULTI-ASSO` (44) |
| SE-04 | Des **postes aux caractéristiques identiques** (hors `poste_id`) ne sont **pas** des doublons métier : ils sont conservés et seulement signalés (implémenté : `groupe_caracteristiques_identiques`). | Point à clarifier PC-13 (non tranché) | `ANO-POSTES-IDENTIQUES` (17) |
| SE-05 | Les **valeurs originales sont conservées** à côté de toute valeur dérivée ou normalisée (`autorisation_conduire_supposee` et `regle_rm04_appliquee` selon RM-04, libellé normalisé à côté du libellé officiel, etc.). Aucune colonne d'origine n'est écrasée. | Décision métier RM-04 ; RV-08 | docs/06 §9 |
| SE-06 | Les **5 référentiels hors périmètre** (`categorie_professionnelle`, `niveau_etude`, `situation_sociale`, `tranches_age`, `prescripteur`) ne sont **ni chargés en Silver ni utilisés comme variables prédictives**. Ils restent dans le lot pour son intégrité. | CLAUDE.md §5 ; docs/08 §3 | `perimetre_usage = hors_perimetre` |
| SE-07 | Les **valeurs `0` non documentées** (`type_permis`, tailles, `experience_benevolat_declaree`, statuts) ne sont **pas interprétées** : elles sont conservées comme des modalités telles quelles, sans être converties en « non », en « absent » ou en manquant. | Point à clarifier PC-11 | docs/05, docs/08 §4 |
| SE-08 | **`statut_actuel` ne sert jamais à reconstruire une disponibilité historique.** Il décrit l'état au 9/10/2026. Il est conservé et renommé de façon explicite (implémenté : `statut_au_dump`). | Décision métier RM-08 ; HT-05 | Risque de fuite temporelle |
| SE-09 | Lecture en texte (`dtype=str`, `keep_default_na=False`, `na_filter=False`), puis **typage explicite** colonne par colonne. Les codes restent en texte. | Hypothèse HT-01 | docs/06 §9 |
| SE-10 | Jointures aux référentiels **par `code`**, jamais par `id`. Règles RV-01 à RV-08 appliquées. | RV-07 | docs/08 §7 |
| SE-11 | Un **manifeste Silver** référence le lot Bronze, le commit, l'état Git et les règles appliquées. | Décision de l'étape 03 bis | Section 5.4 |

**Format de la validation humaine (SE-02).** Elle prend la forme d'une fiche versionnée `docs/validations/<identifiant_lot>.md`. La fiche ne contient **aucune donnée**, seulement des identifiants de contrôles et des effectifs. Elle indique :

- l'identifiant du lot et son empreinte de contenu ;
- les contrôles majeurs en échec, avec leur message ;
- l'analyse de chaque réserve ;
- la décision (accepté pour Silver / refusé) ;
- le nom de la personne qui valide et la date.

Silver refuse un lot `VALIDE_AVEC_RESERVES` sans cette fiche. Règles de contrôle de la fiche (étape 04 bis) : nom `<identifiant_lot>.md`, identifiant du lot cité et **aucun autre** identifiant de lot, **une seule** ligne « Décision : … » commençant par « accepté » et sans « refus » ; une décision absente, vide, négative, contradictoire ou un modèle non rempli (« accepté / refusé ») est refusé (doc 10 §3).
