"""Jeu de sources **fictif** pour tester l'ingestion Bronze sans les données du CTB.

Le jeu reprend l'arborescence et les en-têtes des 19 sources réelles, avec
quelques lignes inventées. Les identifiants fictifs (``B_t1``…) ne respectent
volontairement pas le format des identifiants pseudonymisés réels.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from pathlib import Path

import pytest

from ctb.bronze.catalogue import CATALOGUE_CTB, CATEGORIE_DONNEES_METIER

CRLF = "\r\n"


def _csv(lignes: list[str]) -> bytes:
    return (CRLF.join(lignes) + CRLF).encode("utf-8")


CONTENUS_METIER = {
    "benevoles.csv": _csv([
        "benevole_id,annee_accueil,types_souhaites,modes_souhaites,permis_conduire,type_permis,"
        "vehicule_personnel,experience_benevolat_declaree,zone_residence",
        "B_t1,2024,001|007,001,1,0,1,0,31",
        "B_t2,2025,007,001|004,0,1,1,0,inconnue_ou_hors31",
        "B_t3,2025,002,001,0,0,0,1,31",
    ]),
    "associations.csv": _csv([
        "association_id,association_alias,domaine_code,domaine_libelle,taille_salaries,taille_benevoles,"
        "cotisation_benevole_demandee,zone_siege,statut_actuel",
        "A_t1,Alias fictif un,D02,CULTURE,0,10-49,1,31,1",
        "A_t2,Alias fictif deux,D15,SOCIAL,1-9,50+,0,31,0",
    ]),
    "postes.csv": _csv([
        "poste_id,association_id,type_code,type_libelle,mode_code,mode_libelle,publics_codes,contact_public,"
        "competence_pro_souhaitee,permis_requis,type_permis_requis,vehicule_requis,formation_assuree,"
        "frais_rembourses,capacite_postes,statut_actuel",
        "P_t1,A_t1,007,TRI-DISTRIBUTION,001,Poste Permanent,001,1,0,0,0,0,1,0,1-9,1",
        "P_t2,A_t2,002,ACCUEIL-PERMANENCE  dans les associations,001,Poste Permanent,001|005,1,0,0,0,0,0,0,1-9,1",
        "P_t3,A_t2,002,ACCUEIL-PERMANENCE  dans les associations,001,Poste Permanent,001|005,1,0,0,0,0,0,0,1-9,1",
    ]),
    "orientations.csv": _csv([
        "orientation_id,benevole_id,poste_id,association_id,annee_orientation",
        "O_t1,B_t1,P_t1,A_t1,2024",
        "O_t2,B_t2,P_t2,A_t2,2025",
        "O_t3,B_t2,P_t3,A_t2,2025",
        "O_t4,B_t3,P_t2,A_t2,2025",
    ]),
}

DOCUMENTS = {
    "01_CTB_cas_usage.md": "# Cas d'usage fictif\n\nInstantané de la base du 9 octobre 2026.\n",
    "02_Consignes_feuille_de_route_ML.md": "# Consignes fictives\n",
    "parametres_ctb/README.md": "# Référentiels fictifs — extraction du 17 décembre 2026\n",
}


def _contenu_referentiel(source) -> bytes:
    en_tete = ",".join(source.en_tete_attendu)
    if source.en_tete_attendu == ("id", "annee"):
        return _csv([en_tete, "1,2025", "2,2026"])
    complement = ",".join("x" for _ in source.en_tete_attendu[5:])
    suffixe = "," + complement if complement else ""
    return _csv([en_tete, f"1,001,Libellé un,,1{suffixe}", f"2,002,Libellé deux,,1{suffixe}"])


def creer_sources_fictives(repertoire: Path) -> tuple[Path, tuple]:
    """Crée les 19 sources fictives et renvoie (répertoire, catalogue adapté)."""
    repertoire.mkdir(parents=True, exist_ok=True)
    (repertoire / "parametres_ctb").mkdir(exist_ok=True)
    tables_officielles = {}
    catalogue = []
    for source in CATALOGUE_CTB:
        chemin = repertoire / source.chemin_relatif
        if source.categorie == CATEGORIE_DONNEES_METIER:
            contenu = CONTENUS_METIER[source.chemin_relatif]
            nb_lignes = contenu.count(b"\r\n") - 1
            source = dataclasses.replace(source, lignes_attendues=nb_lignes,
                                         empreinte_reference_projet=hashlib.sha256(contenu).hexdigest(),
                                         taille_reference_projet=len(contenu))
        elif source.cle_manifeste_officiel:
            contenu = _contenu_referentiel(source)
            tables_officielles[source.cle_manifeste_officiel] = {
                "lignes": 2, "sha256": hashlib.sha256(contenu).hexdigest()}
        elif source.chemin_relatif in DOCUMENTS:
            contenu = DOCUMENTS[source.chemin_relatif].encode("utf-8")
        else:
            contenu = None  # verification.json, écrit après les référentiels
        if contenu is not None:
            chemin.write_bytes(contenu)
        catalogue.append(source)
    manifeste = {"source": "dump_fictif.sql", "source_sha256": "0" * 64, "tables": tables_officielles,
                 "codes_dupliques": {}, "compatibilite_csv_pedagogiques": "fictif"}
    (repertoire / "parametres_ctb" / "verification.json").write_text(
        json.dumps(manifeste, indent=2), encoding="utf-8")
    return repertoire, tuple(catalogue)


@pytest.fixture
def sources_fictives(tmp_path: Path) -> tuple[Path, tuple]:
    """Répertoire de sources fictives et catalogue correspondant."""
    return creer_sources_fictives(tmp_path / "datas")


@pytest.fixture
def repertoire_bronze(tmp_path: Path) -> Path:
    return tmp_path / "datas" / "bronze"
