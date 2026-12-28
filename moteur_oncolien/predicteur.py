"""Interface avec le module ML. Le modele du collegue doit etre fourni sous la forme :
   modele/model.joblib   : objet avec predict_proba(X) (XGBoost, sklearn...)
   modele/meta.json      : {"version", "features": [ordre exact des colonnes], "seuil": float,
                            "symptomes": [...], "entraine_sur": "..."}
Si ces fichiers sont absents, le moteur fonctionne avec les regles seules (principe V1 du cadrage).
"""
from __future__ import annotations
import json
from pathlib import Path

import pandas as pd

import config
from features import construire_features, SYMPTOMES_DEFAUT


class Predicteur:
    def __init__(self, dossier: str | Path = config.MODELE_DIR):
        self.dossier = Path(dossier)
        self.modele = None
        self.meta = {}
        mp, jp = self.dossier / "model.joblib", self.dossier / "meta.json"
        if mp.exists() and jp.exists():
            import joblib
            import modeles_oncolien  # noqa: F401  (classes du modèle sauvegardé par le notebook : nécessaire pour relire model.joblib)
            self.modele = joblib.load(mp)
            self.meta = json.loads(jp.read_text(encoding="utf-8"))
            for cle in ("features", "seuil"):
                if cle not in self.meta:
                    raise ValueError(f"meta.json : cle '{cle}' manquante")

    @property
    def disponible(self) -> bool:
        return self.modele is not None

    @property
    def version(self) -> str:
        return self.meta.get("version", "aucun")

    @property
    def seuil(self) -> float:
        return float(self.meta.get("seuil", 1.0))

    @property
    def symptomes(self) -> list[str]:
        return self.meta.get("symptomes", SYMPTOMES_DEFAUT)

    def predire(self, historique: pd.DataFrame) -> float | None:
        """Risque d'aggravation D+1..D+7 pour le dernier jour de l'historique, ou None."""
        if not self.disponible or len(historique) < config.MIN_HISTORIQUE_ML:
            return None
        X = construire_features(historique, self.symptomes).iloc[[-1]]
        manque = [c for c in self.meta["features"] if c not in X.columns]
        if manque:
            raise ValueError(f"Features attendues par le modele mais non calculees : {manque}")
        return float(self.modele.predict_proba(X[self.meta["features"]])[0, 1])
