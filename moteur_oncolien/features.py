'''Variables du module ML d'OncoLien. UNE seule fonction, utilisée à l'entraînement ET en production.

Entrée : l'historique d'UN patient, une ligne par jour calendaire (jour sans fiche = NaN et
questionnaire_rempli = 0), trié par date. Sortie : une ligne de variables par jour, calculée
UNIQUEMENT avec ce jour et les jours précédents (causal).
'''
import numpy as np
import pandas as pd

# Sens des échelles 1-10 : 'mieux' = 10 est excellent ; 'pire' = 10 est très intense
SENS = {"capacite_physique": "mieux", "capacite_travail_loisirs": "mieux", "etat_emotionnel": "mieux",
        "capacite_cognitive": "mieux", "capacite_sociale": "mieux", "niveau_fatigue": "mieux",
        "niveau_appetit": "mieux", "nausee_vomissement": "pire", "douleurs_dyspnee_insomnies": "pire",
        "niveau_constipation": "pire", "niveau_diarrhees": "pire", "chute_cheveux": "pire"}
SYMPTOMES = list(SENS)
# Symptômes collectés par le formulaire du moteur d'inférence OncoLien (chute_cheveux n'y figure pas : elle n'influence pas les règles
# et n'apporte rien au modèle, voir notebook 3, étape 5.3). Le moteur importe ce nom.
SYMPTOMES_DEFAUT = [s for s in SYMPTOMES if s != "chute_cheveux"]
STATIQUES = ["age", "metastase", "antecedent_urgences", "antecedent_hospitalisation", "n_comorbidites",
             "ecog_etat_general", "ligne_traitement", "duree_maladie_ans"]
FENETRE_MIN = 14        # jours d'historique suffisants pour reproduire exactement les variables


def orienter(h, symptomes=SYMPTOMES):
    '''Tous les symptômes dans le même sens : 0 = aucun problème ... 9 = très grave.'''
    out = pd.DataFrame(index=h.index)
    for c in symptomes:
        out[c] = (10 - h[c]) if SENS[c] == "mieux" else (h[c] - 1)
    return out


def _pente(w):
    '''Pente (point/jour) d'une régression linéaire sur les valeurs disponibles de la fenêtre.'''
    ok = ~np.isnan(w)
    if ok.sum() < 3:
        return np.nan
    x = np.arange(len(w))[ok]; y = w[ok]
    return ((x - x.mean()) * (y - y.mean())).sum() / ((x - x.mean()) ** 2).sum()


