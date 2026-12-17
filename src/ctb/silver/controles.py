"""Contrôles qualité Silver (bloquants, majeurs, mineurs, informatifs).

Les gravités, les résultats et la règle de statut sont ceux de Bronze
(``ctb.bronze.controles``) : un contrôle bloquant en échec empêche la
publication du lot ; un contrôle majeur le publie « VALIDE_AVEC_RESERVES ».
"""

from __future__ import annotations

import json

import pandas as pd

from ctb.bronze import controles as ctl
from ctb.bronze.catalogue import ANOMALIES_CONNUES, CATALOGUE_CTB, PERIMETRE_HORS

from .config import CONFIGURATION_REGLES, SEPARATEUR_ENSEMBLE
from .lecture import REFERENTIELS_UTILES, LotBronze
from .schemas import DTYPES, TABLES
from .transformations import ResultatTransformation

R = ctl.ResultatControle


def _c(identifiant, libelle, gravite, conforme, message, fichier=None, observe=None, attendu=None) -> R:
    return R(identifiant, libelle, gravite, ctl.CONFORME if conforme else ctl.NON_CONFORME, message, fichier,
             observe, attendu)


def _en_texte(serie: pd.Series) -> pd.Series:
    """Représentation texte d'une colonne Silver, comparable à la valeur Bronze (NA → "")."""
    if str(serie.dtype) == "Int64":
        return serie.map(lambda v: "" if pd.isna(v) else str(int(v)))
    return serie.astype("string").fillna("").astype(str)


# =============================================================================
def controler_schemas_et_types(tables: dict[str, pd.DataFrame]) -> list[R]:
    resultats = []
    for nom, table in TABLES.items():
        df = tables[nom]
        conforme_colonnes = list(df.columns) == table.noms_colonnes
        types_attendus = {c.nom: DTYPES[c.type_logique] for c in table.colonnes}
        types_ko = [c for c, t in types_attendus.items() if c in df and str(df[c].dtype) != t]
        resultats.append(_c("SIL-SCHEMA", "Colonnes et types conformes au schéma", ctl.BLOQUANT,
                            conforme_colonnes and not types_ko,
                            "Conforme" if conforme_colonnes and not types_ko
                            else f"Écart de schéma : types {types_ko}", nom))
        nuls = {c.nom: int(df[c.nom].isna().sum()) for c in table.colonnes if not c.nullable}
        nuls = {k: v for k, v in nuls.items() if v}
        resultats.append(_c("SIL-NON-NUL", "Aucune valeur absente dans les colonnes obligatoires", ctl.BLOQUANT,
                            not nuls, "Aucune" if not nuls else f"Valeurs absentes : {nuls}", nom, nuls or None))
        hors_domaine = {}
        for colonne in table.colonnes:
            if colonne.domaine is None:
                continue
            valeurs = set(df[colonne.nom].dropna().unique()) - set(colonne.domaine)
            if valeurs:
                hors_domaine[colonne.nom] = sorted(valeurs)[:5]
        resultats.append(_c("SIL-DOMAINE", "Modalités dans le domaine déclaré", ctl.MAJEUR, not hors_domaine,
                            "Conforme" if not hors_domaine else f"Hors domaine : {hors_domaine}", nom,
                            hors_domaine or None))
    return resultats


def controler_cles(tables: dict[str, pd.DataFrame]) -> list[R]:
    """Unicité des clés primaires (dont RV-02) et intégrité référentielle (dont RV-03, RV-04)."""
    resultats = []
    for nom, table in TABLES.items():
        df = tables[nom]
        doublons = int(df.duplicated(list(table.cle_primaire)).sum())
        resultats.append(_c("SIL-PK", f"Clé primaire unique ({', '.join(table.cle_primaire)})", ctl.BLOQUANT,
                            doublons == 0, f"{doublons} doublon(s) de clé", nom, doublons, 0))
        for cle in table.cles_etrangeres:
            source = df[df[cle.condition].fillna(False).astype(bool)] if cle.condition else df
            cible = tables[cle.table_cible][list(cle.colonnes_cible)]
            jointure = source[list(cle.colonnes)].merge(
                cible.drop_duplicates(), how="left", left_on=list(cle.colonnes),
                right_on=list(cle.colonnes_cible), indicator=True)
            orphelins = int((jointure["_merge"] == "left_only").sum())
            resultats.append(_c("SIL-FK", f"{nom}.{','.join(cle.colonnes)} → {cle.table_cible}", cle.gravite,
                                orphelins == 0, f"{orphelins} référence(s) orpheline(s)", nom, orphelins, 0))
    return resultats


