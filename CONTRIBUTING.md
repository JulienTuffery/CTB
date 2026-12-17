# Règles de collaboration — projet CTB

Ces règles s'appliquent aux deux membres du binôme. Elles complètent les règles de travail de [`CLAUDE.md`](CLAUDE.md).

## 1. Branches

- **`main`** est réservée aux **versions stables et validées** : on n'y travaille jamais directement.
- On crée **une branche par étape ou par fonctionnalité**, à partir d'une `main` à jour :

  ```bash
  git switch main
  git pull --ff-only
  git switch -c etape-03-bronze      # exemples : etape-03-bronze, doc-feuille-de-route, fix-controle-zone
  ```

- Les noms de branches sont courts, en minuscules, avec des tirets.

## 2. Commits

- Les commits sont **courts, ciblés et explicites**, avec un préfixe de type :

  | Préfixe | Usage |
  |---|---|
  | `feat:` | Nouvelle fonctionnalité ou nouvelle étape |
  | `fix:` | Correction |
  | `docs:` | Documentation uniquement |
  | `test:` | Tests |
  | `refactor:` | Réorganisation sans changement de comportement |
  | `chore:` | Configuration, dépendances |

  Exemple : `feat: ingestion Bronze avec manifeste d'empreintes`.

- **Jamais de `git add .` à l'aveugle.** On ajoute les fichiers explicitement, puis on contrôle :

  ```bash
  git add chemin/du/fichier
  git status
  git diff --staged --stat
  ```

## 3. Synchronisation

- On synchronise régulièrement sa branche avec `main` (au moins avant chaque demande de fusion) :

  ```bash
  git fetch origin
  git merge origin/main          # ou : git rebase origin/main, sur une branche non partagée uniquement
  ```

- On pousse sa branche régulièrement : `git push -u origin <branche>`.

## 4. Revue et fusion

- Toute fusion vers `main` passe par une **demande de fusion** (pull request ou merge request), **relue par l'autre membre du binôme**.
- Avant de demander une revue :
  - `uv run pytest` passe, y compris `tests/test_confidentialite.py` ;
  - les notebooks sont **sans sorties** (`uv run jupyter nbconvert --clear-output --inplace notebooks/*.ipynb`) ;
  - la documentation (`docs/`, `README.md`) est à jour ;
  - aucune performance n'est annoncée sans expérience réellement exécutée.
- La revue porte notamment sur :
  - le respect des consignes du formateur ;
  - l'absence de fuite temporelle ;
  - l'absence de données dans le diff.

## 5. Confidentialité : aucune donnée métier dans Git

Les données du CTB sont **pseudonymisées, pas anonymes**.

- **Interdit dans un commit :**
  - les CSV métier ou de référentiels, et les données Bronze, Silver ou Gold ;
  - les modèles entraînés et les rapports générés ;
  - les documents du formateur ;
  - les sorties de notebook ;
  - les identifiants pseudonymisés (`B_…`, `A_…`, `P_…`, `O_…`) et les alias d'associations ;
  - les fichiers `.env`, clés et mots de passe.
- Le `.gitignore` exclut ces fichiers, mais **ne suffit pas** : relire chaque diff avant de commiter.
- Si une donnée est commitée par erreur, **ne pas pousser**, et prévenir immédiatement le binôme. Si elle a déjà été poussée, prévenir aussi le formateur : il faudra réécrire l'historique d'un commun accord et rendre la donnée inaccessible sur la plateforme.
- Les données s'échangent **uniquement** par le canal autorisé par la formation.

## 6. Historique partagé

- **Interdiction des `git push --force`** (et de `--force-with-lease`) sur une branche partagée, et a fortiori sur `main`, **sans accord préalable** du binôme.
- On ne réécrit pas (`rebase`, `commit --amend`, `reset`) des commits déjà poussés sans accord.
- En cas de conflit, on le résout localement, on relance les tests, puis on pousse normalement.

## 7. Environnement

- Les dépendances se gèrent uniquement avec **uv** : `uv add <paquet>` (ou `uv add --dev`), puis on commite `pyproject.toml` **et** `uv.lock` ensemble.
- Toute nouvelle dépendance est justifiée dans la demande de fusion.
- Après un `git pull` qui modifie `uv.lock` : `uv sync --locked`.
