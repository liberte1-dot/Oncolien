import streamlit as st

from frontend import session
from frontend.components import elements as el

G, c = session.G(), session.compte()
el.titre("Tableau de bord", "graphique", f"Bonjour {c['prenom']}. Synthèse des patientes dont les dossiers vous sont autorisés.")
ok, t = session.appeler(G.tableau_soignant, c)
if not ok:
    st.stop()
k = st.columns(4)
with k[0]: el.kpi("Patientes suivies", t["n_patientes"], "utilisateurs")
with k[1]: el.kpi("Alertes actives", t["alertes_actives"], "cloche")
with k[2]: el.kpi("Grade 3 aujourd'hui", t["grades_eleves"], "urgence")
with k[3]: el.kpi("Suivi régulier", "—" if t["suivi_regulier"] is None else f'{t["suivi_regulier"]:.0%}', "calendrier", "5 fiches sur 7 min.")
st.write("")
a, b = st.columns(2)
with a:
    st.markdown("#### Répartition des grades du jour")
    el.repartition_grades(t["grades"])
with b:
    st.markdown("#### Alertes des 7 derniers jours")
    e = t["evolution_alertes"]
    el.barres(e.assign(date=e["date"].str[5:]), "date", "alertes", "Jour (mois-jour)", "Alertes")
st.markdown("#### Patientes à examiner en priorité")
p = t["priorite"]
if len(p) == 0:
    el.vide("Aucune patiente ne vous est encore autorisée. Contactez l'administrateur.")
else:
    for r in p.itertuples():
        c1, c2, c3 = st.columns([3, 2, 2])
        c1.markdown(el.avatar_ligne(r.id_patient, r.patient, r.id_patient, 34), unsafe_allow_html=True)
        c2.markdown(el.grade(r.niveau), unsafe_allow_html=True)
        c3.caption(f"Dernière fiche : {r.derniere_fiche or '—'}")
