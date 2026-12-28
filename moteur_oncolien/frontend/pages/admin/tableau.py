import streamlit as st

from frontend import session
from frontend.components import elements as el

G, c = session.G(), session.compte()
el.titre("Espace administrateur", "bouclier", "Vue d'ensemble de la plateforme.")
ok, t = session.appeler(G.tableau_admin, c)
if not ok:
    st.stop()
k = st.columns(4)
with k[0]: el.kpi("Patientes", t["n_patientes"], "utilisateurs")
with k[1]: el.kpi("Comptes professionnels", t["n_infirmiers"] + t["n_admins"], "stetho", f'{t["n_infirmiers"]} infirmiers, {t["n_admins"]} admin.')
with k[2]: el.kpi("Comptes actifs / désactivés", f'{t["actifs"]} / {t["desactives"]}', "check")
with k[3]: el.kpi("Alertes actives", t["alertes_actives"], "cloche", f'{t["n_alertes"]} au total')
st.write("")
a, b = st.columns(2)
with a:
    st.markdown("#### Répartition des grades du jour")
    el.repartition_grades(t["grades"])
with b:
    st.markdown("#### Activité récente")
    act = t["activite"]
    if len(act):
        st.dataframe(act.assign(quand=act["quand"].str.replace("T", " ")).rename(columns={"quand": "Date", "libelle": "Action"})[["Date", "Action"]], hide_index=True, width="stretch")
    else:
        el.vide("Aucune activité.")
el.kpi("Consultations enregistrées", t["n_consultations"], "agenda")
