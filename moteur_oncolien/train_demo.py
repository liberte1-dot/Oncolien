"""Entraine un modele DEMO sur le jeu simule pour valider la chaine technique (PAS un modele clinique).
Le vrai modele du collegue remplace modele/model.joblib et modele/meta.json (meme format)."""
import json
import sys
from datetime import date

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, precision_recall_curve
from sklearn.model_selection import GroupShuffleSplit
from xgboost import XGBClassifier

import config
from features import construire_features, SYMPTOMES_DEFAUT

XLSX = sys.argv[1] if len(sys.argv) > 1 else "52bb06a8-OncoLien_dataset_complet_simule.xlsx"


def charger(xlsx):
    s = pd.read_excel(xlsx, sheet_name="Suivi_quotidien")
    p = pd.read_excel(xlsx, sheet_name="Patients")
    p["chimio"] = p["traitements"].str.contains("Chimiotherapie", na=False).astype(int)
    p["metastase"] = p["metastase"].map({"oui": 1, "non": 0})
    p["duree_maladie_ans"] = p["duree_maladie"].astype(str).str.extract(r"(\d+)")[0].astype(float)
    cols = ["id_patient", "age", "metastase", "chimio", "antecedent_urgences", "antecedent_hospitalisation",
            "n_comorbidites", "ecog_etat_general", "ligne_traitement", "duree_cycle_jours", "duree_maladie_ans"]
    df = s.merge(p[cols], on="id_patient")
    df["date"] = pd.to_datetime(df["date"])
    return df, p


def main():
    df, _ = charger(XLSX)
    F = []
    for pid, h in df.groupby("id_patient"):
        h = h.sort_values("date")
        f = construire_features(h, SYMPTOMES_DEFAUT)
        f["id_patient"], f["y"], f["elig"] = pid, h["aggravation_7j"].values, h["eligible_entrainement"].values
        F.append(f)
    F = pd.concat(F)
    F = F[F.elig == 1]
    feats = [c for c in F.columns if c not in ("id_patient", "y", "elig")]
    tr, te = next(GroupShuffleSplit(1, test_size=.25, random_state=0).split(F, groups=F.id_patient))
    m = XGBClassifier(n_estimators=200, max_depth=4, learning_rate=.05, subsample=.8, eval_metric="aucpr")
    m.fit(F.iloc[tr][feats], F.iloc[tr].y)
    pr = m.predict_proba(F.iloc[te][feats])[:, 1]
    prec, rec, thr = precision_recall_curve(F.iloc[te].y, pr)
    i = int(np.where(rec[:-1] >= 0.80)[0][-1])
    seuil = float(thr[i])
    print(f"PR-AUC test {average_precision_score(F.iloc[te].y, pr):.3f} (taux de base {F.iloc[te].y.mean():.3f}); "
          f"seuil rappel>=80% : {seuil:.3f}, precision {prec[i]:.3f}")
    config.MODELE_DIR.mkdir(exist_ok=True)
    joblib.dump(m, config.MODELE_DIR / "model.joblib")
    (config.MODELE_DIR / "meta.json").write_text(json.dumps({
        "version": f"demo-simule-{date.today().isoformat()}", "features": feats, "seuil": seuil,
        "symptomes": SYMPTOMES_DEFAUT,
        "entraine_sur": "DONNEES SIMULEES - non clinique, valide uniquement la chaine technique"},
        ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
