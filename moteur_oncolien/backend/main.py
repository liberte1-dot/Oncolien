"""API OncoLien (FastAPI) :  uvicorn backend.main:app --port 8000
Le rôle n'est jamais fourni par le client : il est lu en base à chaque requête (backend/services.py)."""
from __future__ import annotations
import logging
import sys
from datetime import date
from pathlib import Path
from typing import Optional

RACINE = Path(__file__).resolve().parent.parent
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

import jwt                                                           # noqa: E402
from fastapi import APIRouter, Depends, FastAPI, Header, Request, Response   # noqa: E402
from fastapi.responses import JSONResponse                           # noqa: E402
from pydantic import BaseModel, Field                                # noqa: E402

import auth                                                          # noqa: E402
from backend import securite                                         # noqa: E402
from backend.codec import encoder                                    # noqa: E402
from backend.constantes import ROLES                                 # noqa: E402
from backend.services import AccesRefuse, Services, services as creer_services   # noqa: E402

log = logging.getLogger("oncolien.api")
_S: Services | None = None


def S() -> Services:
    global _S
    if _S is None:
        _S = creer_services()
    return _S


def definir_services(s: Services | None):
    """Pour les tests : injecter des services déjà construits."""
    global _S
    _S = s


import os                                                            # noqa: E402
_DOCS = os.getenv("ONCOLIEN_DOCS", "0") == "1"      # documentation interactive : désactivée par défaut (production)
app = FastAPI(title="OncoLien API", version="1.0", docs_url="/api/docs" if _DOCS else None,
              redoc_url=None, openapi_url="/api/openapi.json" if _DOCS else None)


# ------------------------------------------------------------------ erreurs : jamais de détail interne vers le client
def _err(statut: int, detail: str, type_: str):
    return JSONResponse({"detail": detail, "type": type_}, status_code=statut)


@app.exception_handler(AccesRefuse)
async def _h_acces(_r: Request, e: AccesRefuse):
    return _err(403, str(e), "AccesRefuse")


@app.exception_handler(auth.ErreurAuth)
async def _h_auth(_r: Request, e: auth.ErreurAuth):
    return _err(400, str(e), "ErreurAuth")


@app.exception_handler(ValueError)
async def _h_val(_r: Request, e: ValueError):
    return _err(400, str(e), "ValueError")


@app.exception_handler(Exception)
async def _h_autre(_r: Request, e: Exception):
    log.exception("Erreur interne")
    return _err(500, "Erreur interne du serveur.", "Interne")


# ------------------------------------------------------------------ identité
class Moi(dict):
    """Compte minimal issu du jeton ; le rôle réel est revérifié par les services."""


def courant(request: Request, response: Response, authorization: Optional[str] = Header(default=None)) -> Moi:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise _NonConnecte()
    try:
        p = securite.lire(authorization.split(" ", 1)[1].strip())
        id_compte = int(p["sub"])
    except (jwt.PyJWTError, ValueError):
        raise _NonConnecte()
    c = S().db.compte_par_id(id_compte)
    if not c or not c["actif"] or p.get("pw") != securite.marque(c["mdp_hash"]):
        raise _NonConnecte()
    response.headers["X-Token"] = securite.emettre(id_compte, c["role"], p.get("iat0"), p["pw"])
    if c["doit_changer"] and not request.url.path.startswith("/api/v1/moi"):
        raise AccesRefuse("Changez d'abord votre mot de passe provisoire dans « Mon profil ».")
    return Moi(id=id_compte)


class _NonConnecte(Exception):
    pass


@app.exception_handler(_NonConnecte)
async def _h_nc(_r: Request, _e):
    return _err(401, "Votre session n'est plus valide. Veuillez vous reconnecter.", "AccesRefuse")


def ok(valeur=None):
    return encoder({"resultat": valeur})


# ------------------------------------------------------------------ modèles de corps de requête
class Connexion(BaseModel):
    identifiant: str = Field(max_length=200)
    mdp: str = Field(max_length=200)


class Inscription(Connexion):
    prenom: str = Field(max_length=100)
    nom: str = Field(max_length=100)
    profil: dict
    consentements: dict


class Identite(BaseModel):
    prenom: str = Field(max_length=100)
    nom: str = Field(max_length=100)


class ChangementMdp(BaseModel):
    ancien: str
    nouveau: str


class Suivi(BaseModel):
    fiche: dict
    remarque: str = Field(default="", max_length=500)
    correction: bool = False


class Question(BaseModel):
    question: str = Field(max_length=500)