def controler_reconciliation(resultat: ResultatTransformation) -> tuple[list[R], list[dict]]:
    """Volumes Bronze → Silver : aucune ligne perdue ni ajoutée sans explication."""
    resultats, tableau = [], []
    correspondances = {**{n: c for n, c in REFERENTIELS_UTILES.items()},
                       "benevoles": "benevoles.csv", "associations": "associations.csv",
                       "postes": "postes.csv", "orientations": "orientations.csv"}
    for nom, chemin in correspondances.items():
        avant, apres = len(resultat.sources[chemin]), len(resultat.tables[nom])
        tableau.append({"table_silver": nom, "source_bronze": chemin, "lignes_bronze": avant,
                        "lignes_silver": apres, "ecart": apres - avant,
                        "explication": "aucune ligne supprimée ni ajoutée" if avant == apres else "ÉCART NON EXPLIQUÉ"})
        resultats.append(_c("SIL-VOLUME", "Volume Silver = volume Bronze (aucune perte)", ctl.BLOQUANT,
                            avant == apres, f"{avant} → {apres}", nom, apres, avant))
    for nom, (chemin, colonne) in {"benevoles_types_souhaites": ("benevoles.csv", "types_souhaites"),
                                   "benevoles_modes_souhaites": ("benevoles.csv", "modes_souhaites"),
                                   "postes_publics": ("postes.csv", "publics_codes")}.items():
        champ = resultat.sources[chemin][colonne]
        jetons = int(champ.map(lambda v: len([j for j in v.split(SEPARATEUR_ENSEMBLE) if j])).sum())
        constat = resultat.constats[nom]
        attendu = jetons - constat["doublons_internes"]
        apres = len(resultat.tables[nom])
        tableau.append({"table_silver": nom, "source_bronze": f"{chemin}:{colonne}",
                        "lignes_bronze": len(champ), "lignes_silver": apres, "ecart": apres - len(champ),
                        "explication": f"éclatement : {jetons} codes non vides, {constat['doublons_internes']} "
                                       f"doublon(s) interne(s) regroupé(s), {constat['jetons_vides']} jeton(s) vide(s)"})
        resultats.append(_c("SIL-VOLUME", "Liaison : une ligne par code distinct non vide", ctl.BLOQUANT,
                            apres == attendu, f"{apres} lignes pour {jetons} codes ({len(champ)} lignes sources)",
                            nom, apres, attendu))
    return resultats, tableau


