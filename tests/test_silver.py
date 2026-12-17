"""Tests de la couche Silver sur des lots Bronze **fictifs** (répertoires temporaires).

Seul ``test_silver_sur_le_lot_bronze_reel`` utilise les données réelles ; il est
ignoré si le lot Bronze de référence est absent et n'écrit que dans tmp_path.
"""

from __future__ import annotations

import dataclasses
import json
import os
import shutil
import subprocess
from pathlib import Path

import pandas as pd
import pytest
from conftest import CONTENUS_METIER, creer_lot_bronze_fictif

from ctb.bronze.controles import BLOQUANT, MAJEUR, NON_CONFORME, STATUT_VALIDE, STATUT_VALIDE_AVEC_RESERVES
from ctb.silver import (
    ISSUE_CREE,
    ISSUE_DEJA_PRESENT,
    ISSUE_REJETE,
    ORDRE_TABLES,
    TABLES,
    construire_silver,
    lire_table_silver,
)
from ctb.silver import manifeste as module_manifeste
from ctb.silver import pipeline as module_pipeline
from ctb.silver import regles
from ctb.silver.lecture import empreintes_repertoire, verifier_fiche_validation
from ctb.integrite import calculer_sha256

RACINE_PROJET = Path(__file__).resolve().parents[1]


# --- Outils -----------------------------------------------------------------
def construire(lot, silver: Path, **options):
    repertoire_bronze, identifiant = lot
    return construire_silver(repertoire_bronze, identifiant, silver, **options)


def echecs(resultat, identifiant=None, gravite=None):
    return [c for c in resultat.controles if c.resultat == NON_CONFORME
            and (identifiant is None or c.identifiant == identifiant)
            and (gravite is None or c.gravite == gravite)]


def lots_silver(repertoire: Path) -> list[Path]:
    return sorted(p for p in repertoire.iterdir() if p.is_dir() and p.name.startswith("silver_"))


def table(resultat, nom) -> pd.DataFrame:
    return lire_table_silver(resultat.repertoire_lot, nom)


@pytest.fixture
def silver(tmp_path) -> Path:
    return tmp_path / "silver"


@pytest.fixture
def resultat_nominal(lot_bronze_fictif, silver):
    return construire(lot_bronze_fictif, silver)


# --- Validation du lot Bronze -----------------------------------------------
def test_lot_bronze_valide_accepte(resultat_nominal):
    assert resultat_nominal.issue == ISSUE_CREE
    assert resultat_nominal.statut == STATUT_VALIDE, [c.identifiant for c in echecs(resultat_nominal)]
    assert resultat_nominal.identifiant.startswith("silver_")
    for nom in ORDRE_TABLES:
        assert (resultat_nominal.repertoire_lot / TABLES[nom].categorie / f"{nom}.csv").is_file()


def test_lot_bronze_inexistant_refuse(lot_bronze_fictif, silver):
    resultat = construire_silver(lot_bronze_fictif[0], "lot_0000000000000000", silver)
    assert resultat.issue == ISSUE_REJETE
    assert echecs(resultat, "BRZ-LOT-EXISTE", BLOQUANT)
    assert not lots_silver(silver)


def test_lot_bronze_altere_refuse(lot_bronze_fictif, silver):
    repertoire_bronze, identifiant = lot_bronze_fictif
    copie = repertoire_bronze / identifiant / "sources" / "postes.csv"
    os.chmod(copie, 0o666)
    copie.write_bytes(copie.read_bytes() + b"\n")
    resultat = construire(lot_bronze_fictif, silver)
    assert resultat.issue == ISSUE_REJETE
    assert [c.fichier for c in echecs(resultat, "BRZ-EMPREINTE-FICHIER")] == ["postes.csv"]


