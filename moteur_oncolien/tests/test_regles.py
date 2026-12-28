import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from regles import parse_intervalles, dans, load_regles, evaluer, valider_fiche
import config

R = load_regles(config.REGLES_PATH)
NORMALE = {"temperature_c": 36.7, "traitement_pris": 1, **{k: 8 for k in
           ["capacite_physique", "capacite_travail_loisirs", "etat_emotionnel", "capacite_cognitive",
            "capacite_sociale", "niveau_fatigue", "niveau_appetit"]},
           **{k: 2 for k in ["nausee_vomissement", "douleurs_dyspnee_insomnies", "niveau_constipation", "niveau_diarrhees"]}}


def fiche(**kw):
    return {**NORMALE, **kw}


# ---- parser ----------------------------------------------------------------
def test_parse_bornes():
    iv = parse_intervalles("]-inf;34[ | [38;inf[")
    assert dans(33.9, iv) and not dans(34, iv) and dans(38, iv) and dans(41, iv) and not dans(37.9, iv)
    iv = parse_intervalles("[34;35] | [37.6;38[")
    assert dans(34, iv) and dans(35, iv) and not dans(35.1, iv) and dans(37.6, iv) and dans(37.99, iv) and not dans(38, iv)


def test_parse_virgule_decimale():
    assert dans(37.6, parse_intervalles("[37,6;38["))


def test_parse_erreur_claire():
    with pytest.raises(ValueError, match="illisible"):
        parse_intervalles("moins de 34")


def test_fichier_charge_13_regles():
    assert len(R.regles) == 13 and "chute_cheveux" not in R.regles


# ---- scenarios cliniques -------------------------------------------------
def test_fiche_normale_verte():
    assert evaluer(R, fiche()).grade == 0


def test_fievre_38_rouge():
    assert evaluer(R, fiche(temperature_c=38.0)).grade == 2


def test_hypothermie_rouge():
    assert evaluer(R, fiche(temperature_c=33.5)).grade == 2


def test_temperature_37_7_orange():
    assert evaluer(R, fiche(temperature_c=37.7)).grade == 1


def test_nausee_9_rouge_direct():
    assert evaluer(R, fiche(nausee_vomissement=9)).grade == 2


def test_constipation_9_seule_orange_pas_rouge():
    # constipation n'est pas 'rouge direct' : un seul rouge -> orange
    assert evaluer(R, fiche(niveau_constipation=9)).grade == 1


def test_deux_rouges_non_critiques_rouge():
    assert evaluer(R, fiche(niveau_constipation=9, niveau_appetit=2)).grade == 2


def test_un_orange_seul_vert():
    assert evaluer(R, fiche(niveau_fatigue=5)).grade == 0


def test_deux_oranges_orange():
    assert evaluer(R, fiche(niveau_fatigue=5, niveau_appetit=4)).grade == 1


def test_symptomes_hauts_sens_inverse():
    # 'haut = pire' : nausee 7 -> orange ; capacite 7 (haut = mieux) -> aucune alerte
    r = evaluer(R, fiche(nausee_vomissement=7, niveau_diarrhees=6))
    assert r.grade == 1
    assert evaluer(R, fiche(capacite_physique=7)).grade == 0


# ---- historique : traitement non pris ------------------------------------
def test_traitement_non_pris_un_jour_pas_alerte():
    assert evaluer(R, fiche(traitement_pris=0), [{"traitement_pris": 1}]).grade == 0


def test_traitement_non_pris_deux_jours_de_suite_compte_un_rouge():
    r = evaluer(R, fiche(traitement_pris=0), [{"traitement_pris": 0}])
    assert r.n_rouges == 1 and r.grade == 1


def test_traitement_serie_coupee_par_un_jour_sans_fiche():
    r = evaluer(R, fiche(traitement_pris=0), [{"traitement_pris": 0}, {}])
    assert r.n_rouges == 0


# ---- valeurs manquantes / saisie ----------------------------------------
def test_valeur_manquante_ignoree_dans_evaluer():
    f = fiche(); f.pop("nausee_vomissement")
    assert evaluer(R, f).grade == 0


def test_validation_saisie():
    assert valider_fiche(R, fiche()) == []
    assert any("hors" in e for e in valider_fiche(R, fiche(niveau_fatigue=11)))
    assert any("hors" in e for e in valider_fiche(R, fiche(temperature_c=50)))
    f = fiche(); f.pop("niveau_appetit")
    assert any("manquante" in e for e in valider_fiche(R, f))