def construire_features(h, symptomes=SYMPTOMES):
    h = h.sort_values("date").reset_index(drop=True)
    f = pd.DataFrame(index=h.index)
    O = orienter(h, symptomes)

    # ---- A. valeurs brutes du jour -------------------------------------------------
    for c in symptomes:
        f[c] = h[c]
    f["temperature_c"] = h["temperature_c"]

    # ---- B. gravité du jour (tous symptômes dans le même sens) ----------------------
    g = O.mean(axis=1, skipna=False)                 # NaN si la fiche manque (jamais de valeur inventée)
    f["gravite"] = g
    f["gravite_max"] = O.max(axis=1, skipna=False)

    # ---- C. tendances de la gravité --------------------------------------------------
    # Variations : comparées à la valeur DISPONIBLE la plus proche (on tolère quelques jours sans fiche :
    # sans cela la variation serait vide chaque fois que la veille manque, soit ~13-18 % des lignes)
    f["gravite_d1"] = g - g.shift(1).ffill(limit=3)  # variation depuis la fiche précédente (jusqu'à 3 jours de silence)
    f["gravite_d3"] = g - g.shift(3).ffill(limit=2)  # variation sur ~3 jours
    f["gravite_m3"] = g.rolling(3, min_periods=1).mean()
    f["gravite_m7"] = g.rolling(7, min_periods=1).mean()           # « niveau habituel » récent
    f["gravite_std7"] = g.rolling(7, min_periods=2).std()
    f["gravite_max7"] = g.rolling(7, min_periods=1).max()
    f["gravite_min7"] = g.rolling(7, min_periods=1).min()
    f["gravite_pente7"] = g.rolling(7, min_periods=3).apply(_pente, raw=True)
    f["gravite_ecart_habituel"] = g - f["gravite_m7"]              # aujourd'hui par rapport à son habitude

    # ---- D. tendance de chaque symptôme (sens orienté : + = s'aggrave) -------------
    for c in symptomes:
        f[f"{c}_m3"] = O[c].rolling(3, min_periods=1).mean()
        f[f"{c}_d3"] = O[c] - O[c].shift(3).ffill(limit=2)

    # ---- E. température ---------------------------------------------------------------
    t = h["temperature_c"]
    f["temp_max_3j"] = t.rolling(3, min_periods=1).max()
    f["fievre_3j"] = (f["temp_max_3j"] >= 38).astype(float)
    f["temp_d1"] = t - t.shift(1).ffill(limit=3)

    # ---- F. comportement (le silence est une information) --------------------------
    silence = (1 - h["questionnaire_rempli"].fillna(0)).astype(int)
    groupe = (silence == 0).cumsum()
    f["jours_sans_reponse"] = silence.groupby(groupe).cumsum().clip(upper=7)   # plafonné : parité avec la production
    f["taux_reponse_3j"] = h["questionnaire_rempli"].fillna(0).rolling(3, min_periods=1).mean()
    f["taux_reponse_7j"] = h["questionnaire_rempli"].fillna(0).rolling(7, min_periods=1).mean()
    f["doses_manquees_3j"] = (h["traitement_pris"] == 0).astype(int).rolling(3, min_periods=1).sum()

    # ---- G. cycle de chimiothérapie (vide si pas de chimiothérapie : NaN, pas de valeur-code) --
    f["sous_chimio"] = h["chimio"].astype(float)
    # to_numeric : la base renvoie des colonnes de type « objet » (None) pour les patients sans chimiothérapie ; sans cela np.sin plante
    jour_cycle = pd.to_numeric(h["jour_dans_cycle"], errors="coerce")
    duree_cycle = pd.to_numeric(h["duree_cycle_jours"], errors="coerce")
    f["jour_dans_cycle"] = jour_cycle
    f["nb_cycles_recus"] = pd.to_numeric(h["nb_cycles_recus"], errors="coerce")
    f["duree_cycle_jours"] = duree_cycle
    phase = (jour_cycle - 1) / duree_cycle
    f["phase_cycle"] = phase
    f["phase_sin"] = np.sin(2 * np.pi * phase)       # version cyclique : fin et début de cycle sont voisins
    f["phase_cos"] = np.cos(2 * np.pi * phase)

    # ---- H. profil fixe --------------------------------------------------------------
    for c in STATIQUES:
        f[c] = pd.to_numeric(h[c], errors="coerce")

    # ---- I. retards bruts de la gravité (gravite_l1 = hier ...) : lus par le modèle ARX (modeles_oncolien.py) ------
    # Vides conservés (NaN) ; le modèle les traite lui-même. Il faut FENETRE_MIN = 14 jours d'historique pour gravite_l13.
    for k in range(1, 14):
        f[f"gravite_l{k}"] = g.shift(k)
    return f.astype(float)


def construire_panel(df, symptomes=SYMPTOMES):
    '''Applique construire_features patient par patient (aucune fenêtre ne traverse deux patients).'''
    morceaux = []
    for pid, h in df.groupby("id_patient", sort=False):
        h = h.sort_values("date").reset_index(drop=True)
        f = construire_features(h, symptomes)
        f.insert(0, "id_patient", pid); f.insert(1, "date", h["date"].values)
        morceaux.append(f)
    return pd.concat(morceaux, ignore_index=True)
