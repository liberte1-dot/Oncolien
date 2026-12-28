import streamlit as st

from frontend import session
from frontend.components import statistiques

statistiques.afficher(session.G().statistiques_soignant, "mes patientes")
