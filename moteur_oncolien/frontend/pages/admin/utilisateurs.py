import streamlit as st

from frontend import session
from frontend.components import elements as el
from frontend.gateway import ROLES

G, c = session.G(), session.compte()
el.titre("Gestion des utilisateurs", "utilisateurs")
ok, u = session.appeler(G.utilisateurs, c)
if not ok:
    st.stop()
t1, t2, t3 = st.tabs(["Comptes", "Créer un compte", "Autorisations de dossiers"])
with t1:
    role = st.selectbox("Rôle", ["Tous", *ROLES.values()])
    v = u if role == "Tous" else u[u["role"] == {l: k for k, l in ROLES.items()}[role]]
    aff = v.assign(Rôle=v["role"].map(ROLES), Statut=v["actif"].map({1: "Actif", 0: "Désactivé"}))
    st.dataframe(aff[["id", "prenom", "nom", "identifiant", "Rôle", "Statut"]].rename(columns={"prenom": "Prénom", "nom": "Nom", "identifiant": "Identifiant"}),
                 hide_index=True, width="stretch")
    noms = {int(r.id): f"{r.prenom} {r.nom} ({r.identifiant})" for r in u.itertuples()}
    cible = st.selectbox("Compte à modifier", list(noms), format_func=noms.get)
    ligne = u[u["id"] == cible].iloc[0]
    with st.form("modif"):
        c1, c2 = st.columns(2)
        pn = c1.text_input("Prénom", value=ligne["prenom"])
        nm = c2.text_input("Nom", value=ligne["nom"])
        roles = ["soignant", "admin"] if ligne["role"] != "patient" else ["patient"]
        nr = st.selectbox("Rôle", roles, index=roles.index(ligne["role"]), format_func=ROLES.get, disabled=ligne["role"] == "patient")
        if st.form_submit_button("Enregistrer les modifications", type="primary"):
            ok, _ = session.appeler(G.modifier_utilisateur, c, int(cible), pn, nm, nr)
            if ok:
                st.success("Compte modifié.")
                st.rerun()
    b1, b2 = st.columns(2)
    if ligne["actif"]:
        if b1.button("Désactiver le compte", icon=":material/block:", width="stretch"):
            ok, _ = session.appeler(G.changer_activation, c, int(cible), False)
            if ok:
                st.rerun()
    elif b1.button("Réactiver le compte", icon=":material/check_circle:", width="stretch"):
        ok, _ = session.appeler(G.changer_activation, c, int(cible), True)
        if ok:
            st.rerun()
    with b2.popover("Réinitialiser le mot de passe", icon=":material/key:", width="stretch"):
        mp = st.text_input("Mot de passe provisoire", type="password", key="mpr")
        if st.button("Valider la réinitialisation"):
            ok, _ = session.appeler(G.reinitialiser_mdp_utilisateur, c, int(cible), mp)
            if ok:
                st.success("Mot de passe réinitialisé : communiquez-le de façon sécurisée.")
with t2:
    with st.form("creation", clear_on_submit=True):
        r = st.selectbox("Rôle", ["soignant", "admin"], format_func=ROLES.get)
        c1, c2 = st.columns(2)
        pn, nm = c1.text_input("Prénom"), c2.text_input("Nom")
        idt = st.text_input("Identifiant (e-mail ou identifiant)")
        mp = st.text_input("Mot de passe provisoire", type="password")
        if st.form_submit_button("Créer le compte", type="primary"):
            ok, _ = session.appeler(G.creer_utilisateur, c, r, idt, mp, pn, nm)
            if ok:
                st.success("Compte créé.")
    st.caption("Les comptes patientes se créent par l'inscription de la patiente.")
with t3:
    soignants = {int(r.id): f"{r.prenom} {r.nom}" for r in u[u["role"] == "soignant"].itertuples()}
    if not soignants:
        el.vide("Aucun compte infirmier.")
    else:
        s = st.selectbox("Infirmier", list(soignants), format_func=soignants.get)
        ok, noms_p = session.appeler(G.patientes_pour_autorisation, c)
        ok, actuel = session.appeler(G.autorisations_de, c, s)
        choix = st.multiselect("Dossiers autorisés", list(noms_p), default=[p for p in actuel if p in noms_p], format_func=lambda p: f"{noms_p[p]} ({p})")
        if st.button("Enregistrer les autorisations", type="primary"):
            ok, _ = session.appeler(G.definir_autorisations, c, s, choix)
            if ok:
                st.success("Autorisations enregistrées.")
