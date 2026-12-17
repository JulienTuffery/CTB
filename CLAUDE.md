# CLAUDE.md — Règles de travail du projet CTB

Ce fichier fixe les règles à respecter pendant **toute la durée du projet**.
Il s'applique à chaque étape, à chaque script et à chaque notebook.

## 1. Référence principale

- Les consignes du formateur (`datas/02_Consignes_feuille_de_route_ML.md`) sont la **référence principale**. Le cas d'usage (`datas/01_CTB_cas_usage.md`) fournit le contexte métier.
- Les réponses du métier sont consignées dans `docs/03_questions_reponses_metier.md` et formalisées dans `docs/04_regles_metier.md`. En cas de conflit apparent, le signaler plutôt que trancher seul.

## 2. Avancer étape par étape

- Ne réaliser **que** le périmètre de l'étape demandée.
- À la fin de chaque étape : présenter ce qui a été fait, les commandes exécutées, les difficultés et les décisions prises.
- **Attendre la validation explicite de l'utilisateur avant de passer à l'étape suivante.**

## 3. Données sources : intouchables

- Ne **jamais** modifier, déplacer, renommer ni supprimer les six fichiers de `datas/` (`benevoles.csv`, `associations.csv`, `postes.csv`, `orientations.csv`, `01_CTB_cas_usage.md`, `02_Consignes_feuille_de_route_ML.md`).
- Le répertoire `datas/parametres_ctb/` (11 référentiels, `README.md`, `verification.json`) est également une **source intouchable**.
- Toute transformation produit un **nouveau** fichier dans `datas/bronze/`, `datas/silver/` ou `datas/gold/`.
- Les lots Bronze (`datas/bronze/lot_*`) sont **immuables** : ne jamais modifier, compléter ni réécrire un lot existant. Une nouvelle ingestion passe par `uv run python scripts/ingerer_bronze.py` ; supprimer un lot exige une validation explicite. Silver lit **uniquement** un lot Bronze au statut `VALIDE` (ou `VALIDE_AVEC_RESERVES` après revue), jamais `datas/` directement, et reporte l'identifiant du lot.
- Les lots Silver (`datas/silver/silver_*`) sont également **immuables** et produits uniquement par `uv run python scripts/construire_silver.py --lot-bronze <lot>`. Toute modification d'une transformation ou d'un schéma qui change les sorties impose d'incrémenter `VERSION_TRANSFORMATIONS` ou `VERSION_SCHEMAS` (`src/ctb/silver/config.py`) : le pipeline refuse de réécrire un lot existant. Gold lira uniquement un lot Silver `VALIDE`, jamais Bronze ni `datas/`.
- Les données sont **pseudonymisées, pas anonymes** : ne jamais les publier, ne jamais les envoyer à un service externe, ne jamais les versionner dans Git. Ne pas tenter de ré-identifier des personnes ou des associations.

## 4. Faits, hypothèses, décisions métier

Dans toute documentation ou analyse, distinguer explicitement :

- **Fait** : constaté dans les données ou écrit dans les documents fournis.
- **Décision métier** : validée par le CTB (voir `docs/04_regles_metier.md`).
- **Hypothèse** : choix technique ou interprétation non validée ; elle doit être nommée, justifiée et, si possible, testée (analyse de sensibilité).

Ne jamais transformer une information incertaine en règle définitive.

## 5. Codes catégoriels

- Lire les identifiants et codes (`*_id`, `*_code`, `*_codes`) **en chaîne de caractères** (`dtype=str`) : préserver les **zéros initiaux** et ne jamais les convertir en nombres.
- Les souhaits multiples séparés par `|` sont des **ensembles de catégories**, pas du texte libre.
- Les libellés officiels proviennent des référentiels de `datas/parametres_ctb/` (`types_poste`, `modes_benevolat`, `types_public`, `domaines`). Toujours joindre **par `code`, jamais par `id`**. Afficher `code · libellé` et conserver le code d'origine.
- Vérifier les référentiels contre `verification.json` (SHA-256 et nombre de lignes) avant tout usage. Ce manifeste **ne couvre pas** les 4 CSV principaux : ne pas prétendre qu'ils sont vérifiés officiellement.
- Ne pas inventer de signification pour les valeurs que **aucun** référentiel ne documente (`type_permis`, tailles, zones, statuts, `0`).
- Ne **jamais** réintroduire les référentiels d'attributs personnels hors périmètre (`categorie_professionnelle`, `niveau_etude`, `situation_sociale`, `tranches_age`, `prescripteur`).
- Les modes `004`–`015` sont des disponibilités ponctuelles : ne pas les traiter comme une absence de correspondance avec le mode d'un poste.

## 6. Labels et absence d'orientation

- Signal positif = une orientation enregistrée (proposition du conseiller acceptée par le bénévole). Ce n'est **ni** un placement réalisé **ni** un début de mission.
- **Une absence d'orientation n'est jamais un négatif fiable** : elle est « non observée / non étiquetée ». Toute stratégie d'échantillonnage de non-étiquetés doit être documentée et sa sensibilité mesurée.
- Une suggestion calculée ne doit jamais être confondue avec une orientation confirmée.

## 7. Prévention des fuites d'information

- Découpage train / validation / test **temporel** (par année), avec tous les événements d'un même bénévole dans le même ensemble.
- N'utiliser que des variables disponibles **au moment de la décision**. `statut_actuel` reflète l'état au jour du dump (9 octobre 2026), pas l'état historique.
- Ne jamais utiliser le poste choisi ni les identifiants aléatoires comme variables prédictives.
- Ajuster imputation, regroupements et encodages **sur le train uniquement**, dans un pipeline scikit-learn.
- Le jeu de test final n'est consulté **qu'une seule fois**, pour la méthode retenue.

## 8. Résultats et performances

- **Ne jamais inventer, estimer ou extrapoler une performance.** Toute métrique citée provient d'une expérience réellement exécutée et reproductible.
- Présenter les métriques avec leurs hypothèses (« précision observée », associations disponibles inconnues, etc.).
- Ne pas appeler un score « chance de placement ».

## 9. Documentation et reproductibilité

- Documenter chaque transformation (entrée, sortie, règle, justification) dans `docs/`.
- Fixer les graines aléatoires (`random_state`), consigner les versions (`uv.lock`), les empreintes des fichiers d'entrée et les paramètres de chaque expérience.
- Utiliser `uv` exclusivement : `uv add` / `uv run` ; ne pas installer de paquets hors `pyproject.toml`.
- Ne pas ajouter d'outils non demandés (XGBoost, DVC, MLflow, Docker, API…) sans validation.
- Git : ne jamais versionner de données, de documents du formateur ni de sorties de notebook. Effacer les sorties avant commit (`uv run jupyter nbconvert --clear-output --inplace notebooks/*.ipynb`). Pas de `git add .` à l'aveugle, pas de push forcé. Suivre `CONTRIBUTING.md`.

## 10. Conventions

- Commentaires, docstrings et documentation **en français**.
- Noms de variables et de fonctions Python explicites et cohérents (snake_case).
- Code réutilisable dans `src/ctb/`, exploration dans `notebooks/`, tests dans `tests/`.
- Lancer les tests avec `uv run pytest`.
