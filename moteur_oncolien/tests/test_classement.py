from datetime import date

import classement as cl
from db import DB

AUJ = date(2026, 12, 16)


def _dec(db, pid, jour, niveau, risque):
    db.ajouter_patient(pid, "x", {})
    db.enregistrer_decision(pid, jour, {"grade_regles": niveau, "niveau_final": niveau, "risque_ml": risque, "alerte_ml": 0,
                                        "mode_ombre": 1, "version_seuils": "v", "version_modele": "m", "raisons": []})


def test_ordre_rouge_orange_sans_fiche_vert_puis_risque(base):
    db = DB(base)
    _dec(db, "P-vert", AUJ, 0, 0.30)
    _dec(db, "P-orange-bas", AUJ, 1, 0.10)
    _dec(db, "P-orange-haut", AUJ, 1, 0.60)
    _dec(db, "P-rouge", AUJ, 2, 0.05)
    _dec(db, "P-hier", date(2026, 12, 15), 2, 0.90)        # rouge hier mais pas de fiche aujourd'hui
    assert list(cl.classement(db, AUJ)["id_patient"]) == ["P-rouge", "P-orange-haut", "P-orange-bas", "P-hier", "P-vert"]


def test_sans_aucun_patient(base):
    assert cl.classement(DB(base), AUJ).empty
