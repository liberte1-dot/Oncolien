"""Tests du vrai modèle (modele/model.joblib, ARX calibré) branché sur le moteur. Les tests de la chaîne (test_chaine.py) utilisent un faux modèle."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))

import numpy as np
import pandas as pd
import pytest

from features import SYMPTOMES_DEFAUT, construire_features
from predicteur import Predicteur
from test_chaine import NORMALE, J0, faire, remplir

MIEUX = ["capacite_physique", "capacite_travail_loisirs", "etat_emotionnel", "capacite_cognitive", "capacite_sociale", "niveau_fatigue", "niveau_appetit"]


def hist(n, mieux, pire, debut="2026-01-01"):
    d = {"date": pd.date_range(debut, periods=n), "questionnaire_rempli": 1, "temperature_c": 36.8, "traitement_pris": 1, "chimio": 1,
         "jour_dans_cycle": np.arange(n) % 21 + 1, "nb_cycles_recus": 1, "duree_cycle_jours": 21,
         **{c: (mieux if c in MIEUX else pire) for c in SYMPTOMES_DEFAUT}}
    for c in ["age", "metastase", "antecedent_urgences", "antecedent_hospitalisation", "n_comorbidites", "ecog_etat_general", "ligne_traitement", "duree_maladie_ans"]:
        d[c] = 1
    return pd.DataFrame(d)


@pytest.fixture(scope="module")
def pred():
    return Predicteur()


def test_modele_charge_et_meta(pred):
    assert pred.disponible and pred.version.startswith("v2")
    assert 0 < pred.seuil < 1
    assert "SIMULEES" in pred.meta["entraine_sur"]
    colonnes = set(construire_features(hist(14, 5, 5), pred.symptomes).columns)
    assert set(pred.meta["features"]) <= colonnes, "le modèle lit une variable que le moteur ne calcule pas"


def test_risque_croit_avec_la_gravite(pred):
    normal, degrade, grave = (pred.predire(hist(14, m, p)) for m, p in [(9, 2), (4, 6), (2, 8)])
    assert 0 < normal < degrade < grave <= 1
    assert normal < pred.seuil <= grave


def test_parite_historique_long_et_14_jours(pred):
    h = hist(25, 5, 5)
    h.loc[18:, SYMPTOMES_DEFAUT] = np.where(np.isin(SYMPTOMES_DEFAUT, MIEUX), 3, 7)        # dégradation récente
    assert abs(pred.predire(h) - pred.predire(h.tail(14))) < 1e-9


def test_jours_sans_fiche_sans_erreur(pred):
    h = hist(14, 6, 4)
    h.loc[[10, 11], SYMPTOMES_DEFAUT] = np.nan; h.loc[[10, 11], "questionnaire_rempli"] = 0
    r = pred.predire(h)
    assert r is not None and 0 < r < 1


def test_historique_trop_court(pred):
    assert pred.predire(hist(2, 5, 5)) is None


def test_relecture_dans_un_processus_neuf():
    """model.joblib doit se relire sans le notebook : seul modeles_oncolien.py est nécessaire."""
    code = ("import sys; sys.path.insert(0, 'tests'); from test_modele import hist; from predicteur import Predicteur; "
            "p = Predicteur(); print(p.predire(hist(14, 2, 8)))")
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-800:]
    assert 0 < float(r.stdout.strip().splitlines()[-1]) <= 1


def test_mode_ombre_modele_reel(base, pred):
    s = faire(base, pred, ombre=True)
    remplir(s, 5)
    d = s.soumettre_fiche("P1", J0, dict(NORMALE))
    assert d.risque_ml is not None and not d.ml_applique and d.niveau_final == 0


def test_patient_sans_chimio_historique_de_la_base(pred):
    """Régression : la base renvoie des colonnes de type objet (None) pour un patient sans chimiothérapie ; construire_features plantait."""
    h = hist(10, 6, 4)
    h["chimio"] = 0
    for c in ("jour_dans_cycle", "nb_cycles_recus", "duree_cycle_jours"):
        h[c] = pd.Series([None] * len(h), dtype=object)
    r = pred.predire(h)
    assert r is not None and 0 < r < 1
