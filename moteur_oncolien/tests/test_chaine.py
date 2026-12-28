import sys
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd
import pytest

import config
from db import DB
from features import construire_features, SYMPTOMES_DEFAUT
from predicteur import Predicteur
from regles import load_regles
from service import Service
from shadow import evaluer_ombre

NORMALE = {"temperature_c": 36.7, "traitement_pris": 1,
           **{k: 8.0 for k in ["capacite_physique", "capacite_travail_loisirs", "etat_emotionnel", "capacite_cognitive",
                               "capacite_sociale", "niveau_fatigue", "niveau_appetit"]},
           **{k: 2.0 for k in ["nausee_vomissement", "douleurs_dyspnee_insomnies", "niveau_constipation", "niveau_diarrhees"]}}
PROFIL = dict(age=50, metastase=0, chimio=1, antecedent_urgences=0, antecedent_hospitalisation=0, n_comorbidites=1,
              ecog_etat_general=1, ligne_traitement=1, duree_maladie_ans=2, duree_cycle_jours=21,
              nb_cycles_avant_suivi=2, date_derniere_dose=date(2026, 1, 1), date_debut_suivi=date(2026, 1, 1))
J0 = date(2026, 1, 10)


class FauxModele:
    def __init__(self, p): self.p = p
    def predict_proba(self, X): return np.array([[1 - self.p, self.p]] * len(X))


class FauxPredicteur(Predicteur):
    """Predicteur sans fichier : risque constant, features reelles (construire_features)."""
    def __init__(self, p, seuil=0.5):
        super().__init__(Path("/inexistant"))
        feats = list(construire_features(_hist_bidon(), SYMPTOMES_DEFAUT).columns)
        self.modele, self.meta = FauxModele(p), {"version": "faux", "features": feats, "seuil": seuil}


def _hist_bidon():
    n = 5
    d = {"date": pd.date_range("2026-01-01", periods=n), "questionnaire_rempli": 1, "temperature_c": 36.7,
         "traitement_pris": 1, "chimio": 1, "jour_dans_cycle": 3, "nb_cycles_recus": 1, "duree_cycle_jours": 21,
         **{c: 5.0 for c in SYMPTOMES_DEFAUT}}
    for c in ["age", "metastase", "antecedent_urgences", "antecedent_hospitalisation", "n_comorbidites",
              "ecog_etat_general", "ligne_traitement", "duree_maladie_ans"]:
        d[c] = 1
    return pd.DataFrame(d)


def faire(base, pred=None, ombre=True):
    db = DB(base)
    db.ajouter_patient("P1", "1234", PROFIL)
    return Service(db, load_regles(config.REGLES_PATH), pred or Predicteur(Path("/inexistant")), ombre)


def remplir(s, jours=4, fin=J0):
    for k in range(jours, 0, -1):
        s.soumettre_fiche("P1", fin - timedelta(days=k), dict(NORMALE))


# ---- chaine de base ------------------------------------------------------------
def test_sans_modele_regles_seules(base):
    s = faire(base)
    d = s.soumettre_fiche("P1", J0, dict(NORMALE))
    assert d.niveau_final == 0 and d.risque_ml is None and not s.predicteur.disponible


def test_alerte_creee_pour_orange_pas_pour_vert(base):
    s = faire(base)
    s.soumettre_fiche("P1", J0, dict(NORMALE))
    assert len(s.db.alertes()) == 0
    d = s.soumettre_fiche("P1", J0 + timedelta(days=1), {**NORMALE, "temperature_c": 37.8})
    assert d.niveau_final == 1 and len(s.db.alertes()) == 1


def test_fiche_invalide_refusee_et_non_enregistree(base):
    s = faire(base)
    with pytest.raises(ValueError):
        s.soumettre_fiche("P1", J0, {**NORMALE, "niveau_fatigue": 15})
    assert s.db.fiche("P1", J0) is None


def test_traitement_deux_jours_de_suite_via_service(base):
    s = faire(base)
    s.soumettre_fiche("P1", J0, {**NORMALE, "traitement_pris": 0})
    d = s.soumettre_fiche("P1", J0 + timedelta(days=1), {**NORMALE, "traitement_pris": 0})
    assert d.niveau_final == 1 and any(r["var"] == "traitement_pris" for r in d.raisons)


