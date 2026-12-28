"""Page de connexion commune. Le rôle est déterminé par le serveur : il n'est jamais choisi sur cette page."""
from datetime import date

import streamlit as st

from backend.constantes import FINALITES
from frontend import session
from frontend.components import elements as el, icones, illustrations

G = session.G()
if "message_connexion" in st.session_state:
    st.warning(st.session_state.pop("message_connexion"))

gauche, droite = st.columns([1, 1.05], gap="large")
with gauche:
    st.markdown(f'<div class="ol-marque" style="font-size:1.5rem">{illustrations.logo(44)}<span>OncoLien</span></div>', unsafe_allow_html=True)
    st.markdown("### Suivi quotidien à distance des patientes atteintes d'un cancer du sein")
    st.markdown(illustrations.connexion(), unsafe_allow_html=True)

with droite:
    inscription = st.session_state.get("vue_inscription", False)
    if not inscription:
        st.markdown(f'<div class="ol-titre">{icones.svg("cadenas", 28)}<h2>Authentification</h2></div>', unsafe_allow_html=True)
        st.caption("Accédez à votre espace sécurisé.")
        with st.form("connexion"):
            ident = st.text_input("E-mail, téléphone ou identifiant", icon=":material/mail:", placeholder="Votre identifiant")
            mdp = st.text_input("Mot de passe", type="password", icon=":material/lock:", placeholder="Votre mot de passe")
            ok = st.form_submit_button("Se connecter", type="primary", width="stretch", icon=":material/login:")
        if ok:
            reussi, compte = session.appeler(G.connecter, ident, mdp)
            if reussi:
                session.ouvrir(compte)
                st.rerun()
        with st.expander("Mot de passe oublié ?"):
            st.write("Pour des raisons de sécurité, la réinitialisation se fait par l'administrateur de la plateforme ou, "
                     "pour une patiente, par son centre de soins. Contactez-les : vous recevrez un mot de passe provisoire à changer "
                     "dès votre première connexion.")
        if st.button("Créer un compte patiente", icon=":material/person_add:", width="stretch"):
            st.session_state["vue_inscription"] = True
            st.rerun()
        st.markdown('<div class="ol-liens">Vos informations de santé sont protégées. Les accès sont journalisés.</div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="ol-titre">{icones.svg("utilisateurs", 28)}<h2>Créer mon compte</h2></div>', unsafe_allow_html=True)
        st.caption("Réservé aux patientes. Les comptes des professionnels sont créés par l'administrateur.")
        with st.form("inscription"):
            c1, c2 = st.columns(2)
            prenom = c1.text_input("Prénom *")
            nom = c2.text_input("Nom *")
            ident = st.text_input("E-mail ou téléphone *", icon=":material/mail:")
            m1 = st.text_input("Mot de passe * (8 caractères minimum, une lettre et un chiffre)", type="password")
            m2 = st.text_input("Confirmer le mot de passe *", type="password")
            st.markdown("**Votre situation** (à compléter avec votre équipe si besoin)")
            c1, c2, c3 = st.columns(3)
            age = c1.number_input("Âge *", 18, 110, value=None, placeholder="Ex : 52")
            annees = c2.number_input("Années depuis le diagnostic", 0.0, 60.0, value=None, step=0.5)
            comorb = c3.number_input("Autres maladies (nombre)", 0, 20, value=None)
            c1, c2 = st.columns(2)
            chimio = c1.radio("Chimiothérapie en cours ? *", ["Oui", "Non"], index=None, horizontal=True)
            meta = c2.radio("Métastases ? *", ["Oui", "Non"], index=None, horizontal=True)
            c1, c2 = st.columns(2)
            urg = c1.radio("Déjà passée aux urgences à cause de la maladie ? *", ["Oui", "Non"], index=None, horizontal=True)
            hosp = c2.radio("Déjà hospitalisée à cause de la maladie ? *", ["Oui", "Non"], index=None, horizontal=True)
            c1, c2 = st.columns(2)
            derniere = c1.date_input("Date de la dernière dose de chimiothérapie", value=None, max_value=date.today())
            cycle = c2.number_input("Durée d'un cycle (jours)", 7, 42, value=None)
            st.markdown("**Consentements**")
            el.note("Textes provisoires, à faire valider par le délégué à la protection des données avant tout usage réel.")
            c_trait = st.checkbox(FINALITES["traitement"] + " *")
            c_mod = st.checkbox(FINALITES["modele"])
            ok = st.form_submit_button("Créer mon compte", type="primary", width="stretch")
        if ok:
            erreur = None
            if m1 != m2:
                erreur = "Les deux mots de passe sont différents."
            elif None in (chimio, meta, urg, hosp, age):
                erreur = "Merci de renseigner l'âge, la chimiothérapie, les métastases et les antécédents."
            elif chimio == "Oui" and (derniere is None or cycle is None):
                erreur = "Pour une chimiothérapie en cours, indiquez la date de la dernière dose et la durée d'un cycle."
            if erreur:
                st.error(erreur)
            else:
                profil = {"age": float(age), "metastase": float(meta == "Oui"), "chimio": float(chimio == "Oui"),
                          "antecedent_urgences": float(urg == "Oui"), "antecedent_hospitalisation": float(hosp == "Oui"),
                          "n_comorbidites": None if comorb is None else float(comorb),
                          "duree_maladie_ans": None if annees is None else float(annees),
                          "duree_cycle_jours": None if cycle is None else float(cycle),
                          "date_derniere_dose": derniere if chimio == "Oui" else None, "date_debut_suivi": date.today()}
                reussi, _ = session.appeler(G.inscrire_patiente, ident, m1, prenom, nom, profil, {"traitement": c_trait, "modele": c_mod})
                if reussi:
                    reussi, compte = session.appeler(G.connecter, ident, m1)
                    if reussi:
                        session.ouvrir(compte)
                        st.session_state["vue_inscription"] = False
                        st.rerun()
        if st.button("Retour à la connexion", icon=":material/arrow_back:"):
            st.session_state["vue_inscription"] = False
            st.rerun()