def test_lot_avec_reserves_refuse_sans_validation_humaine(tmp_path, silver):
    modifie = CONTENUS_METIER["benevoles.csv"] + b"B_t4,2026,001,001,0,0,0,0,31\r\n"
    lot = creer_lot_bronze_fictif(tmp_path, {"benevoles.csv": modifie}, references_alignees=False)
    statut_bronze = json.loads((lot[0] / lot[1] / "manifest.json").read_text(encoding="utf-8"))["statut_final"]
    assert statut_bronze == STATUT_VALIDE_AVEC_RESERVES
    refuse = construire(lot, silver)
    assert refuse.issue == ISSUE_REJETE and echecs(refuse, "BRZ-STATUT", BLOQUANT)

    fiche = tmp_path / f"{lot[1]}.md"
    fiche.write_text(f"# Validation de {lot[1]}\n\nRéserves examinées.\n", encoding="utf-8")
    sans_decision = construire(lot, silver, fiche_validation=fiche)
    assert sans_decision.issue == ISSUE_REJETE

    fiche.write_text(f"# Validation de {lot[1]}\n\n- Décision : accepté pour Silver\n", encoding="utf-8")
    accepte = construire(lot, silver, fiche_validation=fiche)
    assert accepte.issue == ISSUE_CREE
    assert accepte.manifeste["lot_bronze"]["validation_humaine"]["fiche"] == f"{lot[1]}.md"


LOT_A = "lot_0123456789abcdef"
LOT_B = "lot_fedcba9876543210"


@pytest.mark.parametrize("nom, contenu, attendu", [
    (f"{LOT_A}.md", f"Lot : {LOT_A}\n- Décision : accepté pour Silver\n", True),
    (f"{LOT_A}.md", f"Lot : {LOT_A}\n**Décision :** Acceptée\n", True),
    ("fiche.md", f"Lot : {LOT_A}\n- Décision : accepté\n", False),                      # nom ≠ lot
    (f"{LOT_B}.md", f"Lot : {LOT_A}\n- Décision : accepté\n", False),                  # fiche d'un autre lot
    (f"{LOT_A}.md", f"Lot : {LOT_B}\n- Décision : accepté\n", False),                  # cite un autre lot
    (f"{LOT_A}.md", f"Lots : {LOT_A}, {LOT_B}\n- Décision : accepté\n", False),        # plusieurs lots
    (f"{LOT_A}.md", f"Lot : {LOT_A}0\n- Décision : accepté\n", False),                 # identifiant prolongé
    (f"{LOT_A}.md", f"Lot : {LOT_A}\nRéserves examinées, rien à signaler.\n", False),  # décision absente
    (f"{LOT_A}.md", f"Lot : {LOT_A}\n- Décision : accepté / refusé\n", False),         # modèle non rempli
    (f"{LOT_A}.md", f"Lot : {LOT_A}\n- Décision : refusé\n", False),
    (f"{LOT_A}.md", f"Lot : {LOT_A}\n- Décision : non accepté\n", False),
    (f"{LOT_A}.md", f"Lot : {LOT_A}\n- Décision : \n", False),                        # décision vide
    (f"{LOT_A}.md", f"Lot : {LOT_A}\n- Décision : accepté\n- Décision : refusé\n", False),  # contradictoire
])
def test_fiche_de_validation_humaine(tmp_path, nom, contenu, attendu):
    chemin = tmp_path / nom
    chemin.write_text(contenu, encoding="utf-8")
    accepte, raison = verifier_fiche_validation(chemin, LOT_A)
    assert accepte is attendu, raison


def test_fiche_absente_refusee(tmp_path):
    assert verifier_fiche_validation(tmp_path / f"{LOT_A}.md", LOT_A)[0] is False


def test_silver_ne_lit_jamais_les_sources_de_datas(lot_bronze_fictif, silver):
    """Les CSV à la racine de datas/ peuvent disparaître : Silver ne lit que le lot Bronze."""
    racine_datas = lot_bronze_fictif[0].parent
    for nom in ("benevoles.csv", "associations.csv", "postes.csv", "orientations.csv"):
        (racine_datas / nom).unlink()
    shutil.rmtree(racine_datas / "parametres_ctb")
    resultat = construire(lot_bronze_fictif, silver)
    assert resultat.issue == ISSUE_CREE and resultat.statut == STATUT_VALIDE


