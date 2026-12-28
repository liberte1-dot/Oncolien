import streamlit as st

from frontend import session
from frontend.components import elements as el, profil

profil.afficher()
G, c = session.G(), session.compte()
ok, p = session.appeler(G.profil_medical_patiente, c)
if ok:
    st.markdown("#### Informations médicales initiales")
    st.caption("Renseignées à l'inscription ; pour les corriger, demandez à votre équipe soignante.")
    oui = lambda v: "—" if v is None else ("Oui" if v == 1 else "Non")
    lignes = {"Âge": p["age"], "Chimiothérapie": oui(p["chimio"]), "Métastases": oui(p["metastase"]),
              "Passage aux urgences (antécédent)": oui(p["antecedent_urgences"]), "Hospitalisation (antécédent)": oui(p["antecedent_hospitalisation"]),
              "Autres maladies": p["n_comorbidites"], "Début du suivi": p["date_debut_suivi"]}
    st.dataframe({"Information": list(lignes), "Valeur": [str(v) if v is not None else "—" for v in lignes.values()]}, hide_index=True, width="stretch")
