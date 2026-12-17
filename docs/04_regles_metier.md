# 04 — Règles métier, hypothèses techniques et points à clarifier

**Source :** [`03_questions_reponses_metier.md`](03_questions_reponses_metier.md), cas d'usage et consignes du formateur.
**Version :** étape 02 bis — décembre 2026 (création à l'étape 01, compléments aux étapes 02 et 02 bis).

Ce document distingue trois catégories qui ne doivent **jamais** être confondues :

| Catégorie | Signification | Peut être codée comme règle ? |
|---|---|---|
| **A. Règle métier validée** | Confirmée explicitement par le CTB. | Oui. |
| **B. Hypothèse technique** | Choix de modélisation ou interprétation proposé par l'équipe projet, non validé par le métier. | Oui, mais nommée, justifiée, réversible et testée en sensibilité. |
| **C. Point à clarifier** | Information incertaine, manquante ou contradictoire. | Non : ne pas en faire une règle. |

---

## A. Règles métier validées

| Id | Règle | Conséquence pour le projet | Réf. |
|---|---|---|---|
| RM-01 | Aucun souhait (type, mode, domaine, public) n'est strictement éliminatoire. | Ces critères ne filtrent pas les candidats ; ils deviennent des **variables de classement**. | Q1 |
| RM-02 | Une correspondance avec un souhait exprimé est un avantage dans le classement. | Créer des variables de correspondance bénévole–mission ; elles doivent contribuer positivement au score de la référence métier. | Q2 |
| RM-03 | Permis et véhicule ne sont pas éliminatoires. | Pas de filtre sur `permis_requis` / `vehicule_requis` ; variables de classement et éléments d'explication uniquement. | Q3 |
| RM-04 | Un bénévole déclarant un véhicule est considéré autorisé à conduire, même si le permis est mal renseigné. **La donnée originale est conservée.** | En Silver : conserver les colonnes d'origine et ajouter une colonne **dérivée** distincte avec traçabilité de la règle : implémentée à l'étape 04 sous le nom `autorisation_conduire_supposee` (3 modalités) et `regle_rm04_appliquee` (doc 10 §6.1). | Q4 |
| RM-05 | Une mission future ou récurrente peut être proposée. | Une mission n'est pas écartée parce qu'elle est future ou récurrente. | Q5 |
| RM-06 | Une orientation enregistrée = proposition du conseiller **acceptée par le bénévole**. | C'est le **signal positif** d'apprentissage. | Q9 |
| RM-07 | Une orientation ne prouve pas le début d'une mission. | Ne jamais présenter le modèle comme prédisant un placement ; ne pas parler de « chance de placement ». | Q10 |
| RM-08 | Il n'existe ni historique fiable de disponibilité des missions, ni historique des propositions non retenues. | **Pas de négatifs fiables** : une association non orientée est « non observée ». Les métriques hors ligne portent cette limite. | Q7, Q8 |
| RM-09 | Le métier souhaite diversifier les associations proposées. | La liste de 3 à 5 contient des **associations distinctes** ; mesurer **couverture et concentration** en plus du classement. | Q12 |
| RM-10 | Critères de réussite : accord du bénévole, adéquation aux souhaits, couverture des associations. | Les métriques retenues doivent couvrir ces trois dimensions. | Q13 |
| RM-11 | Le conseiller s'appuie sur souhaits, proximité du siège, type de mission, public, activité et expertise. | Familles de variables candidates à étudier ; l'expertise humaine reste non modélisable et le conseiller garde la décision. | Q11 |

Règles issues du cas d'usage et des consignes (faits documentaires) :

| Id | Règle | Réf. |
|---|---|---|
| RM-12 | La sortie est une liste de **3 à 5 associations distinctes**, chacune avec une mission et une explication. | Cas d'usage §4, consignes |
| RM-13 | Une suggestion calculée n'est jamais une orientation confirmée ; aucun envoi automatique. | Cas d'usage §3 |
| RM-14 | `orientations.association_id` doit concorder avec l'association du poste. | Cas d'usage §6 |

---

## B. Hypothèses techniques (non validées par le métier)

| Id | Hypothèse | Justification | Comment la tester / la lever |
|---|---|---|---|
| HT-01 | Les identifiants et codes sont lus en texte pour préserver les zéros initiaux. | Les codes de référentiel peuvent commencer par `0`. | Contrôle en Silver : comparaison avec le brut Bronze. |
| HT-02 | Les souhaits séparés par `\|` sont traités comme des ensembles (encodage multi-étiquette). | Consignes §1 et §4. | Vérifier séparateurs, doublons et valeurs vides en EDA. |
| HT-03 | Les associations non orientées sont « non étiquetées » ; si on en échantillonne pour l'entraînement, ce sont des pseudo-négatifs. | RM-08. | Analyse de sensibilité au schéma d'échantillonnage. |
| HT-04 | Découpage temporel par `annee_orientation`, événements d'un même bénévole dans un même ensemble. | Prévention des fuites ; seule l'année est disponible. | À confronter aux effectifs par année lors de l'EDA. |
| HT-05 | `statut_actuel` n'est pas utilisé pour reconstituer l'historique de disponibilité. | Il décrit l'état au 9 octobre 2026. | Usage éventuel limité au filtrage de la **mise en service** (catalogue courant), à valider. |
| HT-06 | La zone (`31` / `inconnue_ou_hors31`) ne sert qu'en indicateur grossier, pas comme distance. | Consignes §4 : regroupe adresses manquantes et hors département. | — |
| HT-07 | Une orientation vers deux postes d'une même association = deux événements, mais une seule association dans une liste courte. | Consignes §2. | Dédupliquer au niveau association avant calcul des métriques. |
| HT-08 | Les attributs de préférences et de postes sont considérés stables dans le temps. | Cas d'usage §7 (« stables après instruction selon le métier »). | Non vérifiable avec les données ; limite à documenter. |
| HT-09 | Les référentiels extraits le 17/12/2026 s'appliquent aux données du 9/10/2026 et à la période 2022–2026. | Aucune divergence observée sur les codes utilisés ; le manifeste annonce « codes existants vérifiés ». | Confirmer avec le métier (PC-19) ; contrôler les codes à chaque ingestion (RV-03/04). |
| HT-10 | Les modes `004`–`015` sont des disponibilités ponctuelles : ils ne servent pas à calculer une « absence de correspondance » de mode avec un poste. | Référentiel `modes_benevolat` ; aucun poste ne porte ces modes. | Familles de modes à valider (PC-17). |

---

## C. Points restant à clarifier

| Id | Point | Pourquoi c'est incertain | Traitement provisoire |
|---|---|---|---|
| PC-01 | Sens d'une mission **sans date** (récurrente ?). | Le métier indique « peut-être récurrente, sans certitude » (Q6). De plus, aucune colonne de date de mission n'apparaît dans les en-têtes des CSV fournis. | Ne pas inférer la récurrence ; marquer « inconnu ». |
| PC-02 | **Mapping des codes** (type, mode, domaine, publics). | ✅ **Résolu (02 bis)** : référentiels `types_poste`, `modes_benevolat`, `domaines`, `types_public` fournis ; 100 % des codes reconnus, libellés identiques. | Utiliser les libellés officiels (`docs/08_referentiels_metier.md`). Restent non couverts : `type_permis`, tailles, zones, statuts (PC-11). |
| PC-03 | Existe-t-il une contrainte **réellement éliminatoire** ? | Aucune n'a été confirmée à ce stade. | Aucun filtre éliminatoire, hors contrôles techniques (poste existant, jointures valides). |
| PC-04 | **Lieu de mission** différent du siège. | Le conseiller utilise la proximité du siège (Q11), mais la donnée ne contient qu'une zone très grossière. | Proximité non mesurable finement ; à signaler comme limite. |
| PC-05 | Arbitrage **couverture vs fidélité** aux choix historiques. | Les deux sont des objectifs (Q12, Q13), potentiellement contradictoires. | Mesurer les deux ; faire arbitrer par le CTB après la baseline. |
| PC-06 | Pondération relative des souhaits (type, mode, domaine, public). | Non précisée. | Poids égaux dans la référence métier, à confirmer. |
| PC-07 | Fichier `verification.json` (empreintes et nombres de lignes). | ⚠️ **Partiellement résolu (02 bis)** : le manifeste fourni couvre les 11 référentiels (11/11 vérifiés), **pas** les 4 CSV principaux. | Empreintes projet pour les 4 CSV ; demander un manifeste les couvrant. |
| PC-08 | Mesure de l'**accord du bénévole** comme critère de réussite. | L'orientation l'enregistre, mais aucun questionnaire de satisfaction n'existe (Q14). | Prévoir la collecte future des retours (note, retraits motivés, ajouts). |

### Points ajoutés à l'étape 02 (issus de l'analyse exploratoire)

| Id | Point | Constat mesuré | Traitement provisoire |
|---|---|---|---|
| PC-09 | **Moment de saisie des souhaits** de type et de mode (avant, pendant ou après l'orientation ?). | Type souhaité respecté dans 99 % des orientations ; souhaits = types orientés pour 78,9 % des bénévoles. | Risque de **fuite** : conserver la variable, mais prévoir des évaluations avec et sans elle. |
| PC-10 | **Référentiel des modes souhaités** (`004`–`015` absents des postes). | ✅ **Résolu (02 bis)** : même référentiel `modes_benevolat` ; `004`–`015` = disponibilités pour activités ponctuelles en semaine / week-end ; aucun poste ne les porte. | Voir HT-10 et PC-17. |
| PC-11 | **Sens des valeurs** : `statut_actuel` 0/1, `type_permis` 0/1/2, `0` des tailles, `experience_benevolat_declaree = 0`. | 291 titulaires d'un permis ont `type_permis = 0`. | Aucune interprétation ; modalités conservées telles quelles. |
| PC-12 | **Qualité de `permis_requis` / `vehicule_requis`**. | 74 orientations sur 99 (poste exigeant un permis) et 84 sur 101 (véhicule) concernent des bénévoles qui n'en déclarent pas. | Variables de classement uniquement (RM-03). |
| PC-13 | **Postes identiques** hors identifiant. | 32 postes en 15 groupes. | Conservés et signalés. |
| PC-14 | Domaine **`ASSOCIATION PARTENAIRE`** (D19). | 7 associations, aucune orientation ; libellé confirmé par le référentiel, sans description. | Conservé comme domaine ; sens à confirmer. |

### Points ajoutés à l'étape 02 bis (référentiels)

| Id | Point | Constat mesuré | Traitement provisoire |
|---|---|---|---|
| PC-15 | Public `005` « Enfants-Adolescents », description « handicapé ». | 55 postes concernés. | Libellé officiel utilisé ; restriction éventuelle non appliquée. |
| PC-16 | Mode `016` « Coopérateur » (« Actionnaire de la coopérative »). | Non utilisé dans les données. | Ignoré ; à signaler s'il apparaît. |
| PC-17 | Rapprochement éventuel des disponibilités `004`–`015` avec des types de mission. | Aucune table de correspondance fournie. | Aucun rapprochement : ce serait une hypothèse non validée. |
| PC-18 | Export de la table de liaison des **mots clés** (disponibilités, bénéficiaires). | Référentiel fourni sans liaison. | Hors périmètre tant que non fourni et validé (confidentialité). |
| PC-19 | Validité temporelle des référentiels (extraits le 17/12/2026). | Aucun écart sur les codes utilisés. | Hypothèse HT-09. |

Référentiels **hors périmètre** (attributs personnels exclus de l'export, à ne pas réintroduire) : `categorie_professionnelle`, `niveau_etude`, `situation_sociale`, `tranches_age`, `prescripteur`.

Précisions apportées par l'EDA sur les points existants :

- **PC-01 :** l'absence de date est confirmée. Aucun des quatre CSV ne contient de date de poste ; la seule information temporelle est l'année (accueil, orientation). Le référentiel décrit le mode `001` « Poste Permanent » comme « Missions récurrentes » (247 postes sur 277). C'est un fait documenté, mais il ne permet pas de conclure qu'une mission sans date est récurrente.
- **PC-02 :** résolu à l'étape 02 bis. Les bénévoles n'ont toujours **aucune colonne de public souhaité**.
- **PC-07 :** les empreintes de référence du projet sont consignées dans `docs/06_rapport_qualite_donnees.md`. La vérification des référentiels figure dans `docs/08_referentiels_metier.md`.