# --- Typage, codes, valeurs inconnues ---------------------------------------
def test_typage_des_codes_et_zeros_initiaux(resultat_nominal):
    postes = table(resultat_nominal, "postes")
    assert str(postes["type_code"].dtype) == "string"
    assert set(postes["type_code"]) == {"007", "002"}
    assert set(postes["mode_code"]) == {"001"}
    liaison = table(resultat_nominal, "benevoles_types_souhaites")
    assert set(liaison["type_code"]) == {"001", "002", "007"}
    benevoles = table(resultat_nominal, "benevoles")
    assert str(benevoles["annee_accueil"].dtype) == "Int64"
    assert set(benevoles["annee_accueil"]) == {2024, 2025}


def test_valeurs_inconnues_et_sentinelles(resultat_nominal):
    benevoles = table(resultat_nominal, "benevoles").set_index("benevole_id")
    assert benevoles.loc["B_t2", "zone_residence"] == "inconnue_ou_hors31"
    assert benevoles.loc["B_t2", "zone_residence_statut"] == "sentinelle"
    assert benevoles.loc["B_t1", "type_permis_statut"] == "ambigue"      # type_permis = 0
    assert benevoles.loc["B_t2", "type_permis_statut"] == "renseignee"   # code 1, non documenté
    associations = table(resultat_nominal, "associations").set_index("association_id")
    assert associations.loc["A_t1", "taille_salaries"] == "0"
    assert associations.loc["A_t1", "taille_salaries_statut"] == "ambigue"


def test_lecture_des_booleens_sans_interpreter_le_zero(resultat_nominal):
    benevoles = table(resultat_nominal, "benevoles").set_index("benevole_id")
    assert benevoles.loc["B_t3", "vehicule_personnel"] == "0"
    assert benevoles.loc["B_t3", "vehicule_personnel_lecture"] == "non_ou_non_renseigne"
    assert benevoles.loc["B_t1", "permis_conduire_lecture"] == "oui"
    for nom in ("benevoles", "associations", "postes"):
        df = table(resultat_nominal, nom)
        for colonne in [c for c in df.columns if c.endswith("_lecture")]:
            assert not (df[colonne] == "non").any()
            assert df[colonne].notna().all()
    ref = table(resultat_nominal, "ref_types_poste")
    assert str(ref["est_actif"].dtype) == "boolean" and ref["est_actif"].all()


def test_lire_binaire_valeurs_invalides_et_absentes():
    lecture = regles.lire_binaire(pd.Series(["1", "0", "", "2"]))
    assert lecture.tolist() == ["oui", "non_ou_non_renseigne", "absente", "invalide"]


# --- Règles métier ----------------------------------------------------------
def test_regle_rm04_permis_vehicule(resultat_nominal):
    b = table(resultat_nominal, "benevoles").set_index("benevole_id")
    # B_t1 : permis 1, véhicule 1 ; B_t2 : permis 0, véhicule 1 ; B_t3 : permis 0, véhicule 0
    assert b.loc["B_t1", "autorisation_conduire_supposee"] == "oui_permis_declare"
    assert not b.loc["B_t1", "regle_rm04_appliquee"]
    assert b.loc["B_t2", "autorisation_conduire_supposee"] == "oui_supposee_vehicule_declare"
    assert b.loc["B_t2", "regle_rm04_appliquee"]
    assert b.loc["B_t3", "autorisation_conduire_supposee"] == "non_etablie"
    # Valeurs déclarées d'origine conservées
    assert b.loc["B_t2", "permis_conduire"] == "0" and b.loc["B_t2", "vehicule_personnel"] == "1"


def test_incoherence_permis_type_distincte_de_rm04(resultat_nominal):
    b = table(resultat_nominal, "benevoles").set_index("benevole_id")
    assert b.loc["B_t2", "incoherence_permis_type_permis"]          # permis 0, type 1
    assert not b.loc["B_t1", "incoherence_permis_type_permis"]      # permis 1, type 0
    assert b.loc["B_t2", "type_permis"] == "1"                      # non corrigé


