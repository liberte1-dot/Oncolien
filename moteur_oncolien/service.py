"""Orchestration : ce que le formulaire appelle (enregistre -> moteur -> decision -> alerte)."""
from __future__ import annotations
from datetime import date

import config
from db import DB
from moteur import Moteur, Decision
from predicteur import Predicteur
from regles import load_regles, valider_fiche

# Champs utiles au ML mais sans regle (ex. chute_cheveux si le modele de l'equipe ML l'utilise)
QUESTIONS_ML_SEULS = {
    "chute_cheveux": "Quelle est l'ampleur de votre chute de cheveux ? (1 = aucune, 10 = très importante)",
}


class Service:
    def __init__(self, db: DB, regles, predicteur: Predicteur, mode_ombre: bool = config.MODE_OMBRE):
        self.db, self.regles, self.predicteur = db, regles, predicteur
        self.moteur = Moteur(regles, predicteur, mode_ombre)

    def champs_formulaire(self) -> list[dict]:
        """Champs a afficher : une ligne par regle + symptomes du modele ML qui n'ont pas de regle."""
        champs = [{"nom": n, "question": r.question, "type": r.type, "bornes": r.bornes()}
                  for n, r in self.regles.regles.items()]
        for s in self.predicteur.symptomes:
            if s not in self.regles.regles and s in QUESTIONS_ML_SEULS:
                champs.append({"nom": s, "question": QUESTIONS_ML_SEULS[s], "type": "nombre", "bornes": (1, 10)})
        return champs

    def soumettre_fiche(self, id_patient: str, jour: date, fiche: dict) -> Decision:
        noms = {c["nom"] for c in self.champs_formulaire()}
        fiche = {k: v for k, v in fiche.items() if k in noms}        # on ignore tout champ inconnu
        erreurs = valider_fiche(self.regles, fiche)
        if erreurs:
            raise ValueError("; ".join(erreurs))
        precedents = [self.db.fiche(id_patient, d) for d in self._jours_precedents(jour)]
        precedents = [p or {} for p in precedents]
        avant = self.db.niveau_du_jour(id_patient, jour)
        self.db.enregistrer_fiche(id_patient, jour, fiche)            # enregistre d'abord (reprise si coupure)
        hist = self.db.historique(id_patient, jour, config.FENETRE_HISTORIQUE)
        dec = self.moteur.decider(fiche, hist, precedents,
                                  ml_autorise=self.db.consentement_modele(id_patient) is not False)
        self.db.enregistrer_decision(id_patient, jour, dec.vers_dict())
        if dec.niveau_final >= 1:
            aggravation = avant is not None and dec.niveau_final > avant
            self.db.creer_alerte(id_patient, jour, dec.niveau_final, rouvrir=aggravation)
        return dec

    @staticmethod
    def _jours_precedents(jour: date, n: int = 7):
        from datetime import timedelta
        return [jour - timedelta(days=k) for k in range(n, 0, -1)]


def creer_service(db_path=config.DB_PATH, regles_path=config.REGLES_PATH,
                  modele_dir=config.MODELE_DIR, mode_ombre: bool = config.MODE_OMBRE) -> Service:
    return Service(DB(db_path), load_regles(regles_path), Predicteur(modele_dir), mode_ombre)
