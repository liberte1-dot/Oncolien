"""Mode ombre : compare les predictions ML enregistrees avec ce qui s'est reellement passe dans les 7 jours."""
from __future__ import annotations
from datetime import date, timedelta

import numpy as np
import pandas as pd

from db import DB


def evaluer_ombre(db: DB, aujourdhui: date | None = None, seuil: float | None = None) -> dict:
    """
    Pour chaque decision avec un risque ML et dont les 7 jours suivants sont ecoules :
      y = 1 si un grade ROUGE (regles) ou un evenement urgence/hospitalisation survient entre D+1 et D+7.
    Les jours deja rouges sont exclus (comme a l'entrainement).
    """
    d = db.decisions()
    if d.empty:
        return {"n": 0, "message": "Aucune decision enregistree."}
    d["date"] = pd.to_datetime(d["date"])
    aujourdhui = pd.Timestamp(aujourdhui or date.today())
    ev = db.evenements()
    ev["date"] = pd.to_datetime(ev["date"]) if not ev.empty else ev.get("date")
    rouges = d[d.grade_regles == 2][["id_patient", "date"]]

    def futur(pid, jour):
        fin = jour + timedelta(days=7)
        r = rouges[(rouges.id_patient == pid) & (rouges.date > jour) & (rouges.date <= fin)]
        e = ev[(ev.id_patient == pid) & (ev.date > jour) & (ev.date <= fin)] if not ev.empty else []
        return int(len(r) > 0 or len(e) > 0)

    base = d[(d.risque_ml.notna()) & (d.grade_regles < 2) & (d.date <= aujourdhui - timedelta(days=7))].copy()
    if base.empty:
        return {"n": 0, "message": "Pas encore de predictions dont les 7 jours sont ecoules."}
    base["y"] = [futur(p, j) for p, j in zip(base.id_patient, base.date)]
    seuil = seuil if seuil is not None else float(base.risque_ml.quantile(0.9))
    pred = (base.risque_ml >= seuil).astype(int)
    tp = int(((pred == 1) & (base.y == 1)).sum())
    out = {"n": len(base), "positifs": int(base.y.sum()), "taux_aggravation": float(base.y.mean()),
           "seuil": seuil, "alertes": int(pred.sum()),
           "rappel": tp / max(int(base.y.sum()), 1), "precision": tp / max(int(pred.sum()), 1)}
    if base.y.nunique() == 2:
        from sklearn.metrics import average_precision_score
        out["pr_auc"] = float(average_precision_score(base.y, base.risque_ml))
    return out