def test_conservation_des_valeurs_originales(resultat_nominal):
    ref = table(resultat_nominal, "ref_types_poste").set_index("code")
    assert ref.loc["002", "libelle_officiel"] == "ACCUEIL-PERMANENCE  dans les associations"
    assert ref.loc["002", "libelle_affichage"] == "ACCUEIL-PERMANENCE dans les associations"
    postes = table(resultat_nominal, "postes").set_index("poste_id")
    assert postes.loc["P_t2", "type_libelle"] == "ACCUEIL-PERMANENCE  dans les associations"
    assert postes.loc["P_t2", "statut_au_dump"] == "1"
    assert not echecs(resultat_nominal, "SIL-ORIGINAUX")


def test_controle_des_originaux_detecte_une_alteration(lot_bronze_fictif, silver, monkeypatch):
    original = module_pipeline.transformer

    def transformer_fautif(lot):
        resultat = original(lot)
        resultat.tables["benevoles"].loc[0, "type_permis"] = "9"
        return resultat

    monkeypatch.setattr(module_pipeline, "transformer", transformer_fautif)
    resultat = construire(lot_bronze_fictif, silver)
    assert resultat.issue == ISSUE_REJETE
    assert echecs(resultat, "SIL-ORIGINAUX", BLOQUANT)


# --- Ensembles et liaisons --------------------------------------------------
def test_eclatement_des_champs_multivalues():
    df = pd.DataFrame({"id": ["X", "Y", "Z"], "champ": ["001|001|007", "001||999", ""]})
    liaison, constat = regles.eclater_ensemble(df, "id", "champ", "code", {"001", "007"})
    lignes = {(r.id, r.code): (r.rang_source, r.occurrences_source, r.code_reconnu)
              for r in liaison.itertuples()}
    assert lignes == {("X", "001"): (1, 2, True), ("X", "007"): (3, 1, True),
                      ("Y", "001"): (1, 1, True), ("Y", "999"): (3, 1, False)}
    assert constat == {"jetons_vides": 2, "doublons_internes": 1}


def test_integrite_des_tables_de_liaison(resultat_nominal):
    liaison = table(resultat_nominal, "benevoles_modes_souhaites")
    assert len(liaison) == 4   # 001 | 001,004 | 001
    reconstruit = liaison.groupby("benevole_id")["mode_code"].agg(lambda s: "|".join(sorted(s))).to_dict()
    benevoles = table(resultat_nominal, "benevoles").set_index("benevole_id")
    assert reconstruit == benevoles["modes_souhaites"].to_dict()
    publics = table(resultat_nominal, "postes_publics")
    assert len(publics) == 5 and publics["code_reconnu"].all()
    assert not echecs(resultat_nominal, "SIL-FK") and not echecs(resultat_nominal, "SIL-LIAISON-RECONSTRUCTION")


def test_code_inconnu_conserve_et_signale(tmp_path, silver):
    modifie = CONTENUS_METIER["benevoles.csv"].replace(b"B_t3,2025,002,", b"B_t3,2025,002|099,")
    lot = creer_lot_bronze_fictif(tmp_path, {"benevoles.csv": modifie})
    resultat = construire(lot, silver)
    assert resultat.issue == ISSUE_CREE and resultat.statut == STATUT_VALIDE_AVEC_RESERVES
    assert echecs(resultat, "RV-04", MAJEUR)
    liaison = table(resultat, "benevoles_types_souhaites")
    ligne = liaison[(liaison["benevole_id"] == "B_t3") & (liaison["type_code"] == "099")]
    assert len(ligne) == 1 and not ligne["code_reconnu"].iloc[0]


# --- Orientations et postes -------------------------------------------------
def test_orientations_multiples_conservees(resultat_nominal):
    orientations = table(resultat_nominal, "orientations")
    assert len(orientations) == 4
    vers_a_t2 = orientations[(orientations["benevole_id"] == "B_t2") & (orientations["association_id"] == "A_t2")]
    assert len(vers_a_t2) == 2 and vers_a_t2["poste_id"].nunique() == 2
    assert orientations["association_concorde_avec_poste"].all()
    assert not any(m in c for c in orientations.columns for m in ("label", "cible", "negatif"))