class Note(BaseModel):
    texte: str = Field(max_length=1000)


class Evenement(BaseModel):
    type: str


class ActionAlerte(BaseModel):
    statut: Optional[str] = None
    affectee_a: Optional[int] = None
    retour: Optional[str] = None
    note: Optional[str] = None


class Consultation(BaseModel):
    id_patient: str
    jour: date
    motif: str = Field(max_length=300)
    compte_rendu: str = Field(default="", max_length=3000)
    statut: str


class NouvelUtilisateur(Connexion):
    role: str
    prenom: str
    nom: str


class ModifUtilisateur(Identite):
    role: Optional[str] = None


class Activation(BaseModel):
    actif: bool


class NouveauMdp(BaseModel):
    nouveau_mdp: str


class Autorisations(BaseModel):
    ids_patients: list[str]


def _jeton(compte: dict) -> dict:
    pw = securite.marque(S().db.compte_par_id(compte["id"])["mdp_hash"])
    return {**compte, "token": securite.emettre(compte["id"], compte["role"], pw=pw)}


# ------------------------------------------------------------------ routes publiques
pub = APIRouter(prefix="/api/v1/auth", tags=["authentification"])


@pub.post("/connexion")
def connexion(b: Connexion):
    try:
        c = S().connecter(b.identifiant, b.mdp)
    except auth.ErreurAuth as e:
        return _err(401, str(e), "ErreurAuth")
    return ok(_jeton(c))


@pub.post("/inscription")
def inscription(b: Inscription):
    return ok(_jeton(S().inscrire_patiente(b.identifiant, b.mdp, b.prenom, b.nom, b.profil, b.consentements)))


@pub.get("/sante", include_in_schema=False)
def sante():
    return {"etat": "ok"}


# ------------------------------------------------------------------ tous rôles
moi = APIRouter(prefix="/api/v1/moi", tags=["profil"], dependencies=[])


@moi.get("")
def mon_profil(c: Moi = Depends(courant)):
    return ok(S().mon_profil(c))


@moi.put("")
def modifier_profil(b: Identite, c: Moi = Depends(courant)):
    S().modifier_mon_profil(c, b.prenom, b.nom)
    return ok()


@moi.post("/mot-de-passe")
def changer_mdp(b: ChangementMdp, response: Response, c: Moi = Depends(courant)):
    S().changer_mon_mdp(c, b.ancien, b.nouveau)
    nouveau = S().db.compte_par_id(c["id"])
    response.headers["X-Token"] = securite.emettre(c["id"], nouveau["role"], pw=securite.marque(nouveau["mdp_hash"]))
    return ok()


@moi.get("/infirmiers")
def infirmiers(c: Moi = Depends(courant)):
    return ok(S().infirmiers_actifs(c))


# ------------------------------------------------------------------ patiente
pat = APIRouter(prefix="/api/v1/patiente", tags=["patiente"])


@pat.get("/formulaire")
def formulaire(c: Moi = Depends(courant)):
    return ok(S().formulaire(c))


@pat.get("/suivi-du-jour")
def suivi_du_jour(c: Moi = Depends(courant)):
    return ok(S().suivi_du_jour(c))


@pat.post("/suivis")
def enregistrer_suivi(b: Suivi, c: Moi = Depends(courant)):
    return ok(S().enregistrer_suivi(c, b.fiche, b.remarque, b.correction))


@pat.get("/resume")
def resume(c: Moi = Depends(courant)):
    return ok(S().resume_patiente(c))


@pat.get("/evolution")
def evolution(jours: int = 30, c: Moi = Depends(courant)):
    return ok(S().evolution_patiente(c, max(1, min(jours, 365))))


@pat.get("/profil-medical")
def profil_medical(c: Moi = Depends(courant)):
    return ok(S().profil_medical_patiente(c))


@pat.post("/assistant")
def assistant_(b: Question, c: Moi = Depends(courant)):
    return ok(S().repondre_assistant(c, b.question))


# ------------------------------------------------------------------ infirmier
sog = APIRouter(prefix="/api/v1/soignant", tags=["infirmier"])


@sog.get("/patientes")
def patientes(c: Moi = Depends(courant)):
    return ok(S().liste_patientes(c))


@sog.get("/tableau")
def tableau_s(c: Moi = Depends(courant)):
    return ok(S().tableau_soignant(c))


@sog.get("/patientes/{id_patient}/dossier")
def dossier(id_patient: str, c: Moi = Depends(courant)):
    return ok(S().dossier(c, id_patient))


