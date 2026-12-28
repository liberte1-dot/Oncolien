"""Un test par bug trouvé à l'audit."""
import shutil
import sys
import threading
from pathlib import Path

import openpyxl
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_api import FICHE, MDP, PROFIL, api, cpt          # noqa: F401
import auth
import config
from frontend.gateway import AccesRefuse
from regles import load_regles, valider_fiche

PROFIL_API = {k: v for k, v in PROFIL.items()}
CONSENT = {"traitement": True, "modele": True}


def test_inscriptions_simultanees_dossiers_distincts(api):
    S = api[2]
    res = []

    def inscrire(k):
        res.append(auth.creer_compte_patient(S.db, f"u{k}@t.fr", MDP, "A", "B", {}, CONSENT)[1])

    fils = [threading.Thread(target=inscrire, args=(k,)) for k in range(12)]
    [f.start() for f in fils]
    [f.join() for f in fils]
    assert len(res) == 12 and len(set(res)) == 12


def test_nouvelle_patiente_rattachee_a_un_infirmier(api):
    G = api[0]
    p = G.inscrire_patiente("n@t.fr", MDP, "A", "B", PROFIL_API, CONSENT)
    G.enregistrer_suivi(p, {**FICHE, "temperature_c": 39.5})
    assert p["id_patient"] in set(G.alertes_soignant(cpt(api, "inf@t.fr"))["id_patient"])


def test_alerte_cloturee_rouverte_et_retour_accepte(api):
    G = api[0]
    p, i = cpt(api, "p1@t.fr"), cpt(api, "inf@t.fr")
    G.enregistrer_suivi(p, {**FICHE, "temperature_c": 37.7})
    ida = int(G.alertes_soignant(i).iloc[0]["id"])
    G.agir_alerte(i, ida, "cloturee", retour="fausse_alerte")
    G.enregistrer_suivi(p, FICHE, correction=True)                      # repasse au vert
    G.enregistrer_suivi(p, {**FICHE, "temperature_c": 39.5}, correction=True)
    al = G.alertes_soignant(i).iloc[0]
    assert al["statut"] == "nouvelle" and al["niveau"] == 2
    with pytest.raises(ValueError):
        G.agir_alerte(i, ida, "cloturee", retour="n'importe quoi")


def test_refus_du_modele_respecte(api):
    S = api[2]
    appels = []
    S.S.predicteur.predire = lambda h: appels.append(1)
    api[0].enregistrer_suivi(cpt(api, "p1@t.fr"), FICHE)              # p1 a refusé le modèle
    assert appels == []


def test_champ_inconnu_ignore_et_texte_refuse(api):
    G, S = api[0], api[2]
    p = cpt(api, "p1@t.fr")
    G.enregistrer_suivi(p, {**FICHE, "date": "abc"})
    assert "date" not in S.db.fiche(p["id_patient"], __import__("datetime").date.today())
    for mauvais in ({"temperature_c": "39"}, {"temperature_c": 35.05}, {"niveau_appetit": 3.5}, {"traitement_pris": 0.5}):
        with pytest.raises(ValueError):
            G.enregistrer_suivi(p, {**FICHE, **mauvais}, correction=True)


def test_parametre_mal_orthographie_refuse(tmp_path):
    copie = tmp_path / "r.xlsx"
    shutil.copy(config.REGLES_PATH, copie)
    wb = openpyxl.load_workbook(copie)
    for ligne in wb["Parametres"].iter_rows(min_row=2):
        if ligne[0].value == "rouge_direct":
            ligne[1].value = "temperature"
    wb.save(copie)
    with pytest.raises(ValueError, match="inconnue"):
        load_regles(copie)


def test_mot_de_passe_provisoire_et_ancien_jeton(api):
    G, S = api[0], api[2]
    ancien = cpt(api, "p1@t.fr")
    auth.reinitialiser_mdp(S.db, "p1@t.fr", "Provisoire1")
    with pytest.raises(AccesRefuse):
        G.mon_profil(ancien)
    c = G.connecter("p1@t.fr", "Provisoire1")
    assert c["doit_changer"]
    with pytest.raises((AccesRefuse, ValueError)):
        G.formulaire(c)
    G.changer_mon_mdp(c, "Provisoire1", "Definitif12")
    assert G.formulaire(c)                                            # le nouveau jeton fonctionne


def test_profil_invalide_refuse(api):
    with pytest.raises(ValueError):
        api[0].inscrire_patiente("x@t.fr", MDP, "A", "B", {**PROFIL_API, "age": "abc"}, CONSENT)
    assert api[2].db.compte("x@t.fr") is None