def test_code_acces(base):
    s = faire(base)
    assert s.db.verifier_code("P1", "1234") and not s.db.verifier_code("P1", "9999")


# ---- ML : ombre vs actif ------------------------------------------------------
def test_mode_ombre_ml_ne_change_rien(base):
    s = faire(base, FauxPredicteur(0.99), ombre=True)
    remplir(s)
    d = s.soumettre_fiche("P1", J0, dict(NORMALE))
    assert d.alerte_ml and d.risque_ml == pytest.approx(0.99)
    assert d.niveau_final == 0 and not d.ml_applique and len(s.db.alertes()) == 0


def test_ml_actif_escalade_vert_vers_orange_seulement(base):
    s = faire(base, FauxPredicteur(0.99), ombre=False)
    remplir(s)
    d = s.soumettre_fiche("P1", J0, dict(NORMALE))
    assert d.niveau_final == 1 and d.ml_applique and d.grade_regles == 0   # jamais rouge par le ML


def test_ml_actif_n_attenue_jamais_une_regle(base):
    s = faire(base, FauxPredicteur(0.0), ombre=False)
    remplir(s)
    d = s.soumettre_fiche("P1", J0, {**NORMALE, "temperature_c": 38.5})
    assert d.niveau_final == 2


def test_pas_de_prediction_avec_historique_court(base):
    s = faire(base, FauxPredicteur(0.99), ombre=False)
    s.db.ajouter_patient("P1", "1234", {**PROFIL, "date_debut_suivi": J0})   # suivi commence aujourd'hui
    d = s.soumettre_fiche("P1", J0, dict(NORMALE))
    assert d.risque_ml is None and d.niveau_final == 0


# ---- historique / features ----------------------------------------------------
def test_jours_sans_fiche_apparaissent_comme_silence(base):
    s = faire(base)
    s.soumettre_fiche("P1", J0 - timedelta(days=3), dict(NORMALE))
    s.soumettre_fiche("P1", J0, dict(NORMALE))
    h = s.db.historique("P1", J0, 14)
    assert h.questionnaire_rempli.tolist()[-4:] == [1, 0, 0, 1]
    f = construire_features(h, SYMPTOMES_DEFAUT)
    assert f.jours_sans_reponse.iloc[-3] == 1 and f.jours_sans_reponse.iloc[-2] == 2 and f.jours_sans_reponse.iloc[-1] == 0


def test_parite_train_serve_fenetre_tronquee(base):
    s = faire(base)
    for k in range(20, 0, -1):
        if k % 5 != 0:
            s.soumettre_fiche("P1", J0 - timedelta(days=k), {**NORMALE, "niveau_fatigue": float(3 + k % 6)})
    longue = construire_features(s.db.historique("P1", J0, 20), SYMPTOMES_DEFAUT).iloc[-1]
    courte = construire_features(s.db.historique("P1", J0, config.FENETRE_HISTORIQUE), SYMPTOMES_DEFAUT).iloc[-1]
    assert (longue - courte).abs().max() < 1e-9


def test_patients_silencieux(base):
    s = faire(base)
    assert s.db.silencieux(J0) == ["P1"]
    s.soumettre_fiche("P1", J0, dict(NORMALE))
    assert s.db.silencieux(J0) == []


# ---- evaluation du mode ombre ---------------------------------------------------
def test_evaluation_ombre(base):
    s = faire(base, FauxPredicteur(0.9), ombre=True)
    remplir(s, 4, J0)
    s.soumettre_fiche("P1", J0, dict(NORMALE))               # risque eleve, vert
    s.soumettre_fiche("P1", J0 + timedelta(days=3), {**NORMALE, "temperature_c": 39.0})   # rouge dans les 7 jours
    r = evaluer_ombre(s.db, aujourdhui=J0 + timedelta(days=30), seuil=0.5)
    assert r["n"] >= 1 and r["positifs"] >= 1 and r["rappel"] > 0


def test_evaluation_ombre_sans_donnees(base):
    s = faire(base)
    assert evaluer_ombre(s.db)["n"] == 0
