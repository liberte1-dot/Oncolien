import pandas as pd
import streamlit as st

from frontend import session, theme
from frontend.components import elements as el

G, c = session.G(), session.compte()
el.titre("Patientes", "dossier")
ok, liste = session.appeler(G.liste_patientes, c)
if not ok:
    st.stop()
if len(liste) == 0:
    el.vide("Aucune patiente ne vous est autorisée.")
    st.stop()

f1, f2 = st.columns([2, 1])
q = f1.text_input("Rechercher une patiente", icon=":material/search:", placeholder="Nom ou identifiant")
filtre = f2.selectbox("Grade du jour", ["Tous", "Grade 3", "Grade 2", "Grade 1", "Sans suivi"])
df = liste
if q:
    df = df[df["patient"].str.contains(q, case=False, na=False) | df["id_patient"].str.contains(q, case=False, na=False)]
if filtre != "Tous":
    n = {"Grade 3": 2, "Grade 2": 1, "Grade 1": 0}.get(filtre)
    df = df[df["niveau"].isna()] if n is None else df[df["niveau"] == n]
choix = st.session_state.get("dossier_choisi")
if choix not in set(liste["id_patient"]):
    choix = None
if choix is None:
    st.caption(f"{len(df)} patiente(s)")
    for r in df.itertuples():
        c1, c2, c3, c4 = st.columns([3, 2, 2, 1.3])
        c1.markdown(el.avatar_ligne(r.id_patient, r.patient, r.id_patient, 34), unsafe_allow_html=True)
        c2.markdown(el.grade(r.niveau), unsafe_allow_html=True)
        c3.caption(f"Dernière fiche : {r.derniere_fiche or '—'}")
        if c4.button("Ouvrir", key=f"o_{r.id_patient}", icon=":material/folder_open:"):
            st.session_state["dossier_choisi"] = r.id_patient
            st.rerun()
    st.stop()

if st.button("Retour à la liste", icon=":material/arrow_back:"):
    st.session_state.pop("dossier_choisi")
    st.rerun()
ok, d = session.appeler(G.dossier, c, choix)
if not ok:
    st.stop()
dec, fiches, pr, al = d["decisions"], d["fiches"], d["predictions"], d["alertes"]
niveau = None if dec.empty else int(dec.iloc[-1]["niveau_final"])
st.markdown(el.avatar_ligne(choix, d["nom"], f'{choix} · {d["profil"].get("age", "—")} ans'), unsafe_allow_html=True)
st.markdown(el.grade(niveau), unsafe_allow_html=True)
t1, t2, t3, t4, t5, t6, t7 = st.tabs(["Résumé", "Suivi", "Grades", "Prédictions", "Alertes", "Consultations", "Notes"])
with t1:
    p = d["profil"]
    oui = lambda v: "—" if v is None or pd.isna(v) else ("Oui" if v == 1 else "Non")
    st.dataframe({"Information": ["Chimiothérapie", "Métastases", "Urgences (antécédent)", "Hospitalisation (antécédent)", "Autres maladies", "Début du suivi"],
                  "Valeur": [oui(p.get("chimio")), oui(p.get("metastase")), oui(p.get("antecedent_urgences")),
                             oui(p.get("antecedent_hospitalisation")), str(p.get("n_comorbidites", "—")), str(p.get("date_debut_suivi", "—"))]},
                 hide_index=True, width="stretch")
    if len(d["remarques"]):
        st.markdown("**Remarques libres de la patiente** (non analysées automatiquement)")
        st.dataframe(d["remarques"], hide_index=True, width="stretch")
    st.markdown("**Événements**")
    e1, e2 = st.columns(2)
    for col, (lib, typ) in zip((e1, e2), [("Déclarer un passage aux urgences", "urgence"), ("Déclarer une hospitalisation", "hospitalisation")]):
        if col.button(lib, key=f"ev_{typ}", width="stretch"):
            ok, _ = session.appeler(G.declarer_evenement, c, choix, typ)
            if ok:
                st.success("Événement enregistré.")
