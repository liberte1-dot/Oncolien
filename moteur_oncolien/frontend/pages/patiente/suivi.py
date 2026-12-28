import streamlit as st

from frontend import session
from frontend.components import elements as el

G, c = session.G(), session.compte()
el.titre("Mon suivi quotidien", "feuille", "Un suivi par jour. Les champs sont tous nécessaires pour calculer votre grade.")

INTENSITES = {"nausee_vomissement": "Nausées / vomissements",
              "douleurs_dyspnee_insomnies": "Douleurs, essoufflement ou troubles du sommeil",
              "niveau_constipation": "Constipation", "niveau_diarrhees": "Diarrhée"}
CAPACITES = {"capacite_physique": "Capacité physique", "capacite_travail_loisirs": "Travail et loisirs",
             "etat_emotionnel": "Moral (état émotionnel)", "capacite_cognitive": "Concentration et mémoire",
             "capacite_sociale": "Vie sociale", "niveau_fatigue": "Énergie (absence de fatigue)", "niveau_appetit": "Appétit"}

ok, champs = session.appeler(G.formulaire, c)
if not ok:
    st.stop()
champs = {x["nom"]: x for x in champs}
ok, deja = session.appeler(G.suivi_du_jour, c)
correction = False
if deja:
    r = st.session_state.get("resultat")
    if r:
        st.success("Votre suivi est enregistré.")
    else:
        st.info("Vous avez déjà envoyé votre suivi aujourd'hui. Pour éviter les doublons, il ne peut être remplacé que par une correction volontaire.")
    correction = st.toggle("Corriger ma saisie du jour", key="corr")
    if not correction:
        if r:
            el.carte(el.grade(r["niveau"]) + f'<p style="margin:.6rem 0 0">{el.e(r["message"])}</p>', "Résultat de votre dernier envoi")
        st.stop()

st.markdown("#### Symptômes")
st.caption("Cochez les symptômes présents puis indiquez leur intensité (2 = très faible, 10 = très intense). Non coché = aucun.")
vals, manque = {}, []
for nom, lib in INTENSITES.items():
    if st.checkbox(lib, key=f"chk_{nom}"):
        v = st.number_input(f"Intensité : {lib.lower()}", 2, 10, value=None, step=1, key=f"val_{nom}", placeholder="De 2 à 10")
        if v is None:
            manque.append(lib)
        vals[nom] = None if v is None else float(v)
    else:
        vals[nom] = 1.0
texte_autre = ""
if st.checkbox("Autre symptôme", key="chk_autre"):
    texte_autre = st.text_area("Précisez", max_chars=500, key="txt_autre",
                               help="Lu par votre équipe soignante ; non analysé automatiquement.")
st.markdown("#### Comment vous sentez-vous aujourd'hui ?")
st.caption("1 = très mauvais, 10 = excellent.")
cols = st.columns(2)
for i, (nom, lib) in enumerate(CAPACITES.items()):
    v = cols[i % 2].number_input(lib, 1, 10, value=None, step=1, key=f"val_{nom}", placeholder="De 1 à 10",
                                 help=champs[nom]["question"])
    if v is None:
        manque.append(lib)
    vals[nom] = None if v is None else float(v)
st.markdown("#### Température et traitement")
t = st.number_input("Température (°C)", 30.0, 43.0, value=None, step=0.1, format="%.1f", key="temp", placeholder="Ex : 36.8")
if t is None:
    manque.append("Température")
tr = st.radio("Traitement pris aujourd'hui", ["Oui", "Non"], index=None, horizontal=True, key="trait")
if tr is None:
    manque.append("Traitement")
if st.button("Valider mon suivi", type="primary", icon=":material/check:"):
    if manque:
        st.error("Il manque : " + ", ".join(manque) + ".")
    else:
        fiche = {**vals, "temperature_c": float(t), "traitement_pris": float(tr == "Oui")}
        ok, res = session.appeler(G.enregistrer_suivi, c, fiche, texte_autre, correction)
        if ok:
            st.session_state["resultat"] = res
            st.rerun()
