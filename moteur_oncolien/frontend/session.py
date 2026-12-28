"""État de session : identité gardée côté serveur Streamlit ; rôle revérifié par la passerelle à chaque appel."""
from __future__ import annotations
import time

import streamlit as st

from frontend.gateway import AccesRefuse, ErreurAuth, ErreurService, Passerelle, passerelle

INACTIVITE = {"patient": 30 * 60, "soignant": 20 * 60, "admin": 20 * 60}


@st.cache_resource
def G() -> Passerelle:
    return passerelle()


def compte() -> dict | None:
    return st.session_state.get("compte")


def ouvrir(c: dict):
    st.session_state["compte"] = c
    st.session_state["act"] = time.time()


def fermer():
    for k in list(st.session_state.keys()):
        del st.session_state[k]


def expire() -> bool:
    c = compte()
    return bool(c and time.time() - st.session_state.get("act", 0) > INACTIVITE[c["role"]])


def toucher():
    st.session_state["act"] = time.time()


def appeler(f, *a, **k):
    """Appelle la passerelle ; affiche les refus et erreurs métier sans planter la page. Retourne (ok, valeur)."""
    try:
        return True, f(*a, **k)
    except AccesRefuse as ex:
        st.error(str(ex))
        if "session" in str(ex).lower():
            fermer()
    except (ValueError, PermissionError) as ex:
        st.error(str(ex))
    except (ErreurAuth, ErreurService) as ex:
        st.error(str(ex))
    return False, None
