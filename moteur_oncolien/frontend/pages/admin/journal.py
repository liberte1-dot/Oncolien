import streamlit as st

from frontend import session
from frontend.components import elements as el

G, c = session.G(), session.compte()
el.titre("Journal d'activité", "horloge", "Connexions, consultations de dossiers et modifications (500 dernières entrées).")
ok, j = session.appeler(G.journal, c)
if ok:
    if len(j) == 0:
        el.vide("Journal vide.")
    else:
        cols = [x for x in ("quand", "Utilisateur", "Action", "cible") if x in j.columns]
        st.dataframe(j.assign(quand=j["quand"].str.replace("T", " "))[cols].rename(columns={"quand": "Date", "cible": "Cible"}), hide_index=True, width="stretch")