def controler_liaisons(resultat: ResultatTransformation) -> list[R]:
    """Reconstruction sans perte des ensembles et codes inconnus (RV-04)."""
    resultats = []
    for nom, (chemin, colonne, cle, code) in {
        "benevoles_types_souhaites": ("benevoles.csv", "types_souhaites", "benevole_id", "type_code"),
        "benevoles_modes_souhaites": ("benevoles.csv", "modes_souhaites", "benevole_id", "mode_code"),
        "postes_publics": ("postes.csv", "publics_codes", "poste_id", "public_code"),
    }.items():
        source = resultat.sources[chemin]
        liaison = resultat.tables[nom]
        attendus = {i: frozenset(j for j in v.split(SEPARATEUR_ENSEMBLE) if j)
                    for i, v in zip(source[cle], source[colonne], strict=True)}
        reconstruits = liaison.groupby(cle)[code].agg(frozenset).to_dict()
        ecarts = sum(1 for i, ensemble in attendus.items() if reconstruits.get(i, frozenset()) != ensemble)
        resultats.append(_c("SIL-LIAISON-RECONSTRUCTION", "Ensembles reconstruits sans perte", ctl.BLOQUANT,
                            ecarts == 0, f"{ecarts} ensemble(s) différent(s) sur {len(attendus)}", nom, ecarts, 0))
        tries = sum(1 for v in source[colonne] if v.split(SEPARATEUR_ENSEMBLE) != sorted(v.split(SEPARATEUR_ENSEMBLE)))
        resultats.append(_c("SIL-ENSEMBLE-ORDRE", "Champs d'origine triés (information)", ctl.INFO, tries == 0,
                            f"{tries} champ(s) non trié(s) ; l'ordre d'origine reste dans la colonne source et "
                            "dans rang_source", nom, tries))
        inconnus = int((~liaison["code_reconnu"].astype(bool)).sum())
        resultats.append(_c("RV-04", "Codes élémentaires présents dans le référentiel", ctl.MAJEUR, inconnus == 0,
                            f"{inconnus} code(s) inconnu(s), lignes conservées et marquées", nom, inconnus, 0))
        constat = resultat.constats[nom]
        resultats.append(_c("SIL-ENSEMBLE-JETONS", "Aucun jeton vide ni doublon interne", ctl.MINEUR,
                            constat["jetons_vides"] == 0 and constat["doublons_internes"] == 0,
                            f"{constat['jetons_vides']} jeton(s) vide(s), {constat['doublons_internes']} doublon(s) "
                            "interne(s) (tracés par occurrences_source)", nom, constat))
    return resultats


def controler_valeurs_originales(resultat: ResultatTransformation) -> list[R]:
    """Chaque colonne d'origine (source: / renommee:) restitue exactement la valeur Bronze."""
    resultats = []
    correspondances = {**{n: c for n, c in REFERENTIELS_UTILES.items()},
                       "benevoles": "benevoles.csv", "associations": "associations.csv",
                       "postes": "postes.csv", "orientations": "orientations.csv"}
    for nom, chemin in correspondances.items():
        table = TABLES[nom]
        cle = table.cle_primaire[0]
        source = resultat.sources[chemin].set_index(cle)  # même nom de clé en Bronze et en Silver
        silver = resultat.tables[nom].set_index(cle)
        ecarts = {}
        for colonne in table.colonnes:
            if not colonne.origine.startswith(("source:", "renommee:")) or colonne.nom == cle:
                continue
            nom_source = colonne.origine.split(":", 1)[1]
            valeurs_silver = _en_texte(silver[colonne.nom]).reindex(source.index)
            differences = int((valeurs_silver != source[nom_source].astype(str)).sum())
            if differences:
                ecarts[colonne.nom] = differences
        resultats.append(_c("SIL-ORIGINAUX", "Valeurs d'origine conservées à l'identique", ctl.BLOQUANT,
                            not ecarts, "Toutes les colonnes d'origine sont identiques à Bronze" if not ecarts
                            else f"Valeurs modifiées : {ecarts}", nom, ecarts or None))
    return resultats


