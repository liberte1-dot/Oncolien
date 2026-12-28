import streamlit as st

from frontend import session, theme
from frontend.components import elements as el


def afficher(fonction, portee: str):
    c = session.compte()
    el.titre("Statistiques", "barres", f"30 derniers jours, {portee}.")
    ok, s = session.appeler(fonction, c)
    if not ok:
        return
    a, b = st.columns(2)
    with a:
        st.markdown("#### Suivis reçus par jour")
        if len(s["suivis_par_jour"]):
            x = s["suivis_par_jour"].assign(date=s["suivis_par_jour"]["date"].str[5:])
            el.barres(x, "date", "suivis", "Jour (mois-jour)", "Suivis reçus")
        else:
            el.vide("Pas de données.")
    with b:
        st.markdown("#### Statuts des alertes")
        import pandas as pd
        sa = pd.DataFrame({"Statut": list(s["statuts_alertes"]), "Alertes": list(s["statuts_alertes"].values())})
        el.barres(sa, "Statut", "Alertes", "Statut", "Nombre d'alertes", ordre=list(s["statuts_alertes"]))
    st.markdown("#### Grades par jour")
    g = s["grades_par_jour"]
    if len(g):
        import altair as alt
        ch = alt.Chart(g).mark_bar().encode(x=alt.X("date:N", title="Jour", axis=alt.Axis(labelAngle=-60)), y=alt.Y("patientes:Q", title="Patientes"),
                                             color=alt.Color("grade:N", scale=alt.Scale(domain=list(theme.PALETTE_GRADES), range=list(theme.PALETTE_GRADES.values()))),
                                             tooltip=["date", "grade", "patientes"])
        st.altair_chart(ch.properties(height=260).configure_legend(orient="bottom", title=None), width="stretch")
    st.metric("Consultations enregistrées", s["n_consultations"])
