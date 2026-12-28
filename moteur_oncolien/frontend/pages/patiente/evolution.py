import pandas as pd
import streamlit as st

from frontend import session, theme
from frontend.components import elements as el

G, c = session.G(), session.compte()
el.titre("Mon évolution", "graphique", "Ce que vous avez déclaré, le grade calculé et, le cas échéant, l'indication du modèle sont présentés séparément.")
jours = {"7 jours": 7, "30 jours": 30, "90 jours": 90}[st.segmented_control("Période", ["7 jours", "30 jours", "90 jours"], default="30 jours") or "30 jours"]
ok, ev = session.appeler(G.evolution_patiente, c, jours)
if not ok:
    st.stop()
f, d = ev["fiches"], ev["decisions"]
if f is None or len(f) == 0:
    el.vide("Aucun suivi sur cette période. Remplissez votre suivi quotidien pour voir votre évolution.")
    st.stop()

SERIES = {"nausee_vomissement": "Nausées / vomissements", "douleurs_dyspnee_insomnies": "Douleurs, essoufflement, sommeil",
          "niveau_constipation": "Constipation", "niveau_diarrhees": "Diarrhée", "niveau_fatigue": "Énergie",
          "etat_emotionnel": "Moral", "niveau_appetit": "Appétit", "capacite_physique": "Capacité physique"}
st.markdown("#### Ce que j'ai déclaré")
choix = st.multiselect("Symptômes et capacités à afficher", list(SERIES), default=["douleurs_dyspnee_insomnies", "niveau_fatigue"], format_func=SERIES.get)
if choix:
    long = f.melt("date", choix, var_name="s", value_name="v").dropna()
    long["serie"] = long["s"].map(SERIES)
    el.courbes(long, "date", "v", "serie", "Valeur (1 à 10)", [1, 10])
st.markdown("**Température**")
tf = f.dropna(subset=["temperature_c"]).assign(serie="Température (°C)")
el.courbes(tf, "date", "temperature_c", "serie", "°C", h=180)

st.markdown("#### Mon grade")
if len(d):
    dd = d.assign(Grade=d["niveau_final"].map(lambda n: theme.GRADES[int(n)]["nom"] + " · " + theme.GRADES[int(n)]["mot"]),
                  Date=pd.to_datetime(d["date"]).dt.strftime("%d/%m/%Y"))
    st.dataframe(dd[["Date", "Grade"]].iloc[::-1], hide_index=True, width="stretch", height=220)
    n = int(d.iloc[-1]["niveau_final"])
    st.markdown(el.grade(n), unsafe_allow_html=True)
    # résumé prudent : ne contredit jamais le grade
    if n >= 1:
        st.write("Votre dernier grade signale des points d'attention. Suivez les conseils affichés et contactez votre équipe si cela persiste ou s'aggrave.")
    else:
        st.write("Votre dernier grade ne signale pas de point d'attention particulier. Continuez votre suivi et signalez tout changement à votre équipe.")
else:
    el.vide("Pas encore de grade calculé.")

pr = ev["predictions"]
if ev["risque_visible"] and pr is not None and len(pr):
    st.markdown("#### Indication du modèle (indicative)")
    el.note("Cette indication est statistique et ne remplace ni votre grade ni un avis médical. Un signe qui vous inquiète doit toujours être signalé.")
    p = pr[pr["calcule"]].copy()
    p["Indication"] = p["au_dessus_seuil"].map({True: "Au-dessus du seuil de vigilance", False: "Sous le seuil de vigilance"})
    p["Observé"] = p["observe"].map({True: "Aggravation observée", False: "Pas d'aggravation", None: "Période en cours"})
    st.dataframe(p.rename(columns={"date": "Calculée le", "periode": "Période prédite"})[["Calculée le", "Période prédite", "Indication", "Observé"]].iloc[::-1],
                 hide_index=True, width="stretch")

st.markdown("#### Jours sans suivi")
mq = ev["jours_sans_suivi"]
st.write("Aucun jour manquant sur la période." if not mq else ", ".join(j.strftime("%d/%m") for j in mq))