def controler_regles(resultat: ResultatTransformation) -> list[R]:
    """Recalcul indépendant des règles métier et contrôles RV-05, RV-06, formats, années."""
    t = resultat.tables
    b = t["benevoles"]
    resultats = []
    attendu_rm04 = (b["permis_conduire"] != "1") & (b["vehicule_personnel"] == "1")
    correct = bool((b["regle_rm04_appliquee"].astype(bool) == attendu_rm04).all()) and bool(
        ((b["autorisation_conduire_supposee"] == "oui_supposee_vehicule_declare") == attendu_rm04).all())
    resultats.append(_c("REGLE-RM04", "RM-04 appliquée exactement (véhicule déclaré sans permis déclaré)",
                        ctl.BLOQUANT, correct, f"{int(attendu_rm04.sum())} fiche(s) concernée(s) ; "
                        "permis et véhicule d'origine conservés", "benevoles", int(attendu_rm04.sum())))
    zero_lu_non = sum(int((t[n][c] == "non").sum()) for n in ("benevoles", "associations", "postes")
                      for c in t[n].columns if c.endswith("_lecture"))
    resultats.append(_c("REGLE-SE07", "Aucun 0 non documenté converti en « non » ni en manquant", ctl.BLOQUANT,
                        zero_lu_non == 0, "Le 0 est lu « non_ou_non_renseigne » ; valeur d'origine conservée",
                        observe=zero_lu_non))

    for nom, colonne, motif in (("postes", "type_code", r"\d{3}"), ("postes", "mode_code", r"\d{3}"),
                                ("associations", "domaine_code", r"D\d{2}"),
                                ("benevoles_types_souhaites", "type_code", r"\d{3}"),
                                ("benevoles_modes_souhaites", "mode_code", r"\d{3}"),
                                ("postes_publics", "public_code", r"\d{3}")):
        invalides = int((~t[nom][colonne].str.fullmatch(motif).fillna(False)).sum())
        resultats.append(_c("SIL-FORMAT-CODE", f"Format des codes {colonne} ({motif}), zéros initiaux préservés",
                            ctl.MAJEUR, invalides == 0, f"{invalides} code(s) hors format", nom, invalides, 0))

    minimum, maximum = CONFIGURATION_REGLES["annees"]["minimum"], CONFIGURATION_REGLES["annees"]["maximum"]
    for nom, colonne in (("benevoles", "annee_accueil"), ("orientations", "annee_orientation")):
        hors = int((~t[nom][colonne].between(minimum, maximum)).fillna(True).sum())
        resultats.append(_c("SIL-ANNEE", f"Années dans [{minimum} ; {maximum}]", ctl.MAJEUR, hors == 0,
                            f"{hors} année(s) hors plage ou non numérique(s)", nom, hors, 0))

    for nom, colonne, referentiel in (("postes", "type", "ref_types_poste"), ("postes", "mode", "ref_modes_benevolat"),
                                      ("associations", "domaine", "ref_domaines")):
        officiel = dict(zip(t[referentiel]["code"], t[referentiel]["libelle_officiel"], strict=True))
        ecarts = int((t[nom][f"{colonne}_libelle"] != t[nom][f"{colonne}_code"].map(officiel)).fillna(True).sum())
        resultats.append(_c("RV-05", f"{colonne}_libelle identique au libellé officiel (stricte)", ctl.MAJEUR,
                            ecarts == 0, f"{ecarts} divergence(s)", nom, ecarts, 0))
    for referentiel, utilises in (("ref_types_poste", set(t["postes"]["type_code"]) | set(t["benevoles_types_souhaites"]["type_code"])),
                                  ("ref_modes_benevolat", set(t["postes"]["mode_code"]) | set(t["benevoles_modes_souhaites"]["mode_code"])),
                                  ("ref_domaines", set(t["associations"]["domaine_code"])),
                                  ("ref_types_public", set(t["postes_publics"]["public_code"]))):
        inactifs = sorted(set(t[referentiel].loc[~t[referentiel]["est_actif"].astype(bool), "code"]) & utilises)
        resultats.append(_c("RV-06", "Codes utilisés actifs dans le référentiel", ctl.MINEUR, not inactifs,
                            f"Codes inactifs utilisés : {inactifs}" if inactifs else "Tous actifs", referentiel,
                            inactifs or None))
    concordance = int((~t["orientations"]["association_concorde_avec_poste"].astype(bool)).sum())
    resultats.append(_c("RM-14", "Association de l'orientation = association du poste", ctl.BLOQUANT,
                        concordance == 0, f"{concordance} discordance(s)", "orientations", concordance, 0))

    hors_perimetre = {s.cle_manifeste_officiel for s in CATALOGUE_CTB if s.perimetre == PERIMETRE_HORS}
    charges = {nom for nom in TABLES} | {chemin for chemin in resultat.sources}
    references = sorted(r for r in hors_perimetre if any(r in c for c in charges))
    resultats.append(_c("SE-06", "Aucun référentiel hors périmètre lu ni produit", ctl.BLOQUANT, not references,
                        "Aucun" if not references else f"Référentiels hors périmètre utilisés : {references}"))
    colonnes_interdites = [f"{n}.{c}" for n, tb in TABLES.items() for c in tb.noms_colonnes
                           if any(m in c for m in ("label", "cible", "negatif", "disponibilite"))]
    resultats.append(_c("SIL-PERIMETRE", "Aucun label, aucune cible ML, aucune disponibilité reconstruite",
                        ctl.BLOQUANT, not colonnes_interdites,
                        "Conforme" if not colonnes_interdites else f"Colonnes interdites : {colonnes_interdites}"))
    return resultats


