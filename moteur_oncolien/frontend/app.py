"""Point d'entrée de l'interface OncoLien :  streamlit run frontend/app.py
Navigation construite selon le rôle LU EN BASE à la connexion ; chaque appel à la passerelle le revérifie."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st

st.set_page_config(page_title="OncoLien", page_icon=str(ROOT / "frontend" / "assets" / "icone.png"), layout="wide",
                   initial_sidebar_state="expanded")

from frontend import session, theme                       # noqa: E402
from frontend.components import elements as el, illustrations  # noqa: E402
from frontend.gateway import ROLES                         # noqa: E402

theme.appliquer()

PAGES = {
    "patient": [("pages/patiente/accueil.py", "Accueil", ":material/home:", "accueil", True),
                ("pages/patiente/suivi.py", "Mon suivi quotidien", ":material/edit_note:", "suivi", False),
                ("pages/patiente/evolution.py", "Mon évolution", ":material/show_chart:", "evolution", False),
                ("pages/patiente/assistant.py", "Assistant médical", ":material/chat:", "assistant", False),
                ("pages/patiente/profil.py", "Mon profil", ":material/person:", "profil", False)],
    "soignant": [("pages/infirmier/tableau.py", "Tableau de bord", ":material/dashboard:", "tableau", True),
                 ("pages/infirmier/patientes.py", "Patientes", ":material/group:", "patientes", False),
                 ("pages/infirmier/alertes.py", "Alertes", ":material/notifications:", "alertes", False),
                 ("pages/infirmier/consultations.py", "Consultations", ":material/event:", "consultations", False),
                 ("pages/infirmier/grades.py", "Grades et règles", ":material/rule:", "grades", False),
                 ("pages/infirmier/statistiques.py", "Statistiques", ":material/bar_chart:", "statistiques", False),
                 ("pages/infirmier/profil.py", "Mon profil", ":material/person:", "profil", False)],
    "admin": [("pages/admin/tableau.py", "Tableau de bord", ":material/dashboard:", "tableau", True),
              ("pages/admin/utilisateurs.py", "Utilisateurs", ":material/manage_accounts:", "utilisateurs", False),
              ("pages/admin/parametres.py", "Paramètres et supervision", ":material/tune:", "parametres", False),
              ("pages/admin/statistiques.py", "Statistiques", ":material/bar_chart:", "statistiques", False),
              ("pages/admin/journal.py", "Journal d'activité", ":material/history:", "journal", False),
              ("pages/admin/profil.py", "Mon profil", ":material/person:", "profil", False)],
}

if session.expire():
    session.fermer()
    st.session_state["message_connexion"] = "Votre session a expiré après une période d'inactivité. Veuillez vous reconnecter."

c = session.compte()
if not c:
    nav = st.navigation([st.Page("pages/authentification.py", title="Authentification", url_path="connexion", default=True)],
                        position="hidden")
else:
    session.toucher()
    menu = PAGES[c["role"]]
    if c.get("doit_changer"):        # mot de passe provisoire : seule la page profil est ouverte
        menu = [(f, t, i, u, True) for f, t, i, u, _ in menu if u == "profil"]
    pages = [st.Page(f, title=t, icon=i, url_path=u, default=d) for f, t, i, u, d in menu]
    nav = st.navigation(pages, position="hidden")
    with st.sidebar:
        st.markdown(f'<div class="ol-marque">{illustrations.logo(34)}<span>OncoLien</span></div>', unsafe_allow_html=True)
        st.markdown(el.avatar_ligne(str(c["id"]), f'{c["prenom"]} {c["nom"]}', ROLES[c["role"]]), unsafe_allow_html=True)
        st.divider()
        for p in pages:
            st.page_link(p)
        st.divider()
        if st.button("Se déconnecter", icon=":material/logout:", width="stretch", key="deconnexion"):
            session.fermer()
            st.rerun()
nav.run()
