"""Moteur d'inference : combine la voie REGLES (toujours active) et la voie ML (prediction a 7 jours)."""
from __future__ import annotations
from dataclasses import dataclass, field

import pandas as pd

from regles import Regles, evaluer
from predicteur import Predicteur

from backend.constantes import MESSAGES  # noqa: E402


@dataclass
class Decision:
    grade_regles: int
    niveau_final: int
    risque_ml: float | None
    alerte_ml: bool
    ml_applique: bool            # False en mode ombre ou si pas de modele
    raisons: list = field(default_factory=list)
    message: str = ""
    version_seuils: str = ""
    version_modele: str = ""
    mode_ombre: bool = True

    def vers_dict(self) -> dict:
        return self.__dict__.copy()


class Moteur:
    def __init__(self, regles: Regles, predicteur: Predicteur, mode_ombre: bool = True):
        self.regles, self.predicteur, self.mode_ombre = regles, predicteur, mode_ombre

    def decider(self, fiche: dict, historique: pd.DataFrame, precedents: list[dict] | None = None,
                ml_autorise: bool = True) -> Decision:
        """fiche : valeurs du jour ; historique : DataFrame (jour courant inclus) ; precedents : fiches passees."""
        r = evaluer(self.regles, fiche, precedents)
        risque = self.predicteur.predire(historique) if ml_autorise else None
        alerte_ml = risque is not None and risque >= self.predicteur.seuil
        niveau = r.grade
        ml_applique = False
        # Le ML ne peut qu'escalader vert -> orange, jamais declencher rouge, jamais attenuer une regle.
        if alerte_ml and not self.mode_ombre and niveau == 0:
            niveau, ml_applique = 1, True
        raisons = [{"var": d["var"], "valeur": d["valeur"], "niveau": d["niveau"], "raison": d["raison"]}
                   for d in r.details]
        if ml_applique:
            raisons.append({"var": "ml", "valeur": round(risque, 3), "niveau": "orange",
                            "raison": "Tendance des derniers jours à risque (module ML)"})
        return Decision(grade_regles=r.grade, niveau_final=niveau, risque_ml=risque, alerte_ml=alerte_ml,
                        ml_applique=ml_applique, raisons=raisons, message=MESSAGES[niveau],
                        version_seuils=self.regles.version, version_modele=self.predicteur.version,
                        mode_ombre=self.mode_ombre)
