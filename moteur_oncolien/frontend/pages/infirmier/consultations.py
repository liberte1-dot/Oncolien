from datetime import date

import streamlit as st

from frontend import session
from frontend.components import elements as el

G, c = session.G(), session.compte()
el.titre("Consultations", "agenda")
ok, liste = session.appeler(G.liste_patientes, c)
if not ok:
    st.stop()
with st.form("consult", clear_on_submit=True):
    st.markdown("**Enregistrer une consultation**")
    noms = dict(zip(liste["id_patient"], liste["patient"]))
    p = st.selectbox("Patiente", list(noms), format_func=noms.get) if noms else None
    c1, c2 = st.columns(2)
    jour = c1.date_input("Date", value=date.today())
    statut = c2.selectbox("Statut", ["réalisée", "planifiée", "annulée"])
    motif = st.text_input("Motif *")
    cr = st.text_area("Compte rendu", max_chars=3000)
    if st.form_submit_button("Enregistrer", type="primary") and p:
        ok, _ = session.appeler(G.enregistrer_consultation, c, p, jour, motif, cr, statut)
        if ok:
            st.success("Consultation enregistrée.")
ok, k = session.appeler(G.consultations_soignant, c)
if ok and len(k):
    st.dataframe(k[["date", "patiente", "motif", "statut", "compte_rendu"]].rename(columns={"date": "Date", "patiente": "Patiente", "motif": "Motif",
                 "statut": "Statut", "compte_rendu": "Compte rendu"}).iloc[::-1], hide_index=True, width="stretch")
else:
    el.vide("Aucune consultation enregistrée.")
