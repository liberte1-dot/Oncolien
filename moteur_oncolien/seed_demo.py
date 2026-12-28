"""Jeu de DÉMONSTRATION : 12 patients FICTIFS rejoués depuis le jeu SIMULÉ, dates décalées pour finir aujourd'hui.
Aucune donnée réelle. Usage : python seed_demo.py <xlsx simulé> [base.db]"""
import sys
from datetime import date

import numpy as np
import pandas as pd

import auth
import config
from service import creer_service
from train_demo import charger

MDP_DEMO = "Demo2026ok"
NOMS = [("Marie", "Dupont"), ("Awa", "Ndiaye"), ("Claire", "Bernard"), ("Fatou", "Diallo"), ("Sophie", "Martin"),
        ("Nadia", "Benali"), ("Julie", "Moreau"), ("Rose", "Mballa"), ("Hélène", "Petit"), ("Inès", "Garcia"),
        ("Alice", "Robert"), ("Léa", "Roux")]


def main(xlsx, db_path=None, graine=2):
    df, _ = charger(xlsx)
    S = creer_service(db_path=db_path or config.DB_PATH, mode_ombre=True)
    champs = [c["nom"] for c in S.champs_formulaire()]
    rng = np.random.default_rng(graine)
    ids = sorted(rng.choice(df.id_patient.unique(), len(NOMS), replace=False))
    fin = pd.Timestamp(date.today())
    for k, (pid, (prenom, nom)) in enumerate(zip(ids, NOMS), 1):
        h = df[df.id_patient == pid].sort_values("date").copy()
        h["date"] = h["date"] + (fin - h["date"].max())          # la dernière journée = aujourd'hui
        j1 = h.iloc[0]
        prof = {c: (None if pd.isna(j1[c]) else float(j1[c])) for c in
                ["age", "metastase", "chimio", "antecedent_urgences", "antecedent_hospitalisation", "n_comorbidites",
                 "ecog_etat_general", "ligne_traitement", "duree_maladie_ans", "duree_cycle_jours"]}
        prof["date_debut_suivi"] = j1["date"].date()
        if j1["chimio"] == 1 and not pd.isna(j1["jour_dans_cycle"]):
            prof["date_derniere_dose"] = (j1["date"] - pd.Timedelta(days=int(j1["jour_dans_cycle"]) - 1)).date()
            prof["nb_cycles_avant_suivi"] = float(j1["nb_cycles_recus"])
        try:
            _, pat = auth.creer_compte_patient(S.db, f"patient{k:02d}@demo.local", MDP_DEMO, prenom, nom, prof,
                                               {"traitement": True, "modele": True})
        except auth.ErreurAuth:
            continue                                              # déjà créé : on ne duplique pas
        for _, r in h.iterrows():
            if r["questionnaire_rempli"] != 1 or pd.isna(r["traitement_pris"]):
                continue
            S.soumettre_fiche(pat, r["date"].date(), {c: float(r[c]) for c in champs})
    try:
        auth.creer_compte_soignant(S.db, "dr.martin@demo.local", MDP_DEMO, "Paul", "Martin")
    except auth.ErreurAuth:
        pass
    try:
        auth.creer_compte_admin(S.db, "admin@demo.local", MDP_DEMO, "Awa", "Admin")
    except auth.ErreurAuth:
        pass
    inf = S.db.compte("dr.martin@demo.local")
    S.db.definir_autorisations(inf["id"], S.db.ids_patients())
    d = S.db.decisions()
    print("grades (dernier jour) :", d[d.date == d.date.max()].niveau_final.value_counts().sort_index().to_dict())
    print(f"Comptes démo : patient01@demo.local … patient12@demo.local ; infirmier dr.martin@demo.local ; administrateur admin@demo.local ; mot de passe : {MDP_DEMO}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