@sog.get("/patientes/{id_patient}/grades/{jour}")
def grade_date(id_patient: str, jour: date, c: Moi = Depends(courant)):
    return ok(S().grade_a_la_date(c, id_patient, jour))


@sog.post("/patientes/{id_patient}/notes")
def note(id_patient: str, b: Note, c: Moi = Depends(courant)):
    S().ajouter_note(c, id_patient, b.texte)
    return ok()


@sog.post("/patientes/{id_patient}/evenements")
def evenement(id_patient: str, b: Evenement, c: Moi = Depends(courant)):
    if b.type not in ("urgence", "hospitalisation"):
        raise ValueError("Type d'événement inconnu.")
    S().declarer_evenement(c, id_patient, b.type)
    return ok()


@sog.get("/alertes")
def alertes(c: Moi = Depends(courant)):
    return ok(S().alertes_soignant(c))


@sog.patch("/alertes/{id_alerte}")
def agir_alerte(id_alerte: int, b: ActionAlerte, c: Moi = Depends(courant)):
    S().agir_alerte(c, id_alerte, b.statut, b.affectee_a, b.retour, b.note)
    return ok()


@sog.get("/consultations")
def consultations(c: Moi = Depends(courant)):
    return ok(S().consultations_soignant(c))


@sog.post("/consultations")
def nouvelle_consultation(b: Consultation, c: Moi = Depends(courant)):
    S().enregistrer_consultation(c, b.id_patient, b.jour, b.motif, b.compte_rendu, b.statut)
    return ok()


@sog.get("/statistiques")
def stats_s(c: Moi = Depends(courant)):
    return ok(S().statistiques_soignant(c))


# ------------------------------------------------------------------ administrateur
adm = APIRouter(prefix="/api/v1/admin", tags=["administrateur"])


@adm.get("/tableau")
def tableau_a(c: Moi = Depends(courant)):
    return ok(S().tableau_admin(c))


@adm.get("/utilisateurs")
def utilisateurs(c: Moi = Depends(courant)):
    return ok(S().utilisateurs(c))


@adm.post("/utilisateurs")
def creer_utilisateur(b: NouvelUtilisateur, c: Moi = Depends(courant)):
    S().creer_utilisateur(c, b.role, b.identifiant, b.mdp, b.prenom, b.nom)
    return ok()


@adm.put("/utilisateurs/{id_compte}")
def modifier_utilisateur(id_compte: int, b: ModifUtilisateur, c: Moi = Depends(courant)):
    S().modifier_utilisateur(c, id_compte, b.prenom, b.nom, b.role)
    return ok()


@adm.put("/utilisateurs/{id_compte}/activation")
def activation(id_compte: int, b: Activation, c: Moi = Depends(courant)):
    S().changer_activation(c, id_compte, b.actif)
    return ok()


@adm.put("/utilisateurs/{id_compte}/mot-de-passe")
def reinit_mdp(id_compte: int, b: NouveauMdp, c: Moi = Depends(courant)):
    S().reinitialiser_mdp_utilisateur(c, id_compte, b.nouveau_mdp)
    return ok()


@adm.get("/patientes")
def patientes_a(c: Moi = Depends(courant)):
    return ok(S().patientes_pour_autorisation(c))


@adm.get("/utilisateurs/{id_compte}/autorisations")
def autorisations(id_compte: int, c: Moi = Depends(courant)):
    return ok(S().autorisations_de(c, id_compte))


@adm.put("/utilisateurs/{id_compte}/autorisations")
def definir_autorisations(id_compte: int, b: Autorisations, c: Moi = Depends(courant)):
    S().definir_autorisations(c, id_compte, b.ids_patients)
    return ok()


@adm.get("/parametres")
def parametres(c: Moi = Depends(courant)):
    return ok(S().parametres(c))


@adm.get("/journal")
def journal(n: int = 500, c: Moi = Depends(courant)):
    return ok(S().journal(c, max(1, min(n, 2000))))


@adm.get("/statistiques")
def stats_a(c: Moi = Depends(courant)):
    return ok(S().statistiques_admin(c))


for r in (pub, moi, pat, sog, adm):
    app.include_router(r)


@app.middleware("http")
async def entetes_securite(request: Request, call_next):
    rep = await call_next(request)
    rep.headers["Cache-Control"] = "no-store"          # données de santé : jamais en cache
    rep.headers["X-Content-Type-Options"] = "nosniff"
    rep.headers.setdefault("Access-Control-Expose-Headers", "X-Token")
    return rep
