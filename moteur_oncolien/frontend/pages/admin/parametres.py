import streamlit as st

from frontend import session
from frontend.components import elements as el

G, c = session.G(), session.compte()
el.titre("Paramètres et supervision", "reglage", "Lecture seule : les paramètres se modifient dans la configuration du serveur.")
ok, p = session.appeler(G.parametres, c)
if not ok:
    st.stop()
st.markdown("#### Versions")
st.dataframe({"Élément": list(p["versions"]), "Valeur": list(p["versions"].values())}, hide_index=True, width="stretch")
st.markdown("#### Paramètres généraux")
st.dataframe({"Paramètre": list(p["generaux"]), "Valeur": list(p["generaux"].values())}, hide_index=True, width="stretch")
with st.expander("Règles cliniques actuelles (provisoires)"):
    st.dataframe(p["regles"], hide_index=True, width="stretch")