with t2:
    if fiches.empty:
        el.vide("Aucune fiche.")
    else:
        sym = {"niveau_fatigue": "Énergie", "douleurs_dyspnee_insomnies": "Douleurs, essoufflement, sommeil", "nausee_vomissement": "Nausées",
               "etat_emotionnel": "Moral"}
        long = fiches.melt("date", list(sym), var_name="s", value_name="v").dropna()
        long["serie"] = long["s"].map(sym)
        el.courbes(long, "date", "v", "serie", "Valeur (1 à 10)", [1, 10])
        tf = fiches.dropna(subset=["temperature_c"]).assign(serie="Température (°C)")
        el.courbes(tf, "date", "temperature_c", "serie", "Température (°C)", h=170)
with t3:
    if dec.empty:
        el.vide("Aucun grade calculé.")
    else:
        dd = dec.assign(Grade=dec["niveau_final"].map(lambda n: theme.GRADES[int(n)]["nom"] + " · " + theme.GRADES[int(n)]["mot"]))
        st.dataframe(dd.rename(columns={"date": "Date"})[["Date", "Grade"]].iloc[::-1], hide_index=True, width="stretch", height=250)
        jour = st.selectbox("Expliquer le grade du", list(dec["date"].iloc[::-1]))
        ok, g = session.appeler(G.grade_a_la_date, c, choix, pd.Timestamp(jour).date())
        if ok and g:
            st.markdown(el.grade(g["niveau"]), unsafe_allow_html=True)
            st.caption(f'Version des règles : {g["version_regles"]}')
            for r in g["raisons"]:
                st.write("• " + r["raison"])
            if not g["raisons"]:
                st.write("Aucune règle déclenchée ce jour-là.")
with t4:
    el.note("Prédiction du modèle : indicative, jamais un diagnostic. Elle n'annule jamais un signe clinique. "
            + ("Le modèle est en mode ombre : il n'influence pas le grade." if d["mode_ombre"] else ""))
    st.caption(f'Version du modèle : {d["version_modele"]} · seuil d\'alerte : {d["seuil"]:.1%}')
    if pr.empty:
        el.vide("Aucune prédiction.")
    else:
        p = pr.copy()
        p["Risque estimé"] = p["risque"].map(lambda x: "Non calculé (historique insuffisant ou données manquantes)" if pd.isna(x) else f"{x:.1%}")
        p["Au-dessus du seuil"] = p.apply(lambda r: "—" if not r["calcule"] else ("Oui" if r["au_dessus_seuil"] else "Non"), axis=1)
        p["Événement observé"] = p["observe"].map({True: "Aggravation observée", False: "Pas d'aggravation", None: "Période non terminée"})
        st.dataframe(p.rename(columns={"date": "Calculée le", "periode": "Période prédite", "version": "Version"})
                     [["Calculée le", "Période prédite", "Risque estimé", "Au-dessus du seuil", "Événement observé", "Version"]].iloc[::-1],
                     hide_index=True, width="stretch")
with t5:
    if al.empty:
        el.vide("Aucune alerte.")
    else:
        a = al.assign(Grade=al["niveau"].map(lambda n: theme.GRADES[int(n)]["nom"]))
        st.dataframe(a[["date", "Grade", "statut"]].rename(columns={"date": "Date", "statut": "Statut"}).iloc[::-1], hide_index=True, width="stretch")
        st.caption("Le traitement des alertes se fait dans la page Alertes.")
with t6:
    k = d["consultations"]
    st.dataframe(k.iloc[::-1], hide_index=True, width="stretch") if len(k) else el.vide("Aucune consultation enregistrée.")
    st.caption("L'enregistrement d'une consultation se fait dans la page Consultations.")
with t7:
    with st.form("note", clear_on_submit=True):
        txt = st.text_area("Nouvelle note professionnelle", max_chars=1000)
        if st.form_submit_button("Ajouter la note", type="primary"):
            ok, _ = session.appeler(G.ajouter_note, c, choix, txt)
            if ok:
                st.rerun()
    n = d["notes"]
    st.dataframe(n.iloc[::-1], hide_index=True, width="stretch") if len(n) else st.caption("Aucune note.")
