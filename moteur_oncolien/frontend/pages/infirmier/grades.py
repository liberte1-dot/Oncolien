import streamlit as st

from frontend import session, theme
from frontend.components import elements as el

el.titre("Grades et règles", "ruban", "Le grade vient du moteur de règles cliniques (provisoire, en attendant le système expert).")
for n in (0, 1, 2):
    g = theme.GRADES[n]
    st.markdown(f'{el.grade(n)}', unsafe_allow_html=True)
from backend.constantes import MESSAGES
for n in (0, 1, 2):
    st.write(f"{theme.GRADES[n]['nom']} : {MESSAGES[n]}")
el.note("Règle de sécurité : un faible risque du modèle n'annule jamais un signe clinique urgent ; le modèle ne peut que faire passer de Grade 1 à Grade 2.")
G, c = session.G(), session.compte()
ok, d = session.appeler(G.liste_patientes, c)
st.caption("L'explication détaillée et l'historique d'un grade se trouvent dans le dossier de la patiente, onglet Grades.")
