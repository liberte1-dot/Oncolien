"""Comptes et authentification (prototype).

- Mots de passe hachés avec scrypt (bibliothèque standard), sel aléatoire par compte.
- Verrouillage temporaire après 5 échecs consécutifs.
- Les patients créent leur compte (profil + consentements) ; les soignants sont créés par un administrateur.
- « Mot de passe oublié » : réinitialisation par le centre (pas d'envoi d'e-mail dans cette version).

Les textes de consentement sont PROVISOIRES : à faire valider par le DPO / un juriste avant tout usage réel.
"""
from __future__ import annotations
import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta

from db import DB

ECHECS_MAX = 5
VERROU_MINUTES = 15
MDP_MIN = 8
VERSION_CONSENTEMENT = "provisoire-2026-12"

from backend.constantes import FINALITES  # noqa: E402

_SCRYPT = dict(n=2 ** 14, r=8, p=1, dklen=32)
_ID_RE = re.compile(r"^(?:[^@\s]+@[^@\s]+\.[^@\s]+|\+?[0-9][0-9 .\-]{6,18}[0-9]|[a-z0-9][a-z0-9._\-]{2,31})$")


class ErreurAuth(Exception):
    """Message destiné à l'utilisateur."""


def _hacher(mdp: str, sel: bytes) -> str:
    return hashlib.scrypt(mdp.encode("utf-8"), salt=sel, **_SCRYPT, maxmem=64 * 1024 * 1024).hex()


# Hachage factice pour que « compte inconnu » et « mauvais mot de passe » prennent le même temps
_SEL_FACTICE = os.urandom(16)
_HASH_FACTICE = _hacher("factice", _SEL_FACTICE)


def normaliser_identifiant(ident: str) -> str:
    ident = (ident or "").strip()
    if "@" in ident or re.search(r"[A-Za-z]", ident):
        return ident.lower()                      # e-mail ou identifiant : insensible à la casse
    return re.sub(r"[ .\-]", "", ident)           # téléphone : séparateurs retirés


def verifier_mdp_politique(mdp: str):
    if len(mdp or "") < MDP_MIN:
        raise ErreurAuth(f"Le mot de passe doit contenir au moins {MDP_MIN} caractères.")
    if not re.search(r"[A-Za-z]", mdp) or not re.search(r"\d", mdp):
        raise ErreurAuth("Le mot de passe doit contenir au moins une lettre et un chiffre.")


def _creer(db: DB, role: str, identifiant: str, mdp: str, prenom: str, nom: str, id_patient=None) -> int:
    ident = normaliser_identifiant(identifiant)
    if not _ID_RE.match(ident):
        raise ErreurAuth("Identifiant invalide : saisissez une adresse e-mail, un numéro de téléphone ou un identifiant (lettres, chiffres, point, tiret).")
    verifier_mdp_politique(mdp)
    if db.compte(ident):
        raise ErreurAuth("Un compte existe déjà avec cet identifiant.")
    sel = secrets.token_bytes(16)
    try:
        return db.ajouter_compte(role, ident, sel.hex(), _hacher(mdp, sel), prenom.strip(), nom.strip(), id_patient)
    except Exception:
        if db.compte(ident):                     # deux créations au même instant
            raise ErreurAuth("Un compte existe déjà avec cet identifiant.") from None
        raise


def creer_compte_patient(db: DB, identifiant: str, mdp: str, prenom: str, nom: str, profil: dict,
                         consentements: dict[str, bool]) -> tuple[int, str]:
    """Crée le compte et le dossier patient. Le consentement « traitement » est obligatoire."""
    if not (prenom or "").strip() or not (nom or "").strip():
        raise ErreurAuth("Le prénom et le nom sont obligatoires.")
    if not consentements.get("traitement"):
        raise ErreurAuth("Le consentement au traitement de vos données de santé est nécessaire pour utiliser le suivi.")
    id_patient = db.reserver_id_patient()
    try:
        id_compte = _creer(db, "patient", identifiant, mdp, prenom, nom, id_patient)
    except Exception:
        db.supprimer_patient_reserve(id_patient)
        raise
    # le code historique du patient n'est plus utilisé pour se connecter : valeur aléatoire
    db.ajouter_patient(id_patient, secrets.token_hex(8), profil)
    for finalite in FINALITES:
        db.ajouter_consentement(id_compte, finalite, bool(consentements.get(finalite)), VERSION_CONSENTEMENT)
    db.affecter_orphelines()
    db.journaliser(id_compte, "creation_compte", id_patient)
    return id_compte, id_patient