def mesurer_anomalies(resultat: ResultatTransformation) -> dict[str, int]:
    """Anomalies connues, mesurées sur les tables Silver (signalées, non corrigées)."""
    t = resultat.tables
    o = t["orientations"]
    p = t["postes"]
    return {
        "ANO-ORI-MULTI-ASSO": len(o) - len(o[["benevole_id", "association_id"]].drop_duplicates()),
        "ANO-COH-PERMIS": int(t["benevoles"]["incoherence_permis_type_permis"].sum()),
        "ANO-COH-STATUT": int(p["statut_poste_1_association_0"].sum()),
        "ANO-POSTES-IDENTIQUES": int(p["groupe_caracteristiques_identiques"].notna().sum()
                                     - p["groupe_caracteristiques_identiques"].nunique()),
        "ANO-ESPACE-DOUBLE-POSTES": int(p["type_libelle"].str.contains("  ", regex=False).sum()),
    }


def controler_anomalies(resultat: ResultatTransformation, lot: LotBronze) -> list[R]:
    """Comparaison des anomalies mesurées en Silver avec celles tracées par Bronze (cohérence inter-couches)."""
    effectifs = mesurer_anomalies(resultat)
    rapport_bronze = {}
    chemin_rapport = lot.repertoire / "ingestion_report.json"
    if chemin_rapport.is_file():
        rapport = json.loads(chemin_rapport.read_text(encoding="utf-8"))
        rapport_bronze = {c["identifiant"]: c["observe"] for c in rapport.get("controles", [])
                          if c["identifiant"].startswith("ANO-")}
    resultats = []
    for anomalie in ANOMALIES_CONNUES:
        mesure = effectifs[anomalie.identifiant]
        bronze = rapport_bronze.get(anomalie.identifiant)
        resultats.append(_c(f"SIL-{anomalie.identifiant}", f"{anomalie.description} — signalée, non corrigée",
                            ctl.MINEUR, bronze is None or bronze == mesure,
                            f"{mesure} (Bronze : {bronze}) ; conservé et signalé, aucune correction",
                            observe=mesure, attendu=bronze))
    multi = len(resultat.tables["orientations"])
    resultats.append(_c("SIL-ORIENTATIONS-CONSERVEES", "Toutes les orientations conservées (multiples comprises)",
                        ctl.BLOQUANT, multi == len(resultat.sources["orientations.csv"]),
                        f"{multi} événements conservés, dont {effectifs['ANO-ORI-MULTI-ASSO']} orientations "
                        "supplémentaires vers une association déjà orientée", "orientations", multi))
    return resultats


def executer_controles(resultat: ResultatTransformation, lot: LotBronze) -> tuple[list[R], list[dict]]:
    controles = controler_schemas_et_types(resultat.tables)
    controles += controler_cles(resultat.tables)
    reconciliation_controles, reconciliation = controler_reconciliation(resultat)
    controles += reconciliation_controles
    controles += controler_liaisons(resultat)
    controles += controler_valeurs_originales(resultat)
    controles += controler_regles(resultat)
    controles += controler_anomalies(resultat, lot)
    return controles, reconciliation
