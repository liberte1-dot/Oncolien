"""Client de l'API OncoLien : la SEULE chose que l'interface utilise pour lire ou écrire des données.
Mêmes méthodes qu'avant (les pages n'ont pas changé) ; chaque appel est une requête HTTP authentifiée par jeton.
Le jeton vit dans le dictionnaire `compte` gardé côté serveur Streamlit (jamais envoyé au navigateur) et est renouvelé
à chaque réponse (expiration glissante). Les droits sont vérifiés par l'API, pas ici.
Adresse de l'API : variable ONCOLIEN_API_URL (défaut http://127.0.0.1:8000)."""
from __future__ import annotations
import os
import sys
from datetime import date
from pathlib import Path

import httpx

RACINE = Path(__file__).resolve().parent.parent
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from backend.codec import decoder                                          # noqa: E402
from backend.constantes import ACTIONS, ROLES, STATUTS_ALERTE              # noqa: E402,F401

RISQUE_PATIENTE = os.getenv("ONCOLIEN_RISQUE_PATIENTE", "0") == "1"       # même variable que le serveur (affichage seulement)
API_URL = os.getenv("ONCOLIEN_API_URL", "http://127.0.0.1:8000").rstrip("/")


class AccesRefuse(PermissionError):
    """L'utilisateur n'a pas le droit de faire cela, ou sa session n'est plus valide (message affichable)."""


class ErreurAuth(Exception):
    """Erreur d'authentification ou de compte (message destiné à l'utilisateur)."""


class ErreurService(Exception):
    """L'API est injoignable ou a échoué."""


