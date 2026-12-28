import streamlit as st

from frontend import session
from frontend.components import elements as el

G, c = session.G(), session.compte()
ok, r = session.appeler(G.resume_patiente, c)
if not ok:
    st.stop()
el.banniere(f"Bonjour {c['prenom']}", "Bienvenue sur votre espace de suivi. Votre fiche quotidienne aide votre équipe à mieux vous accompagner.")
g1, g2, g3 = st.columns(3)
with g1:
    if r["dernier_suivi"]:
        el.carte(f'<div class="val" style="font-size:1.3rem;font-weight:700;color:#4c1d77">{el.e(r["dernier_suivi"])}</div>'
                 f'<div class="ol-muted">{"Fiche envoyée aujourd\'hui" if r["suivi_aujourdhui"] else "Pas encore de fiche aujourd\'hui"}</div>', "Dernier suivi")
    else:
        el.carte('<div class="ol-muted">Aucun suivi pour le moment.</div>', "Dernier suivi")
with g2:
    el.carte(el.grade(r["niveau"]) + (f'<p style="margin:.7rem 0 0">{el.e(r["message"])}</p>' if r["message"] else ""), "Mon grade")
with g3:
    el.carte(f'<div style="font-size:1.8rem;font-weight:700;color:#4c1d77">{r["suivis_7j"]} / 7</div>'
             '<div class="ol-muted">fiches envoyées sur les 7 derniers jours</div>', "Régularité")
st.write("")
b1, b2 = st.columns(2)
b1.page_link("pages/patiente/suivi.py", label="Remplir mon suivi quotidien", icon=":material/edit_note:", width="stretch")
b2.page_link("pages/patiente/assistant.py", label="Discuter avec notre assistant", icon=":material/chat:", width="stretch")
el.note("En cas de signe qui vous inquiète, contactez votre équipe soignante sans attendre : cette application ne remplace pas un avis médical.")
