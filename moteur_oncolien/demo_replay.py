"""Rejoue des patients du jeu simule jour par jour dans le VRAI service (formulaire -> moteur -> base),
en mode ombre, puis evalue le ML. Valide la chaine technique de bout en bout (resultats NON cliniques).
Usage : python demo_replay.py <xlsx simule> [nb_patients]"""
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from service import creer_service
from shadow import evaluer_ombre
from train_demo import charger

xlsx = sys.argv[1]
n = int(sys.argv[2]) if len(sys.argv) > 2 else 60
df, p = charger(xlsx)
rng = np.random.default_rng(0)
ids = sorted(rng.choice(df.id_patient.unique(), n, replace=False))
tmp = Path(tempfile.mkdtemp()) / "demo.db"
S = creer_service(db_path=tmp, mode_ombre=True)
champs = [c["nom"] for c in S.champs_formulaire()]

for pid in ids:
    h = df[df.id_patient == pid].sort_values("date")
    j1 = h.iloc[0]
    prof = {k: j1[k] for k in ["age", "metastase", "chimio", "antecedent_urgences", "antecedent_hospitalisation",
                               "n_comorbidites", "ecog_etat_general", "ligne_traitement", "duree_maladie_ans",
                               "duree_cycle_jours"]}
    prof = {k: (None if pd.isna(v) else float(v)) for k, v in prof.items()}
    prof["date_debut_suivi"] = j1["date"].date()
    if j1["chimio"] == 1 and not pd.isna(j1["jour_dans_cycle"]):
        prof["date_derniere_dose"] = (j1["date"] - pd.Timedelta(days=int(j1["jour_dans_cycle"]) - 1)).date()
        prof["nb_cycles_avant_suivi"] = float(j1["nb_cycles_recus"])
    S.db.ajouter_patient(pid, "0000", prof)
    for _, r in h.iterrows():
        if r["questionnaire_rempli"] != 1 or pd.isna(r["traitement_pris"]):
            continue
        fiche = {c: float(r[c]) for c in champs}
        S.soumettre_fiche(pid, r["date"].date(), fiche)
    # evenements reels du jeu (urgences / hospitalisations)
    for _, r in h[h.urgence_ou_hospitalisation == 1].iterrows():
        S.db.declarer_evenement(pid, r["date"].date(), "urgence")

d = S.db.decisions()
print(f"{len(ids)} patients, {len(d)} fiches traitees")
print("grades des regles (%):", (d.grade_regles.value_counts(normalize=True).sort_index() * 100).round(1).to_dict())
print("niveau final == grade regles partout (mode ombre) :", bool((d.niveau_final == d.grade_regles).all()))
print("risque ML calcule sur", int(d.risque_ml.notna().sum()), "decisions")
print("evaluation mode ombre :", {k: (round(v, 3) if isinstance(v, float) else v)
                                  for k, v in evaluer_ombre(S.db, aujourdhui=pd.Timestamp("2026-12-31")).items()})
print("alertes creees :", len(S.db.alertes()))
