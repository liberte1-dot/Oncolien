"""Classement des patients pour le soignant : grade du jour (rouge > orange), puis patients sans fiche, puis vert.
À grade égal, le risque du modèle (indicatif, mode ombre) départage ; à défaut, l'identifiant."""
from __future__ import annotations
from datetime import date

import pandas as pd

from db import DB

ORDRE = {2: 0, 1: 1, None: 2, 0: 3}   # rouge, orange, sans fiche aujourd'hui, vert


def classement(db: DB, aujourdhui: date) -> pd.DataFrame:
    ids = db.ids_patients()
    noms = db.comptes_patients()
    d = db.decisions()
    jour = aujourdhui.isoformat()
    du_jour = d[d["date"] == jour].set_index("id_patient") if len(d) else pd.DataFrame()
    derniere = d.groupby("id_patient")["date"].max() if len(d) else pd.Series(dtype=str)
    lignes = []
    for pid in ids:
        a_fiche = len(du_jour) > 0 and pid in du_jour.index
        niveau = int(du_jour.loc[pid, "niveau_final"]) if a_fiche else None
        risque = du_jour.loc[pid, "risque_ml"] if a_fiche else float("nan")
        lignes.append({"id_patient": pid, "patient": noms.get(pid) or pid, "niveau": niveau,
                       "risque_ml": None if pd.isna(risque) else float(risque),
                       "derniere_fiche": derniere.get(pid)})
    df = pd.DataFrame(lignes, columns=["id_patient", "patient", "niveau", "risque_ml", "derniere_fiche"])
    if df.empty:
        return df
    df["_o"] = df["niveau"].map(lambda n: ORDRE[None if pd.isna(n) else int(n)])
    df["_r"] = -df["risque_ml"].fillna(-1)
    return df.sort_values(["_o", "_r", "id_patient"]).drop(columns=["_o", "_r"]).reset_index(drop=True)
