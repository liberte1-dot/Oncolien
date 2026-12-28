"""Services du serveur : droits par rôle, dossiers autorisés, doublons, protection du dernier admin."""
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import auth
from backend.services import AccesRefuse, Services
from service import creer_service

PROFIL = {"age": 50.0, "metastase": 0.0, "chimio": 0.0, "antecedent_urgences": 0.0, "antecedent_hospitalisation": 0.0,
          "date_debut_suivi": date.today()}
FICHE = {"nausee_vomissement": 1, "douleurs_dyspnee_insomnies": 1, "niveau_constipation": 1, "niveau_diarrhees": 1,
         "capacite_physique": 8, "capacite_travail_loisirs": 8, "etat_emotionnel": 8, "capacite_cognitive": 8,
         "capacite_sociale": 8, "niveau_fatigue": 8, "niveau_appetit": 8, "temperature_c": 36.8, "traitement_pris": 1}


@pytest.fixture
def g(base):
    G = Services(creer_service(db_path=base))
    for n in (1, 2):
        auth.creer_compte_patient(G.db, f"p{n}@t.fr", "Motdepasse1", f"P{n}", "Test", PROFIL, {"traitement": True, "modele": False})
    auth.creer_compte_soignant(G.db, "inf@t.fr", "Motdepasse1", "Ines", "Inf")
    auth.creer_compte_admin(G.db, "adm@t.fr", "Motdepasse1", "Ad", "Min")
    return G


def cpt(g, ident):
    return g.connecter(ident, "Motdepasse1")


def test_role_lu_en_base_et_refus_croises(g):
    p, i, a = cpt(g, "p1@t.fr"), cpt(g, "inf@t.fr"), cpt(g, "adm@t.fr")
    assert (p["role"], i["role"], a["role"]) == ("patient", "soignant", "admin")
    with pytest.raises(AccesRefuse):
        g.tableau_admin(i)
    with pytest.raises(AccesRefuse):
        g.liste_patientes(p)
    with pytest.raises(AccesRefuse):
        g.formulaire(a)


def test_role_falsifie_dans_la_session_est_ignore(g):
    p = cpt(g, "p1@t.fr")
    faux = {**p, "role": "admin"}
    with pytest.raises(AccesRefuse):
        g.utilisateurs(faux)


def test_dossier_non_autorise_refuse_puis_autorise(g):
    i, a = cpt(g, "inf@t.fr"), cpt(g, "adm@t.fr")
    pid = cpt(g, "p1@t.fr")["id_patient"]
    g.definir_autorisations(a, i["id"], [])      # les patientes sont rattachées automatiquement : on retire
    with pytest.raises(AccesRefuse):
        g.dossier(i, pid)
    g.definir_autorisations(a, i["id"], [pid])
    assert g.dossier(i, pid)["id_patient"] == pid
    assert list(g.liste_patientes(i)["id_patient"]) == [pid]


def test_doublon_de_suivi_refuse_sans_correction(g):
    p = cpt(g, "p1@t.fr")
    assert g.enregistrer_suivi(p, FICHE)["niveau"] in (0, 1, 2)
    with pytest.raises(ValueError):
        g.enregistrer_suivi(p, FICHE)
    g.enregistrer_suivi(p, {**FICHE, "temperature_c": 37.0}, correction=True)


def test_valeur_hors_bornes_refusee(g):
    with pytest.raises(ValueError):
        g.enregistrer_suivi(cpt(g, "p1@t.fr"), {**FICHE, "temperature_c": 50})


def test_dernier_admin_protege(g):
    a = cpt(g, "adm@t.fr")
    with pytest.raises(ValueError):
        g.changer_activation(a, a["id"], False)
    with pytest.raises(ValueError):
        g.modifier_utilisateur(a, a["id"], "Ad", "Min", "soignant")


def test_compte_desactive_perd_ses_droits_immediatement(g):
    a, i = cpt(g, "adm@t.fr"), cpt(g, "inf@t.fr")
    g.changer_activation(a, i["id"], False)
    with pytest.raises(AccesRefuse):
        g.liste_patientes(i)


def test_affectation_alerte_reservee_a_un_infirmier_actif(g):
    a, i, p = cpt(g, "adm@t.fr"), cpt(g, "inf@t.fr"), cpt(g, "p1@t.fr")
    g.definir_autorisations(a, i["id"], [p["id_patient"]])
    g.enregistrer_suivi(p, {**FICHE, "temperature_c": 40.0})
    al = g.alertes_soignant(i)
    assert len(al) >= 1
    with pytest.raises(ValueError):
        g.agir_alerte(i, int(al.iloc[0]["id"]), affectee_a=p["id"])
    g.agir_alerte(i, int(al.iloc[0]["id"]), statut="en_cours", affectee_a=i["id"])
    assert g.alertes_soignant(i).iloc[0]["statut"] == "en_cours"


def test_patiente_ne_voit_pas_le_risque_par_defaut(g):
    p = cpt(g, "p1@t.fr")
    g.enregistrer_suivi(p, FICHE)
    ev = g.evolution_patiente(p, 30)
    assert ev["predictions"] is None and ev["risque_visible"] is False


def test_changement_mdp_et_role_patiente_non_convertible(g):
    a, p = cpt(g, "adm@t.fr"), cpt(g, "p1@t.fr")
    g.changer_mon_mdp(p, "Motdepasse1", "Nouveau2026")
    assert g.connecter("p1@t.fr", "Nouveau2026")["id"] == p["id"]
    with pytest.raises(ValueError):
        g.modifier_utilisateur(a, p["id"], "P1", "Test", "admin")