def test_postes_identiques_conserves_et_signales(resultat_nominal):
    postes = table(resultat_nominal, "postes").set_index("poste_id")
    assert len(postes) == 3
    assert postes.loc["P_t2", "groupe_caracteristiques_identiques"] == postes.loc["P_t3",
                                                                                  "groupe_caracteristiques_identiques"]
    assert postes.loc["P_t2", "taille_groupe_caracteristiques_identiques"] == 2
    assert pd.isna(postes.loc["P_t1", "groupe_caracteristiques_identiques"])
    assert postes.loc["P_t2", "statut_poste_1_association_0"]   # A_t2 au statut 0 : signalé, non corrigé


# --- Référentiels -----------------------------------------------------------
def test_conformite_des_referentiels(resultat_nominal):
    ref = table(resultat_nominal, "ref_types_poste").set_index("code")
    assert ref.loc["007", "id_source"] == "2"   # l'id interne ne suit pas l'ordre des codes : jointure par code
    postes = table(resultat_nominal, "postes").set_index("poste_id")
    assert postes.loc["P_t1", "type_libelle_affichage"] == "TRI-DISTRIBUTION"
    modes = table(resultat_nominal, "ref_modes_benevolat").set_index("code")
    assert modes.loc["001", "famille_mode"] == "mode_de_poste"
    assert modes.loc["004", "famille_mode"] == "disponibilite_ponctuelle"
    publics = table(resultat_nominal, "ref_types_public").set_index("code")
    assert publics.loc["005", "description"] == "handicapé"   # description ambiguë conservée telle quelle
    assert pd.isna(publics.loc["001", "description"])
    assert set(TABLES) == set(ORDRE_TABLES) and not any(
        r in n for n in TABLES for r in ("tranches_age", "situation_sociale", "niveau_etude",
                                         "categorie_professionnelle", "prescripteur"))
    for code in ("004", "015"):
        assert regles.famille_mode(code) == "disponibilite_ponctuelle"
    assert regles.famille_mode("016") == "autre_non_documente"


# --- Manifeste, idempotence, versions ---------------------------------------
def test_generation_du_manifeste(resultat_nominal, lot_bronze_fictif):
    m = json.loads((resultat_nominal.repertoire_lot / "manifest.json").read_text(encoding="utf-8"))
    assert m["identifiant_silver"] == resultat_nominal.identifiant
    assert m["lot_bronze"]["identifiant"] == lot_bronze_fictif[1]
    assert m["statut_final"] == STATUT_VALIDE
    assert set(m["empreinte_identite"]["composantes"]) == {
        "lot_bronze_empreinte_contenu", "version_transformations", "version_schemas",
        "empreinte_configuration_regles"}
    assert len(m["entrees"]) == 9 and len(m["sorties"]) == 11
    for sortie in m["sorties"]:
        assert calculer_sha256(resultat_nominal.repertoire_lot / sortie["chemin"]) == sortie["sha256"]
    assert set(m["schemas"]) == set(ORDRE_TABLES)
    assert m["regles_appliquees"] and m["reconciliation"] and m["versions"]["pandas"]
    assert "git" in m["environnement"]
    rapport = json.loads((resultat_nominal.repertoire_lot / "quality_report.json").read_text(encoding="utf-8"))
    assert rapport["statut_global"] == STATUT_VALIDE and rapport["lot_bronze"] == lot_bronze_fictif[1]
    assert any(a["identifiant"] == "SIL-ANO-ORI-MULTI-ASSO" for a in rapport["anomalies"])


def test_idempotence(lot_bronze_fictif, silver):
    premier = construire(lot_bronze_fictif, silver)
    date = (premier.repertoire_lot / "manifest.json").stat().st_mtime_ns
    second = construire(lot_bronze_fictif, silver)
    assert second.issue == ISSUE_DEJA_PRESENT and second.identifiant == premier.identifiant
    assert lots_silver(silver) == [premier.repertoire_lot]
    assert (premier.repertoire_lot / "manifest.json").stat().st_mtime_ns == date