def creer_compte_soignant(db: DB, identifiant: str, mdp: str, prenom: str, nom: str) -> int:
    id_compte = _creer(db, "soignant", identifiant, mdp, prenom, nom)
    db.affecter_orphelines()
    db.journaliser(id_compte, "creation_compte_soignant", "")
    return id_compte


def creer_compte_admin(db: DB, identifiant: str, mdp: str, prenom: str, nom: str) -> int:
    id_compte = _creer(db, "admin", identifiant, mdp, prenom, nom)
    db.journaliser(id_compte, "creation_compte_admin", "")
    return id_compte


def changer_mdp(db: DB, id_compte: int, ancien: str, nouveau: str):
    """Changement par la personne elle-même : l'ancien mot de passe est exigé."""
    c = db.compte_par_id(id_compte)
    if not c or not hmac.compare_digest(_hacher(ancien or "", bytes.fromhex(c["sel"])), c["mdp_hash"]):
        raise ErreurAuth("L'ancien mot de passe est incorrect.")
    verifier_mdp_politique(nouveau)
    if nouveau == ancien:
        raise ErreurAuth("Le nouveau mot de passe doit être différent de l'ancien.")
    sel = secrets.token_bytes(16)
    db.maj_compte(id_compte, sel=sel.hex(), mdp_hash=_hacher(nouveau, sel), echecs=0, verrou_jusqua=None, doit_changer=0)
    db.journaliser(id_compte, "changement_mdp", "")


def connecter(db: DB, identifiant: str, mdp: str, role: str | None = None) -> dict:
    """Retourne le compte si les identifiants sont bons, sinon lève ErreurAuth.
    Le rôle est lu dans la base : l'interface ne le choisit jamais (role ne sert qu'aux tests de séparation)."""
    ident = normaliser_identifiant(identifiant)
    c = db.compte(ident)
    maintenant = datetime.now()
    if c and c["verrou_jusqua"] and datetime.fromisoformat(c["verrou_jusqua"]) > maintenant:
        restant = int((datetime.fromisoformat(c["verrou_jusqua"]) - maintenant).total_seconds() // 60) + 1
        _hacher(mdp or "", _SEL_FACTICE)
        raise ErreurAuth(f"Compte temporairement verrouillé après plusieurs échecs. Réessayez dans {restant} min.")
    sel_hex, h_attendu = (c["sel"], c["mdp_hash"]) if c else (_SEL_FACTICE.hex(), _HASH_FACTICE)
    h = _hacher(mdp or "", bytes.fromhex(sel_hex))
    ok = hmac.compare_digest(h, h_attendu) and bool(c) and (role is None or c["role"] == role) and bool(c["actif"])
    if not ok:
        if c:
            echecs = (c["echecs"] or 0) + 1
            verrou = (maintenant + timedelta(minutes=VERROU_MINUTES)).isoformat(timespec="seconds") if echecs >= ECHECS_MAX else None
            db.maj_compte(c["id"], echecs=0 if verrou else echecs, verrou_jusqua=verrou)
            db.journaliser(c["id"], "connexion_echec", role or "")
        raise ErreurAuth("Identifiant ou mot de passe incorrect.")
    db.maj_compte(c["id"], echecs=0, verrou_jusqua=None)
    db.journaliser(c["id"], "connexion", c["role"])
    return c


def reinitialiser_mdp(db: DB, identifiant: str, nouveau_mdp: str):
    """Réservé au centre (administrateur) : pas de réinitialisation libre en ligne dans cette version."""
    ident = normaliser_identifiant(identifiant)
    c = db.compte(ident)
    if not c:
        raise ErreurAuth("Compte introuvable.")
    verifier_mdp_politique(nouveau_mdp)
    sel = secrets.token_bytes(16)
    db.maj_compte(c["id"], sel=sel.hex(), mdp_hash=_hacher(nouveau_mdp, sel), echecs=0, verrou_jusqua=None, doit_changer=1)
    db.journaliser(c["id"], "reinitialisation_mdp", "")
