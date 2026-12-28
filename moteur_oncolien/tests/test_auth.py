from datetime import datetime, timedelta

import pytest

import auth
from db import DB


@pytest.fixture
def db(base):
    return DB(base)


def _patient(db, ident="a@b.fr", mdp="Motdepasse1", cons=None):
    return auth.creer_compte_patient(db, ident, mdp, "Awa", "Test", {"age": 50.0}, cons or {"traitement": True, "modele": False})


def test_mot_de_passe_jamais_en_clair_et_sel_propre_a_chaque_compte(db, base):
    _patient(db, "a@b.fr")
    _patient(db, "c@d.fr")
    with db._c() as c:
        lignes = [(r["mdp_hash"], r["sel"]) for r in c.execute("SELECT mdp_hash, sel FROM comptes").fetchall()]
    assert all("Motdepasse1" not in h and len(h) == 64 for h, _ in lignes)
    assert lignes[0][0] != lignes[1][0] and lignes[0][1] != lignes[1][1], "même mot de passe => hachages différents"


def test_connexion_bonne_et_mauvaise(db):
    _patient(db)
    assert auth.connecter(db, " A@B.fr ", "Motdepasse1", "patient")["id_patient"] == "PAT-001"
    for ident, mdp, role in [("a@b.fr", "faux", "patient"), ("inconnu@b.fr", "Motdepasse1", "patient"), ("a@b.fr", "Motdepasse1", "soignant")]:
        with pytest.raises(auth.ErreurAuth, match="incorrect"):
            auth.connecter(db, ident, mdp, role)


def test_verrouillage_apres_cinq_echecs_puis_deblocage(db):
    _patient(db)
    for _ in range(auth.ECHECS_MAX):
        with pytest.raises(auth.ErreurAuth):
            auth.connecter(db, "a@b.fr", "faux", "patient")
    with pytest.raises(auth.ErreurAuth, match="verrouillé"):
        auth.connecter(db, "a@b.fr", "Motdepasse1", "patient")          # même le bon mot de passe est refusé
    c = db.compte("a@b.fr")
    db.maj_compte(c["id"], verrou_jusqua=(datetime.now() - timedelta(minutes=1)).isoformat())
    assert auth.connecter(db, "a@b.fr", "Motdepasse1", "patient")


def test_politique_de_mot_de_passe_et_identifiant(db):
    for mdp in ["court1", "uniquementdeslettres", "12345678"]:
        with pytest.raises(auth.ErreurAuth):
            _patient(db, mdp=mdp)
    with pytest.raises(auth.ErreurAuth, match="Identifiant invalide"):
        _patient(db, ident="pas un identifiant")
    _patient(db, ident="+237 6 12 34 56 78")
    assert db.compte("+237612345678")


def test_consentement_obligatoire_et_doublon(db):
    with pytest.raises(auth.ErreurAuth, match="consentement"):
        _patient(db, cons={"traitement": False, "modele": True})
    assert db.ids_patients() == [], "aucun dossier ne doit être créé sans consentement"
    _patient(db)
    with pytest.raises(auth.ErreurAuth, match="existe déjà"):
        _patient(db)


def test_reinitialisation_par_le_centre(db):
    _patient(db)
    auth.reinitialiser_mdp(db, "a@b.fr", "Nouveau1234")
    with pytest.raises(auth.ErreurAuth):
        auth.connecter(db, "a@b.fr", "Motdepasse1", "patient")
    assert auth.connecter(db, "a@b.fr", "Nouveau1234", "patient")


def test_journal_des_connexions(db):
    _patient(db)
    auth.connecter(db, "a@b.fr", "Motdepasse1", "patient")
    with pytest.raises(auth.ErreurAuth):
        auth.connecter(db, "a@b.fr", "faux", "patient")
    assert {"connexion", "connexion_echec"} <= set(db.journal()["action"])