def test_changement_de_version_des_transformations(lot_bronze_fictif, silver, monkeypatch):
    premier = construire(lot_bronze_fictif, silver)
    monkeypatch.setattr(module_manifeste, "VERSION_TRANSFORMATIONS", "9.9.9")
    second = construire(lot_bronze_fictif, silver)
    assert second.issue == ISSUE_CREE and second.identifiant != premier.identifiant
    assert len(lots_silver(silver)) == 2 and premier.repertoire_lot.is_dir()


def test_transformation_modifiee_sans_nouvelle_version_refusee(lot_bronze_fictif, silver, monkeypatch):
    premier = construire(lot_bronze_fictif, silver)
    empreintes = empreintes_repertoire(premier.repertoire_lot)
    monkeypatch.setattr(regles, "normaliser_libelle", lambda libelle: libelle.lower())
    second = construire(lot_bronze_fictif, silver)
    assert second.issue == ISSUE_REJETE and echecs(second, "SIL-LOT-EXISTANT", BLOQUANT)
    assert empreintes_repertoire(premier.repertoire_lot) == empreintes   # rien n'est réécrit


def test_schema_modifie_sans_nouvelle_version_refuse(lot_bronze_fictif, silver, monkeypatch):
    """Seule la description du schéma change (sorties CSV identiques) : détecté via le manifeste."""
    premier = construire(lot_bronze_fictif, silver)
    tables_modifiees = dict(module_manifeste.TABLES)
    tables_modifiees["benevoles"] = dataclasses.replace(tables_modifiees["benevoles"], grain="autre grain")
    monkeypatch.setattr(module_manifeste, "TABLES", tables_modifiees)
    second = construire(lot_bronze_fictif, silver)
    assert second.issue == ISSUE_REJETE
    assert any("schemas" in d for d in echecs(second, "SIL-LOT-EXISTANT")[0].observe)
    assert lots_silver(silver) == [premier.repertoire_lot]


def test_metadonnees_du_manifeste_modifiees_sans_nouvelle_version_refusees(lot_bronze_fictif, silver, monkeypatch):
    construire(lot_bronze_fictif, silver)
    original = module_manifeste.regles_appliquees
    monkeypatch.setattr(module_manifeste, "regles_appliquees",
                        lambda tables: [*original(tables), {"id": "X", "regle": "nouvelle règle"}])
    second = construire(lot_bronze_fictif, silver)
    assert second.issue == ISSUE_REJETE
    assert any("regles_appliquees" in d for d in echecs(second, "SIL-LOT-EXISTANT")[0].observe)
    monkeypatch.setattr(module_manifeste, "VERSION_SCHEMA_MANIFESTE", "9.9.9")
    monkeypatch.setattr(module_manifeste, "regles_appliquees", original)
    assert construire(lot_bronze_fictif, silver).issue == ISSUE_REJETE


def test_configuration_modifiee_donne_un_nouveau_lot(lot_bronze_fictif, silver, monkeypatch):
    premier = construire(lot_bronze_fictif, silver)
    monkeypatch.setattr(module_manifeste, "empreinte_configuration", lambda: "0" * 64)
    second = construire(lot_bronze_fictif, silver)
    assert second.issue == ISSUE_CREE and second.identifiant != premier.identifiant


def test_code_modifie_sans_effet_signale_sans_bloquer(lot_bronze_fictif, silver, monkeypatch):
    """Limite assumée : un changement de code sans effet sur les sorties ni le manifeste réutilise le lot."""
    premier = construire(lot_bronze_fictif, silver)
    monkeypatch.setattr(module_manifeste, "empreinte_code_silver", lambda: "f" * 64)
    second = construire(lot_bronze_fictif, silver)
    assert second.issue == ISSUE_DEJA_PRESENT and second.identifiant == premier.identifiant
    signal = [c for c in second.controles if c.identifiant == "SIL-CODE-MODIFIE"]
    assert len(signal) == 1 and signal[0].resultat == NON_CONFORME and signal[0].gravite == "information"


