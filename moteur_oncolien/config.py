"""Chemins et options. Tout peut etre surcharge par variable d'environnement."""
import os
from pathlib import Path

BASE = Path(__file__).parent
REGLES_PATH = Path(os.getenv("ONCOLIEN_REGLES", BASE / "data" / "Regle.xlsx"))
MODELE_DIR = Path(os.getenv("ONCOLIEN_MODELE", BASE / "modele"))
# Base : PostgreSQL si ONCOLIEN_DATABASE_URL est défini (postgresql://utilisateur:mdp@hote:5432/base), sinon SQLite (prototype).
DB_PATH = os.getenv("ONCOLIEN_DATABASE_URL") or Path(os.getenv("ONCOLIEN_DB", BASE / "data" / "oncolien.db"))
# Mode ombre : le ML calcule et enregistre, mais n'influence NI la decision NI l'affichage.
MODE_OMBRE = os.getenv("ONCOLIEN_MODE_OMBRE", "1") == "1"
MIN_HISTORIQUE_ML = 3     # jours minimum avant de lancer une prediction
FENETRE_HISTORIQUE = 14   # jours d'historique relus pour les features
