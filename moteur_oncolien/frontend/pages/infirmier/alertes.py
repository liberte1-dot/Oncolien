import streamlit as st

from frontend import session, theme
from frontend.components import elements as el
from frontend.gateway import STATUTS_ALERTE

G, c = session.G(), session.compte()
el.titre("Alertes", "cloche", "Une alerte est créée dès qu'un grade 2 ou 3 est calculé. Le modèle seul ne crée pas d'alerte rouge.")
ok, al = session.appeler(G.alertes_soignant, c)
if not ok:
    st.stop()
f = st.multiselect("Statuts", list(STATUTS_ALERTE), default=["nouvelle", "en_cours"], format_func=STATUTS_ALERTE.get)
al = al[al["statut"].isin(f)] if len(al) else al
if len(al) == 0:
    el.vide("Aucune alerte pour ce filtre.")
    st.stop()
ok, inf = session.appeler(G.infirmiers_actifs, c)
for r in al.head(60).itertuples():
    with st.container(border=True):
        a, b, d = st.columns([3, 2, 2])
        a.markdown(f"**{el.e(r.patiente)}** · {r.date}")
        a.markdown(el.grade(r.niveau), unsafe_allow_html=True)
        b.write(f"Statut : {STATUTS_ALERTE.get(r.statut, r.statut)}")
        b.caption(f"Affectée à : {r.affectee}")
        with d.popover("Traiter", icon=":material/edit:"):
            ns = st.selectbox("Statut", list(STATUTS_ALERTE), index=list(STATUTS_ALERTE).index(r.statut), format_func=STATUTS_ALERTE.get, key=f"s{r.id}")
            ids = [None] + list(inf)
            aff = st.selectbox("Affecter à", ids, format_func=lambda i: "Inchangé" if i is None else inf[i], key=f"a{r.id}")
            libelles = {"": "", "justifiee": "alerte justifiée", "fausse_alerte": "fausse alerte"}
            retour = st.selectbox("Retour d'évaluation", list(libelles), format_func=libelles.get, key=f"r{r.id}")
            if st.button("Enregistrer", key=f"b{r.id}", type="primary"):
                ok, _ = session.appeler(G.agir_alerte, c, int(r.id), ns, aff, retour or None)
                if ok:
                    st.rerun()