class Passerelle:
    def __init__(self, url: str = API_URL, client: httpx.Client | None = None):
        self.http = client or httpx.Client(base_url=url + "/api/v1", timeout=30.0, trust_env=False)   # jamais de proxy système vers l'API interne

    # ------------------------------------------------------------------ transport
    def _appel(self, methode: str, chemin: str, compte: dict | None = None, corps: dict | None = None, params: dict | None = None):
        entetes = {"Authorization": f"Bearer {compte['token']}"} if compte and compte.get("token") else {}
        try:
            r = self.http.request(methode, chemin, headers=entetes, json=corps, params=params)
        except httpx.HTTPError as e:
            raise ErreurService("Le service OncoLien est momentanément injoignable. Réessayez dans un instant.") from e
        if compte is not None and r.headers.get("X-Token"):
            compte["token"] = r.headers["X-Token"]               # session glissante
        if r.status_code >= 400:
            try:
                d = r.json()
                msg, typ = d.get("detail", "Erreur."), d.get("type", "")
            except ValueError:
                msg, typ = "Erreur du service.", ""
            if isinstance(msg, list):                                # erreur de validation du serveur
                msg, typ = "Les informations envoyées ne sont pas valides.", "ValueError"
            if r.status_code in (401, 403) and typ == "AccesRefuse":
                raise AccesRefuse(msg)
            if typ == "ErreurAuth":
                raise ErreurAuth(msg)
            if r.status_code == 422:
                raise ValueError("Les informations envoyées ne sont pas valides.")
            if r.status_code >= 500:
                raise ErreurService("Le service OncoLien a rencontré une erreur. Réessayez ou contactez l'administrateur.")
            raise ValueError(msg)
        return decoder(r.json())["resultat"]

    def _get(self, chemin, compte, **params):
        return self._appel("GET", chemin, compte, params=params or None)

    def _envoi(self, methode, chemin, compte, corps):
        return self._appel(methode, chemin, compte, corps=corps)

    # ------------------------------------------------------------------ authentification
    def connecter(self, identifiant: str, mdp: str) -> dict:
        return self._appel("POST", "/auth/connexion", None, {"identifiant": identifiant, "mdp": mdp})

    def inscrire_patiente(self, identifiant, mdp, prenom, nom, profil, consentements) -> dict:
        profil = {k: (v.isoformat() if isinstance(v, date) else v) for k, v in profil.items()}
        return self._appel("POST", "/auth/inscription", None, {"identifiant": identifiant, "mdp": mdp, "prenom": prenom, "nom": nom,
                                                               "profil": profil, "consentements": consentements})

    # ------------------------------------------------------------------ profil (tous les rôles)
    def mon_profil(self, compte): return self._get("/moi", compte)
    def modifier_mon_profil(self, compte, prenom, nom): self._envoi("PUT", "/moi", compte, {"prenom": prenom, "nom": nom})
    def changer_mon_mdp(self, compte, ancien, nouveau): self._envoi("POST", "/moi/mot-de-passe", compte, {"ancien": ancien, "nouveau": nouveau})
    def infirmiers_actifs(self, compte): return self._get("/moi/infirmiers", compte)

    # ------------------------------------------------------------------ patiente
    def formulaire(self, compte): return self._get("/patiente/formulaire", compte)
    def suivi_du_jour(self, compte): return self._get("/patiente/suivi-du-jour", compte)

    def enregistrer_suivi(self, compte, fiche, remarque="", correction=False):
        return self._envoi("POST", "/patiente/suivis", compte, {"fiche": fiche, "remarque": remarque, "correction": correction})

    def resume_patiente(self, compte): return self._get("/patiente/resume", compte)
    def evolution_patiente(self, compte, jours): return self._get("/patiente/evolution", compte, jours=jours)
    def profil_medical_patiente(self, compte): return self._get("/patiente/profil-medical", compte)
    def repondre_assistant(self, compte, question): return self._envoi("POST", "/patiente/assistant", compte, {"question": question})

    # ------------------------------------------------------------------ infirmier
    def liste_patientes(self, compte): return self._get("/soignant/patientes", compte)
    def tableau_soignant(self, compte): return self._get("/soignant/tableau", compte)
    def dossier(self, compte, id_patient): return self._get(f"/soignant/patientes/{id_patient}/dossier", compte)
    def grade_a_la_date(self, compte, id_patient, jour): return self._get(f"/soignant/patientes/{id_patient}/grades/{jour.isoformat()}", compte)
    def ajouter_note(self, compte, id_patient, texte): self._envoi("POST", f"/soignant/patientes/{id_patient}/notes", compte, {"texte": texte})
    def declarer_evenement(self, compte, id_patient, type_): self._envoi("POST", f"/soignant/patientes/{id_patient}/evenements", compte, {"type": type_})
    def alertes_soignant(self, compte): return self._get("/soignant/alertes", compte)

    def agir_alerte(self, compte, id_alerte, statut=None, affectee_a=None, retour=None, note=None):
        self._envoi("PATCH", f"/soignant/alertes/{id_alerte}", compte, {"statut": statut, "affectee_a": affectee_a, "retour": retour, "note": note})

    def consultations_soignant(self, compte): return self._get("/soignant/consultations", compte)

    def enregistrer_consultation(self, compte, id_patient, jour, motif, compte_rendu, statut):
        self._envoi("POST", "/soignant/consultations", compte, {"id_patient": id_patient, "jour": jour.isoformat(), "motif": motif,
                                                                 "compte_rendu": compte_rendu, "statut": statut})

    def statistiques_soignant(self, compte): return self._get("/soignant/statistiques", compte)

    # ------------------------------------------------------------------ administrateur
    def tableau_admin(self, compte): return self._get("/admin/tableau", compte)
    def utilisateurs(self, compte): return self._get("/admin/utilisateurs", compte)

    def creer_utilisateur(self, compte, role, identifiant, mdp, prenom, nom):
        self._envoi("POST", "/admin/utilisateurs", compte, {"role": role, "identifiant": identifiant, "mdp": mdp, "prenom": prenom, "nom": nom})

    def modifier_utilisateur(self, compte, id_compte, prenom, nom, role=None):
        self._envoi("PUT", f"/admin/utilisateurs/{id_compte}", compte, {"prenom": prenom, "nom": nom, "role": role})

    def changer_activation(self, compte, id_compte, actif): self._envoi("PUT", f"/admin/utilisateurs/{id_compte}/activation", compte, {"actif": actif})

    def reinitialiser_mdp_utilisateur(self, compte, id_compte, nouveau_mdp):
        self._envoi("PUT", f"/admin/utilisateurs/{id_compte}/mot-de-passe", compte, {"nouveau_mdp": nouveau_mdp})

    def patientes_pour_autorisation(self, compte): return self._get("/admin/patientes", compte)
    def autorisations_de(self, compte, id_soignant): return self._get(f"/admin/utilisateurs/{id_soignant}/autorisations", compte)

    def definir_autorisations(self, compte, id_soignant, ids_patients):
        self._envoi("PUT", f"/admin/utilisateurs/{id_soignant}/autorisations", compte, {"ids_patients": list(ids_patients)})

    def parametres(self, compte): return self._get("/admin/parametres", compte)
    def journal(self, compte, n=500): return self._get("/admin/journal", compte, n=n)
    def statistiques_admin(self, compte): return self._get("/admin/statistiques", compte)


def passerelle(url: str | None = None) -> Passerelle:
    return Passerelle(url or API_URL)