def test_bronze_non_modifie(lot_bronze_fictif, silver):
    repertoire_bronze, identifiant = lot_bronze_fictif
    avant = empreintes_repertoire(repertoire_bronze / identifiant)
    resultat = construire(lot_bronze_fictif, silver)
    construire(lot_bronze_fictif, silver)
    assert empreintes_repertoire(repertoire_bronze / identifiant) == avant
    assert not echecs(resultat, "BRZ-INTACT")


def test_echec_d_ecriture_sans_lot_partiel(lot_bronze_fictif, silver, monkeypatch):
    def ecriture_impossible(chemin, contenu):
        raise OSError("écriture impossible (simulée)")

    monkeypatch.setattr(module_pipeline, "ecrire_json", ecriture_impossible)
    resultat = construire(lot_bronze_fictif, silver)
    assert resultat.issue == ISSUE_REJETE and echecs(resultat, "SIL-FINALISATION", BLOQUANT)
    assert not lots_silver(silver)
    assert not [p for p in silver.iterdir() if p.name.startswith(".tmp_")]


# --- Confidentialité Git ----------------------------------------------------
@pytest.mark.parametrize("chemin", [
    "datas/silver/silver_0123456789abcdef/tables/benevoles.csv",
    "datas/silver/silver_0123456789abcdef/liaisons/postes_publics.csv",
    "datas/silver/silver_0123456789abcdef/referentiels/ref_domaines.csv",
    "datas/silver/silver_0123456789abcdef/manifest.json",
    "datas/silver/silver_0123456789abcdef/quality_report.json",
    "datas/silver/registre_silver.jsonl",
    "datas/silver/_echecs/echec_20261217T000000Z_sans_identifiant_abc123.json",
    "datas/silver/.tmp_silver_0123456789abcdef_abcd1234/manifest.json",
])
def test_donnees_silver_exclues_de_git(chemin):
    if shutil.which("git") is None or not (RACINE_PROJET / ".git").exists():
        pytest.skip("Git ou dépôt indisponible")
    assert subprocess.run(["git", "check-ignore", "-q", "--no-index", chemin], cwd=RACINE_PROJET).returncode == 0


# --- Données réelles (ignoré sans le lot Bronze de référence) ---------------
LOT_REEL = RACINE_PROJET / "datas" / "bronze" / "lot_b326805bebd8d8fd"


@pytest.mark.skipif(not (LOT_REEL / "manifest.json").is_file(), reason="lot Bronze de référence absent")
def test_silver_sur_le_lot_bronze_reel(tmp_path):
    avant = empreintes_repertoire(LOT_REEL)
    resultat = construire_silver(LOT_REEL.parent, LOT_REEL.name, tmp_path / "silver")
    assert resultat.statut == STATUT_VALIDE, [c.identifiant for c in echecs(resultat)]
    volumes = {s["table"]: s["lignes"] for s in resultat.manifeste["sorties"]}
    assert volumes == {"ref_types_poste": 20, "ref_modes_benevolat": 16, "ref_domaines": 20, "ref_types_public": 10,
                       "benevoles": 911, "associations": 158, "postes": 277, "orientations": 1749,
                       "benevoles_types_souhaites": 1548, "benevoles_modes_souhaites": 1301, "postes_publics": 355}
    anomalies = {c.identifiant: c.observe for c in resultat.controles if c.identifiant.startswith("SIL-ANO-")}
    assert anomalies == {"SIL-ANO-ORI-MULTI-ASSO": 44, "SIL-ANO-COH-PERMIS": 2, "SIL-ANO-COH-STATUT": 1,
                         "SIL-ANO-POSTES-IDENTIQUES": 17, "SIL-ANO-ESPACE-DOUBLE-POSTES": 40}
    assert next(c for c in resultat.controles if c.identifiant == "REGLE-RM04").observe == 16
    assert empreintes_repertoire(LOT_REEL) == avant
