"""Page profil commune aux trois rôles : identité, changement de mot de passe."""
import streamlit as st

from frontend import session
from frontend.components import elements as el, illustrations


def afficher():
    G, c = session.G(), session.compte()
    el.titre("Mon profil", "utilisateurs")
    ok, p = session.appeler(G.mon_profil, c)
    if not ok:
        return
    g, d = st.columns([1, 2], gap="large")
    with g:
        st.markdown(f'<div class="ol-carte" style="text-align:center">{illustrations.avatar(str(c["id"]), 96, p["prenom"][:1] + p["nom"][:1])}'
                    f'<h4 style="margin-top:.6rem">{el.e(p["prenom"])} {el.e(p["nom"])}</h4>'
                    f'<div class="ol-muted">{el.e(p["role_libelle"])}</div><div class="ol-muted">{el.e(p["identifiant"])}</div></div>',
                    unsafe_allow_html=True)
    with d:
        with st.form("identite"):
            st.markdown("**Mes informations**")
            c1, c2 = st.columns(2)
            prenom = c1.text_input("Prénom", value=p["prenom"])
            nom = c2.text_input("Nom", value=p["nom"])
            if st.form_submit_button("Enregistrer", type="primary"):
                ok, _ = session.appeler(G.modifier_mon_profil, c, prenom, nom)
                if ok:
                    session.ouvrir({**c, "prenom": prenom.strip(), "nom": nom.strip()})
                    st.success("Profil mis à jour.")
                    st.rerun()
        with st.form("mdp"):
            st.markdown("**Changer mon mot de passe**")
            a = st.text_input("Mot de passe actuel", type="password")
            n1 = st.text_input("Nouveau mot de passe (8 caractères minimum, une lettre et un chiffre)", type="password")
            n2 = st.text_input("Confirmer le nouveau mot de passe", type="password")
            if st.form_submit_button("Changer le mot de passe"):
                if n1 != n2:
                    st.error("Les deux mots de passe sont différents.")
                else:
                    ok, _ = session.appeler(G.changer_mon_mdp, c, a, n1)
                    if ok:
                        st.success("Mot de passe modifié.")
                        if c.get("doit_changer"):
                            session.ouvrir({**c, "doit_changer": 0})
                            st.rerun()
