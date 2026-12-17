"""Tests de l'ingestion Bronze sur un jeu **fictif** (répertoires temporaires).

Seul ``test_ingestion_des_vraies_sources`` utilise les données réelles ; il est
ignoré si elles sont absentes (clone sans données) et n'écrit que dans un
répertoire temporaire.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from ctb.bronze import (
    CATALOGUE_CTB,
    ISSUE_CREE,
    ISSUE_DEJA_PRESENT,
    ISSUE_REJETE,
    NOM_MANIFESTE,
    NOM_RAPPORT,
    STATUT_REJETE,
    STATUT_VALIDE,
    STATUT_VALIDE_AVEC_RESERVES,
    calculer_empreinte_contenu,
    identifiant_depuis_empreinte,
    ingerer_bronze,
)
from ctb.bronze import ingestion as module_ingestion
from ctb.bronze.catalogue import ANOMALIES_CONNUES, CATEGORIES
from ctb.bronze.controles import BLOQUANT, NON_CONFORME
from ctb.bronze.ingestion import NOM_REGISTRE, PREFIXE_TEMPORAIRE, REPERTOIRE_ECHECS
from ctb.bronze.manifeste import valider_manifeste
from ctb.integrite import calculer_sha256

RACINE_PROJET = Path(__file__).resolve().parents[1]


# --- Outils -----------------------------------------------------------------
def ingerer(sources, bronze, **options):
    repertoire, catalogue = sources
    return ingerer_bronze(repertoire, bronze, catalogue=catalogue, **options)


def echecs(resultat, identifiant=None, gravite=None):
    return [c for c in resultat.controles if c.resultat == NON_CONFORME
            and (identifiant is None or c.identifiant == identifiant)
            and (gravite is None or c.gravite == gravite)]


def lots(bronze: Path) -> list[Path]:
    return sorted(p for p in bronze.iterdir() if p.is_dir() and p.name.startswith("lot_"))


def temporaires(bronze: Path) -> list[Path]:
    return [p for p in bronze.iterdir() if p.name.startswith(PREFIXE_TEMPORAIRE)]


def empreintes_et_dates(repertoire: Path) -> dict[str, tuple[str, int]]:
    return {p.relative_to(repertoire).as_posix(): (calculer_sha256(p), p.stat().st_mtime_ns)
            for p in sorted(repertoire.rglob("*")) if p.is_file() and "bronze" not in p.parts}


def rendre_modifiable(chemin: Path) -> None:
    os.chmod(chemin, 0o666)


# --- Empreintes et identifiant ----------------------------------------------
def test_calcul_empreinte_sha256(tmp_path):
    fichier = tmp_path / "abc.txt"
    fichier.write_bytes(b"abc")
    # Vecteur de test officiel FIPS 180-2 pour « abc »
    assert calculer_sha256(fichier) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert calculer_sha256(fichier) == hashlib.sha256(b"abc").hexdigest()


def test_identifiant_de_lot_stable_et_independant_de_l_ordre():
    couples = [("a.csv", "1" * 64), ("b/c.csv", "2" * 64)]
    empreinte = calculer_empreinte_contenu(couples)
    assert empreinte == calculer_empreinte_contenu(list(reversed(couples)))
    assert identifiant_depuis_empreinte(empreinte) == "lot_" + empreinte[:16]
    assert calculer_empreinte_contenu([("a.csv", "1" * 64), ("b/c.csv", "3" * 64)]) != empreinte
    assert calculer_empreinte_contenu([("a2.csv", "1" * 64), ("b/c.csv", "2" * 64)]) != empreinte
    with pytest.raises(ValueError):
        calculer_empreinte_contenu([("a.csv", "1" * 64), ("a.csv", "2" * 64)])


def test_identifiant_identique_pour_des_sources_identiques_dans_deux_repertoires(tmp_path):
    from conftest import creer_sources_fictives

    premier = creer_sources_fictives(tmp_path / "copie1")
    second = creer_sources_fictives(tmp_path / "copie2")
    r1 = ingerer(premier, tmp_path / "bronze1")
    r2 = ingerer(second, tmp_path / "bronze2")
    assert r1.identifiant_lot == r2.identifiant_lot is not None
    # L'identité du lot ne dépend pas de l'heure d'exécution
    assert r1.manifeste["empreinte_contenu_lot"] == r2.manifeste["empreinte_contenu_lot"]


# --- Ingestion nominale -----------------------------------------------------
def test_ingestion_nominale(sources_fictives, repertoire_bronze):
    resultat = ingerer(sources_fictives, repertoire_bronze)
    assert resultat.issue == ISSUE_CREE
    assert resultat.statut == STATUT_VALIDE
    assert resultat.repertoire_lot == repertoire_bronze / resultat.identifiant_lot
    assert (resultat.repertoire_lot / NOM_MANIFESTE).is_file()
    assert (resultat.repertoire_lot / NOM_RAPPORT).is_file()
    repertoire_sources, catalogue = sources_fictives
    for source in catalogue:
        copie = resultat.repertoire_lot / "sources" / source.chemin_relatif
        assert copie.is_file(), source.chemin_relatif
        assert copie.read_bytes() == (repertoire_sources / source.chemin_relatif).read_bytes()
    assert not temporaires(repertoire_bronze)
    assert not echecs(resultat, gravite=BLOQUANT)


def test_copies_en_lecture_seule(sources_fictives, repertoire_bronze):
    resultat = ingerer(sources_fictives, repertoire_bronze)
    copie = resultat.repertoire_lot / "sources" / "benevoles.csv"
    assert not os.access(copie, os.W_OK)


def test_arborescence_relative_preservee(sources_fictives, repertoire_bronze):
    resultat = ingerer(sources_fictives, repertoire_bronze)
    copies = sorted(p.relative_to(resultat.repertoire_lot / "sources").as_posix()
                    for p in (resultat.repertoire_lot / "sources").rglob("*") if p.is_file())
    assert copies == sorted(s.chemin_relatif for s in sources_fictives[1])
    assert len(copies) == 19


# --- Manifeste et rapport ---------------------------------------------------
def test_generation_du_manifeste(sources_fictives, repertoire_bronze):
    resultat = ingerer(sources_fictives, repertoire_bronze)
    manifeste = json.loads((resultat.repertoire_lot / NOM_MANIFESTE).read_text(encoding="utf-8"))
    assert valider_manifeste(manifeste, 19) == []
    assert manifeste["identifiant_lot"] == resultat.identifiant_lot
    assert manifeste["statut_final"] == STATUT_VALIDE
    assert manifeste["fourni"]["date_export_metier"]["valeur"] == "2026-10-09"
    assert manifeste["fourni"]["date_extraction_referentiels"]["valeur"] == "2026-12-17"
    assert manifeste["fourni"]["date_export_metier"]["attestee_dans_la_source_ingeree"] is True
    assert manifeste["observe"]["horodatage_ingestion_utc"].endswith("Z")
    assert manifeste["observe"]["environnement"]["python"]["version"]
    assert manifeste["non_disponible"]
    par_categorie = manifeste["resume"]["par_categorie"]
    assert set(par_categorie) == set(CATEGORIES)
    assert [par_categorie[c]["fichiers"] for c in
            ("donnees_metier", "referentiel", "document_associe")] == [4, 11, 4]
    fichiers = {f["chemin_relatif"]: f for f in manifeste["fichiers"]}
    assert fichiers["parametres_ctb/types_poste.csv"]["verification"]["nature"] == "conforme_officiel"
    assert fichiers["parametres_ctb/types_poste.csv"]["references"]["officielle"]["sha256"]
    # Les 4 CSV métier n'ont jamais d'empreinte « officielle »
    benevoles = fichiers["benevoles.csv"]
    assert benevoles["references"]["officielle"] is None
    assert benevoles["verification"]["nature"] == "conforme_reference_projet_non_officielle"
    assert benevoles["observe"]["lignes_donnees"] == 3
    assert fichiers["01_CTB_cas_usage.md"]["observe"]["lignes_donnees"] is None
    assert fichiers["parametres_ctb/tranches_age.csv"]["perimetre_usage"] == "hors_perimetre"


def test_generation_du_rapport(sources_fictives, repertoire_bronze):
    resultat = ingerer(sources_fictives, repertoire_bronze)
    rapport = json.loads((resultat.repertoire_lot / NOM_RAPPORT).read_text(encoding="utf-8"))
    assert rapport["statut_global"] == STATUT_VALIDE
    assert rapport["identifiant_lot"] == resultat.identifiant_lot
    assert rapport["nombre_controles"] == len(rapport["controles"]) > 50
    for controle in rapport["controles"]:
        assert {"identifiant", "gravite", "resultat", "message"} <= set(controle)
    identifiants = {c["identifiant"] for c in rapport["controles"]}
    assert {"SRC-PRESENCE", "SRC-LISIBLE", "SRC-TAILLE", "CSV-ENTETE", "CSV-VOLUME", "EMP-PROJET",
            "REF-OFFICIEL-EMPREINTE", "REF-OFFICIEL-LIGNES", "CPY-COPIE", "CPY-EMPREINTE",
            "SRC-STABILITE", "MAN-ECRITURE", "REL-CONC-ORI-POS-ASS"} <= identifiants
    assert {a.identifiant for a in ANOMALIES_CONNUES} <= identifiants


def test_anomalies_connues_tracees_sans_correction(sources_fictives, repertoire_bronze):
    resultat = ingerer(sources_fictives, repertoire_bronze)
    mesures = {c.identifiant: c.observe for c in resultat.controles if c.identifiant.startswith("ANO-")}
    assert mesures["ANO-ORI-MULTI-ASSO"] == 1      # deux orientations de B_t2 vers A_t2, conservées
    assert mesures["ANO-POSTES-IDENTIQUES"] == 1
    assert mesures["ANO-ESPACE-DOUBLE-POSTES"] == 2
    copie = (resultat.repertoire_lot / "sources" / "orientations.csv").read_bytes()
    assert copie.count(b"B_t2,") == 2              # aucune orientation multiple supprimée
    assert b"ACCUEIL-PERMANENCE  dans" in (resultat.repertoire_lot / "sources" / "postes.csv").read_bytes()


# --- Idempotence et changement de contenu -----------------------------------
def test_idempotence(sources_fictives, repertoire_bronze):
    premier = ingerer(sources_fictives, repertoire_bronze)
    manifeste_avant = (premier.repertoire_lot / NOM_MANIFESTE).read_bytes()
    date_avant = (premier.repertoire_lot / NOM_MANIFESTE).stat().st_mtime_ns
    second = ingerer(sources_fictives, repertoire_bronze)
    assert second.issue == ISSUE_DEJA_PRESENT
    assert second.identifiant_lot == premier.identifiant_lot
    assert lots(repertoire_bronze) == [premier.repertoire_lot]
    assert (premier.repertoire_lot / NOM_MANIFESTE).read_bytes() == manifeste_avant
    assert (premier.repertoire_lot / NOM_MANIFESTE).stat().st_mtime_ns == date_avant
    registre = (repertoire_bronze / NOM_REGISTRE).read_text(encoding="utf-8").splitlines()
    assert [json.loads(l)["issue"] for l in registre] == [ISSUE_CREE, ISSUE_DEJA_PRESENT]


def test_changement_de_contenu_cree_un_nouveau_lot(sources_fictives, repertoire_bronze):
    repertoire, catalogue = sources_fictives
    premier = ingerer(sources_fictives, repertoire_bronze)
    with (repertoire / "02_Consignes_feuille_de_route_ML.md").open("ab") as fichier:
        fichier.write(b"Ajout d'une ligne.\n")
    second = ingerer(sources_fictives, repertoire_bronze)
    assert second.issue == ISSUE_CREE
    assert second.identifiant_lot != premier.identifiant_lot
    assert len(lots(repertoire_bronze)) == 2
    assert premier.repertoire_lot.is_dir()  # l'ancien lot est conservé intact


def test_lot_existant_altere_non_reecrit(sources_fictives, repertoire_bronze):
    premier = ingerer(sources_fictives, repertoire_bronze)
    copie = premier.repertoire_lot / "sources" / "postes.csv"
    rendre_modifiable(copie)
    copie.write_bytes(b"altere")
    second = ingerer(sources_fictives, repertoire_bronze)
    assert second.issue == ISSUE_REJETE
    assert echecs(second, "LOT-EXISTANT", BLOQUANT)
    assert copie.read_bytes() == b"altere"  # pas d'écrasement silencieux


# --- Contrôles bloquants ----------------------------------------------------
def test_fichier_obligatoire_manquant(sources_fictives, repertoire_bronze):
    repertoire, _ = sources_fictives
    (repertoire / "postes.csv").unlink()
    resultat = ingerer(sources_fictives, repertoire_bronze)
    assert resultat.issue == ISSUE_REJETE and resultat.statut == STATUT_REJETE
    assert [c.fichier for c in echecs(resultat, "SRC-PRESENCE")] == ["postes.csv"]
    assert resultat.identifiant_lot is None
    assert not lots(repertoire_bronze) and not temporaires(repertoire_bronze)
    rapport_echec = json.loads(resultat.chemin_rapport.read_text(encoding="utf-8"))
    assert resultat.chemin_rapport.parent.name == REPERTOIRE_ECHECS
    assert rapport_echec["statut_global"] == STATUT_REJETE


def test_empreinte_officielle_incorrecte(sources_fictives, repertoire_bronze):
    repertoire, _ = sources_fictives
    chemin = repertoire / "parametres_ctb" / "verification.json"
    manifeste = json.loads(chemin.read_text(encoding="utf-8"))
    manifeste["tables"]["domaines"]["sha256"] = "f" * 64
    chemin.write_text(json.dumps(manifeste), encoding="utf-8")
    resultat = ingerer(sources_fictives, repertoire_bronze)
    assert resultat.issue == ISSUE_REJETE
    assert [c.fichier for c in echecs(resultat, "REF-OFFICIEL-EMPREINTE")] == ["parametres_ctb/domaines.csv"]
    assert not lots(repertoire_bronze)


def test_referentiel_altere_detecte(sources_fictives, repertoire_bronze):
    repertoire, _ = sources_fictives
    with (repertoire / "parametres_ctb" / "types_poste.csv").open("ab") as fichier:
        fichier.write(b"3,003,Ajout,,1\r\n")
    resultat = ingerer(sources_fictives, repertoire_bronze)
    assert resultat.issue == ISSUE_REJETE
    assert {c.identifiant for c in echecs(resultat, gravite=BLOQUANT)} == {
        "REF-OFFICIEL-EMPREINTE", "REF-OFFICIEL-LIGNES"}


def test_difference_entre_source_et_copie(sources_fictives, repertoire_bronze):
    def copie_corrompue(source: Path, destination: Path) -> None:
        contenu = source.read_bytes()
        destination.write_bytes(contenu + b"x" if source.name == "orientations.csv" else contenu)

    resultat = ingerer(sources_fictives, repertoire_bronze, fonction_copie=copie_corrompue)
    assert resultat.issue == ISSUE_REJETE
    assert [c.fichier for c in echecs(resultat, "CPY-EMPREINTE")] == ["orientations.csv"]
    assert not lots(repertoire_bronze) and not temporaires(repertoire_bronze)


def test_echec_partiel_de_copie(sources_fictives, repertoire_bronze):
    compteur = {"copies": 0}

    def copie_interrompue(source: Path, destination: Path) -> None:
        compteur["copies"] += 1
        if compteur["copies"] == 7:
            raise OSError("disque plein (simulé)")
        shutil.copyfile(source, destination)

    resultat = ingerer(sources_fictives, repertoire_bronze, fonction_copie=copie_interrompue)
    assert resultat.issue == ISSUE_REJETE
    assert len(echecs(resultat, "CPY-COPIE")) == 1
    assert not lots(repertoire_bronze) and not temporaires(repertoire_bronze)
    # Une nouvelle exécution sans incident crée le lot complet
    reprise = ingerer(sources_fictives, repertoire_bronze)
    assert reprise.issue == ISSUE_CREE and reprise.identifiant_lot == resultat.identifiant_lot


def test_incident_pendant_l_ecriture_du_manifeste(sources_fictives, repertoire_bronze, monkeypatch):
    def ecriture_impossible(chemin, contenu):
        raise OSError("écriture impossible (simulée)")

    monkeypatch.setattr(module_ingestion, "ecrire_json", ecriture_impossible)
    resultat = ingerer(sources_fictives, repertoire_bronze)
    # Le rapport d'échec ne peut pas non plus être écrit : le rejet reste effectif et journalisé.
    assert resultat.issue == ISSUE_REJETE and resultat.chemin_rapport is None
    assert echecs(resultat, "LOT-FINALISATION", BLOQUANT)
    assert not lots(repertoire_bronze) and not temporaires(repertoire_bronze)


def test_manifeste_incomplet_rejete(sources_fictives, repertoire_bronze, monkeypatch):
    original = module_ingestion.construire_manifeste

    def manifeste_tronque(**arguments):
        manifeste = original(**arguments)
        del manifeste["fichiers"]
        return manifeste

    monkeypatch.setattr(module_ingestion, "construire_manifeste", manifeste_tronque)
    resultat = ingerer(sources_fictives, repertoire_bronze)
    assert resultat.issue == ISSUE_REJETE
    assert echecs(resultat, "MAN-ECRITURE", BLOQUANT)
    assert not lots(repertoire_bronze) and not temporaires(repertoire_bronze)


def test_relation_orpheline_bloquante(sources_fictives, repertoire_bronze):
    repertoire, catalogue = sources_fictives
    chemin = repertoire / "orientations.csv"
    chemin.write_bytes(chemin.read_bytes() + b"O_t5,B_inconnu,P_t1,A_t1,2025\r\n")
    catalogue = tuple(dataclasses.replace(s, lignes_attendues=5, empreinte_reference_projet=None)
                      if s.chemin_relatif == "orientations.csv" else s for s in catalogue)
    resultat = ingerer_bronze(repertoire, repertoire_bronze, catalogue=catalogue)
    assert resultat.issue == ISSUE_REJETE
    assert echecs(resultat, "REL-FK-ORI-BEN", BLOQUANT)


# --- Contrôles non bloquants ------------------------------------------------
def test_ecart_de_volume_et_empreinte_projet_majeurs(sources_fictives, repertoire_bronze):
    repertoire, catalogue = sources_fictives
    chemin = repertoire / "benevoles.csv"
    chemin.write_bytes(chemin.read_bytes() + b"B_t4,2026,001,001,0,0,0,0,31\r\n")
    resultat = ingerer(sources_fictives, repertoire_bronze)
    assert resultat.issue == ISSUE_CREE
    assert resultat.statut == STATUT_VALIDE_AVEC_RESERVES
    assert {c.identifiant for c in echecs(resultat, gravite="majeur")} == {"CSV-VOLUME", "EMP-PROJET"}
    strict = ingerer(sources_fictives, repertoire_bronze / "strict", strict=True)
    assert strict.issue == ISSUE_REJETE


def test_ecart_de_schema_majeur(sources_fictives, repertoire_bronze):
    repertoire, catalogue = sources_fictives
    chemin = repertoire / "parametres_ctb" / "mots_cles.csv"
    contenu = chemin.read_bytes().replace(b"is_active", b"actif", 1)
    chemin.write_bytes(contenu)
    # Le manifeste officiel fictif est mis à jour : seul l'écart de schéma subsiste
    manifeste_chemin = repertoire / "parametres_ctb" / "verification.json"
    manifeste = json.loads(manifeste_chemin.read_text(encoding="utf-8"))
    manifeste["tables"]["mots_cles"]["sha256"] = hashlib.sha256(contenu).hexdigest()
    manifeste_chemin.write_text(json.dumps(manifeste), encoding="utf-8")
    resultat = ingerer(sources_fictives, repertoire_bronze)
    assert resultat.statut == STATUT_VALIDE_AVEC_RESERVES
    assert [c.fichier for c in echecs(resultat, "CSV-ENTETE")] == ["parametres_ctb/mots_cles.csv"]


def test_fichier_inattendu_signale_et_non_ingere(sources_fictives, repertoire_bronze):
    repertoire, _ = sources_fictives
    (repertoire / "parametres_ctb" / "notes.txt").write_text("inattendu", encoding="utf-8")
    resultat = ingerer(sources_fictives, repertoire_bronze)
    assert resultat.statut == STATUT_VALIDE
    assert echecs(resultat, "SRC-INATTENDU", "mineur")
    assert not (resultat.repertoire_lot / "sources" / "parametres_ctb" / "notes.txt").exists()


# --- Préservation des originaux ---------------------------------------------
def test_preservation_des_fichiers_originaux(sources_fictives, repertoire_bronze):
    repertoire, _ = sources_fictives
    avant = empreintes_et_dates(repertoire)
    ingerer(sources_fictives, repertoire_bronze)
    ingerer(sources_fictives, repertoire_bronze)
    assert empreintes_et_dates(repertoire) == avant


def test_preservation_des_originaux_meme_en_cas_d_echec(sources_fictives, repertoire_bronze):
    repertoire, _ = sources_fictives
    (repertoire / "postes.csv").unlink()
    avant = empreintes_et_dates(repertoire)
    ingerer(sources_fictives, repertoire_bronze)
    assert empreintes_et_dates(repertoire) == avant


# --- Exclusion Git ----------------------------------------------------------
@pytest.mark.parametrize("chemin", [
    "datas/bronze/lot_0123456789abcdef/manifest.json",
    "datas/bronze/lot_0123456789abcdef/ingestion_report.json",
    "datas/bronze/lot_0123456789abcdef/sources/benevoles.csv",
    "datas/bronze/lot_0123456789abcdef/sources/parametres_ctb/README.md",
    "datas/bronze/lot_0123456789abcdef/sources/parametres_ctb/verification.json",
    "datas/bronze/lot_0123456789abcdef/sources/01_CTB_cas_usage.md",
    "datas/bronze/.tmp_lot_0123456789abcdef_abcd1234/manifest.json",
    "datas/bronze/_echecs/echec_20261217T000000Z_sans_identifiant_abc123.json",
    "datas/bronze/registre_ingestions.jsonl",
])
def test_donnees_bronze_exclues_de_git(chemin):
    if shutil.which("git") is None or not (RACINE_PROJET / ".git").exists():
        pytest.skip("Git ou dépôt indisponible")
    resultat = subprocess.run(["git", "check-ignore", "-q", "--no-index", chemin], cwd=RACINE_PROJET)
    assert resultat.returncode == 0, f"{chemin} n'est pas ignoré par Git"


def test_gitkeep_bronze_reste_versionnable():
    if shutil.which("git") is None or not (RACINE_PROJET / ".git").exists():
        pytest.skip("Git ou dépôt indisponible")
    resultat = subprocess.run(["git", "check-ignore", "-q", "--no-index", "datas/bronze/.gitkeep"],
                              cwd=RACINE_PROJET)
    assert resultat.returncode == 1


# --- Données réelles (ignoré sans les données) ------------------------------
SOURCES_REELLES = RACINE_PROJET / "datas"


@pytest.mark.skipif(not all((SOURCES_REELLES / s.chemin_relatif).is_file() for s in CATALOGUE_CTB),
                    reason="données réelles du CTB absentes (clone sans données)")
def test_ingestion_des_vraies_sources(tmp_path):
    """Les 19 vraies sources passent tous les contrôles ; le lot est écrit dans un répertoire temporaire."""
    avant = {s.chemin_relatif: calculer_sha256(SOURCES_REELLES / s.chemin_relatif) for s in CATALOGUE_CTB}
    resultat = ingerer_bronze(SOURCES_REELLES, tmp_path / "bronze")
    assert resultat.issue == ISSUE_CREE
    assert resultat.statut == STATUT_VALIDE, [c.identifiant for c in echecs(resultat)]
    assert not echecs(resultat, gravite=BLOQUANT) and not echecs(resultat, gravite="majeur")
    assert resultat.manifeste["resume"]["copies_verifiees"] == 19
    anomalies = {c.identifiant: c for c in resultat.controles if c.identifiant.startswith("ANO-")}
    for anomalie in ANOMALIES_CONNUES:
        assert anomalies[anomalie.identifiant].observe == anomalie.effectif_connu
    apres = {s.chemin_relatif: calculer_sha256(SOURCES_REELLES / s.chemin_relatif) for s in CATALOGUE_CTB}
    assert apres == avant
