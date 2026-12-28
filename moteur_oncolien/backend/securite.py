"""Jetons de session (JWT HS256). Le jeton ne contient que l'identifiant du compte : le rôle est relu en base à chaque appel.
Expiration glissante : chaque réponse réémet un jeton ; 30 min d'inactivité pour les patientes, 20 min pour les professionnels,
et une durée de session absolue de 12 h."""
from __future__ import annotations
import hashlib
import hmac
import logging
import os
import secrets
import time

import jwt

log = logging.getLogger("oncolien.api")
SECRET = os.getenv("ONCOLIEN_SECRET_JWT")
if not SECRET:
    SECRET = secrets.token_urlsafe(48)
    log.warning("ONCOLIEN_SECRET_JWT n'est pas défini : secret aléatoire pour ce processus (les sessions sautent au redémarrage, "
                "et plusieurs processus ne partagent pas leurs sessions). À définir en production.")
INACTIVITE = {"patient": 30 * 60, "soignant": 20 * 60, "admin": 20 * 60}
DUREE_MAX = 12 * 3600


def marque(mdp_hash: str) -> str:
    """Change quand le mot de passe change : les anciens jetons deviennent invalides."""
    return hmac.new(SECRET.encode(), mdp_hash.encode(), hashlib.sha256).hexdigest()[:16]


def emettre(id_compte: int, role: str, debut: float | None = None, pw: str = "") -> str:
    maintenant = time.time()
    debut = debut or maintenant
    exp = min(maintenant + INACTIVITE.get(role, 20 * 60), debut + DUREE_MAX)
    return jwt.encode({"sub": str(id_compte), "role": role, "iat0": debut, "exp": exp, "pw": pw}, SECRET, algorithm="HS256")


def lire(token: str) -> dict:
    """Lève jwt.PyJWTError si le jeton est invalide ou expiré."""
    return jwt.decode(token, SECRET, algorithms=["HS256"], options={"require": ["exp", "sub"]})
