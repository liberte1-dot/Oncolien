"""API HTTP (FastAPI) pilotée par le vrai client de l'interface : authentification par jeton, droits, sérialisation."""
import sys
import time
from datetime import date
from pathlib import Path

import jwt
import pandas as pd
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import auth
from backend import main, securite
from backend.services import Services
from frontend.gateway import AccesRefuse, ErreurAuth, Passerelle
from service import creer_service

PROFIL = {"age": 50.0, "metastase": 0.0, "chimio": 0.0, "antecedent_urgences": 0.0, "antecedent_hospitalisation": 0.0,
          "date_debut_suivi": date.today().isoformat()}
FICHE = {"nausee_vomissement": 1, "douleurs_dyspnee_insomnies": 1, "niveau_constipation": 1, "niveau_diarrhees": 1,
         "capacite_physique": 8, "capacite_travail_loisirs": 8, "etat_emotionnel": 8, "capacite_cognitive": 8,
         "capacite_sociale": 8, "niveau_fatigue": 8, "niveau_appetit": 8, "temperature_c": 36.8, "traitement_pris": 1}
MDP = "Motdepasse1"


@pytest.fixture
def api(base):
    S = Services(creer_service(db_path=base))
    main.definir_services(S)
    for n in (1, 2):
        auth.creer_compte_patient(S.db, f"p{n}@t.fr", MDP, f"P{n}", "Test", {**PROFIL, "date_debut_suivi": date.today()},
                                  {"traitement": True, "modele": False})
    auth.creer_compte_soignant(S.db, "inf@t.fr", MDP, "Ines", "Inf")
    auth.creer_compte_admin(S.db, "adm@t.fr", MDP, "Ad", "Min")
    http = TestClient(main.app, base_url="http://testserver/api/v1", raise_server_exceptions=False)
    yield Passerelle(client=http), http, S
    main.definir_services(None)


def cpt(api, ident):
    return api[0].connecter(ident, MDP)


def test_connexion_donne_un_jeton_et_le_role_vient_de_la_base(api):
    c = cpt(api, "adm@t.fr")
    assert c["role"] == "admin" and c["token"]
    assert "mdp_hash" not in c and "sel" not in c
    with pytest.raises(ErreurAuth):
        api[0].connecter("adm@t.fr", "mauvais")


def test_sans_jeton_ou_jeton_invalide_acces_refuse(api):
    g, http, _ = api
    assert http.get("/admin/tableau").status_code == 401
    assert http.get("/admin/tableau", headers={"Authorization": "Bearer n_importe_quoi"}).status_code == 401
    with pytest.raises(AccesRefuse):
        g.tableau_admin({"token": "n_importe_quoi"})


def test_jeton_signe_avec_un_autre_secret_ou_expire_refuse(api):
    _, http, _ = api
    c = cpt(api, "adm@t.fr")
    faux = jwt.encode({"sub": str(c["id"]), "exp": time.time() + 600}, "autre-secret", algorithm="HS256")
    perime = jwt.encode({"sub": str(c["id"]), "exp": time.time() - 5}, securite.SECRET, algorithm="HS256")
    for t in (faux, perime):
        assert http.get("/admin/tableau", headers={"Authorization": f"Bearer {t}"}).status_code == 401


def test_roles_verifies_cote_serveur(api):
    g, http, _ = api
    p, i = cpt(api, "p1@t.fr"), cpt(api, "inf@t.fr")
    for compte, appel in [(p, g.tableau_admin), (i, g.tableau_admin), (p, g.liste_patientes), (i, g.formulaire)]:
        with pytest.raises(AccesRefuse):
            appel(compte)
    assert http.get("/admin/utilisateurs", headers={"Authorization": f"Bearer {p['token']}"}).status_code == 403


def test_id_ou_role_envoyes_par_le_client_sont_ignores(api):
    g, _, _ = api
    p = cpt(api, "p1@t.fr")
    # le seul identifiant d'identité est le jeton : modifier id/rôle dans le dictionnaire n'a aucun effet
    assert g.mon_profil({**p, "id": 999, "role": "admin"})["role"] == "patient"


def test_jeton_d_un_compte_desactive_refuse_immediatement(api):
    g, _, _ = api
    a, i = cpt(api, "adm@t.fr"), cpt(api, "inf@t.fr")
    g.changer_activation(a, i["id"], False)
    with pytest.raises(AccesRefuse):
        g.liste_patientes(i)


def test_jeton_renouvele_a_chaque_appel(api):
    g, _, _ = api
    c = cpt(api, "p1@t.fr")
    avant = c["token"]
    g.resume_patiente(c)
    assert c["token"] != avant
    assert securite.lire(c["token"])["sub"] == str(c["id"])


def test_dataframes_dates_et_cles_entieres_survivent_au_transport(api):
    g, _, S = api
    a, i, p = cpt(api, "adm@t.fr"), cpt(api, "inf@t.fr"), cpt(api, "p1@t.fr")
    g.enregistrer_suivi(p, {**FICHE, "temperature_c": 40.0})
    g.definir_autorisations(a, i["id"], [p["id_patient"]])
    liste = g.liste_patientes(i)
    assert isinstance(liste, pd.DataFrame) and liste["niveau"].dtype == float
    d = g.dossier(i, p["id_patient"])
    assert pd.api.types.is_datetime64_any_dtype(d["fiches"]["date"])
    assert set(g.infirmiers_actifs(i)) == {i["id"]}                       # clés entières conservées
    ev = g.evolution_patiente(p, 30)
    assert all(isinstance(j, date) for j in ev["jours_sans_suivi"]) and ev["predictions"] is None


def test_parcours_inscription_suivi_doublon_dossier(api):
    g, _, _ = api
    nv = g.inscrire_patiente("nouvelle@t.fr", MDP, "Nina", "Neuve", {**PROFIL, "date_debut_suivi": date.today()},
                             {"traitement": True, "modele": True})
    assert nv["role"] == "patient" and nv["token"]
    assert g.enregistrer_suivi(nv, FICHE)["niveau"] in (0, 1, 2)
    with pytest.raises(ValueError):
        g.enregistrer_suivi(nv, FICHE)
    g.enregistrer_suivi(nv, FICHE, correction=True)
    with pytest.raises(ValueError):
        g.enregistrer_suivi(nv, {**FICHE, "temperature_c": 50})


def test_erreurs_internes_sans_detail_et_documentation_desactivee(api, monkeypatch):
    _, http, S = api
    c = cpt(api, "p1@t.fr")
    monkeypatch.setattr(S, "resume_patiente", lambda compte: 1 / 0)
    r = http.get("/patiente/resume", headers={"Authorization": f"Bearer {c['token']}"})
    assert r.status_code == 500 and "division" not in r.text and "ZeroDivision" not in r.text
    assert http.get("/../docs").status_code == 404
    assert TestClient(main.app).get("/api/docs").status_code == 404


def test_entetes_de_securite_et_validation_des_corps(api):
    _, http, _ = api
    r = http.post("/auth/connexion", json={"identifiant": "x" * 500, "mdp": "y"})
    assert r.status_code == 422
    assert http.get("/auth/sante").headers["Cache-Control"] == "no-store"


def test_verrouillage_apres_echecs_repetes(api):
    g, _, _ = api
    for _ in range(auth.ECHECS_MAX):
        with pytest.raises(ErreurAuth):
            g.connecter("p2@t.fr", "faux")
    with pytest.raises(ErreurAuth):
        g.connecter("p2@t.fr", MDP)                  # même le bon mot de passe est refusé pendant le verrou
