"""Tests des fonctions d'intégrité (sans données réelles)."""

import pytest

from ctb.integrite import analyser_structure_csv, decrire_fins_de_ligne, lire_csv_en_texte_depuis_octets


def test_structure_csv_compte_les_enregistrements_hors_en_tete():
    structure = analyser_structure_csv(b"id,code\r\n1,001\r\n2,002\r\n")
    assert structure.en_tete == ("id", "code")
    assert structure.nombre_lignes_donnees == 2
    assert structure.nombres_de_champs == frozenset({2})
    assert structure.fins_de_ligne == "CRLF"
    assert structure.bom_utf8 is False


def test_structure_csv_gere_les_guillemets_et_retours_a_la_ligne():
    structure = analyser_structure_csv(b'id,libelle\n1,"a, b"\n2,"ligne\nsuite"\n')
    assert structure.nombre_lignes_donnees == 2
    assert structure.nombres_de_champs == frozenset({2})


def test_structure_csv_detecte_un_nombre_de_champs_variable_et_le_bom():
    structure = analyser_structure_csv(b"\xef\xbb\xbfid,code\n1,001,extra\n")
    assert structure.bom_utf8 is True
    assert structure.en_tete == ("id", "code")
    assert structure.nombres_de_champs == frozenset({2, 3})


def test_structure_csv_refuse_un_contenu_non_utf8():
    with pytest.raises(UnicodeDecodeError):
        analyser_structure_csv(b"id\n\xff\n")


def test_fins_de_ligne():
    assert decrire_fins_de_ligne(b"a\nb\n") == "LF"
    assert decrire_fins_de_ligne(b"a\r\nb\n") == "mixte"
    assert decrire_fins_de_ligne(b"a") == "aucune"


def test_lecture_en_texte_preserve_les_zeros_initiaux():
    lignes = lire_csv_en_texte_depuis_octets(b"code,vide\n001,\n")
    assert lignes == [{"code": "001", "vide": ""}]
