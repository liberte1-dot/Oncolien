"""Modèles déployables du module d'alerte OncoLien. Écrit par le notebook, relu par le moteur (joblib)."""
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sklearn.linear_model import LogisticRegression

HORIZON = 7
COLS_RETARDS = [f"gravite_l{k}" for k in range(13, 0, -1)] + ["gravite"]      # du plus ancien (t-13) au plus récent (t)
COLS_EXOG = ["phase_sin", "phase_cos", "sous_chimio"]


class Calib:
    """Score -> probabilité. Trois formes sont ajustées, on garde celle de plus petit Brier :
    Platt (droite), Platt quadratique (si elle est croissante sur la plage vue), Platt avec plancher c + (1-c)*sigmoïde (le risque ne tombe pas à zéro)."""
    def __init__(self, s, y):
        s = np.asarray(s, float); y = np.asarray(y).astype(int)
        self.mu, self.sd = float(s.mean()), float(s.std() + 1e-12)
        z = (s - self.mu) / self.sd; self.zmin, self.zmax = float(z.min()), float(z.max())
        essais = {}
        m1 = LogisticRegression(C=100).fit(z[:, None], y); essais["platt"] = np.array([m1.intercept_[0], m1.coef_[0, 0]])
        m2 = LogisticRegression(C=100).fit(np.column_stack([z, z ** 2]), y); a, b = m2.coef_[0]
        if a + 2 * b * self.zmin >= 0 and a + 2 * b * self.zmax >= 0:
            essais["quadratique"] = np.array([m2.intercept_[0], a, b])
        t = minimize(self._nll, [1.0, -2.0, -2.0], args=(z, y), method="Nelder-Mead", options={"xatol": 1e-4, "fatol": 1e-8, "maxiter": 2000}).x
        if t[0] > 0: essais["plancher"] = t
        brier = {k: float(np.mean((self._p(k, q, z) - y) ** 2)) for k, q in essais.items()}
        self.type = min(brier, key=brier.get); self.q = essais[self.type]

    @staticmethod
    def _p(type_, q, z):
        if type_ == "platt": lin = q[0] + q[1] * z
        elif type_ == "quadratique": lin = q[0] + q[1] * z + q[2] * z * z
        else:
            c = 0.5 / (1 + np.exp(-q[2])); lin = q[0] * z + q[1]
            return c + (1 - c) / (1 + np.exp(-np.clip(lin, -60, 60)))
        return 1 / (1 + np.exp(-np.clip(lin, -60, 60)))

    @staticmethod
    def _nll(t, z, y):
        p = np.clip(Calib._p("plancher", t, z), 1e-9, 1 - 1e-9)
        return -np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)) + 1e-4 * t[0] ** 2

    def predict(self, s):
        z = (np.asarray(s, float) - self.mu) / self.sd
        if self.type == "quadratique": z = np.clip(z, self.zmin, self.zmax)      # au-delà de la plage vue : plafonné (reste croissant)
        return self._p(self.type, self.q, z)


def remplir_retards(M, med=None):
    """Séries de 14 jours (une ligne par patient-jour). Un jour sans fiche reprend la dernière valeur connue (3 jours au plus),
    le début de suivi reprend la première valeur connue, le reste prend la médiane de l'entraînement."""
    D = pd.DataFrame(np.asarray(M, float)).ffill(axis=1, limit=3).bfill(axis=1).values
    return D if med is None else np.where(np.isnan(D), med, D)


def _dessin(R, E, lags, med):
    return np.column_stack([np.ones(len(R)), remplir_retards(R, med)[:, -lags:], np.nan_to_num(np.asarray(E, float))])


def ajuster_arx(R, E, futurs, lags):
    """R : retards (n, 14) ; E : exogènes (n, 3) ; futurs : (n, 7) gravité réelle à t+1 ... t+7 (NaN si inconnue)."""
    med = np.nanmedian(remplir_retards(R), axis=0); D = _dessin(R, E, lags, med); coefs = []
    for h in range(HORIZON):
        m = ~np.isnan(futurs[:, h]); coefs.append(np.linalg.lstsq(D[m], futurs[m, h], rcond=None)[0])
    return {"lags": int(lags), "med": med, "coefs": np.array(coefs)}


def score_arx(par, R, E):
    """Plus forte gravité prévue sur les 7 prochains jours."""
    return (_dessin(R, E, par["lags"], par["med"]) @ par["coefs"].T).max(axis=1)


class ModeleARX:
    """predict_proba(X) : X contient COLS_RETARDS + COLS_EXOG (variables calculées par construire_features)."""
    def __init__(self, par, calib):
        self.par, self.calib = par, calib

    @property
    def colonnes(self):
        return COLS_RETARDS + COLS_EXOG

    def predict_proba(self, X):
        X = X[self.colonnes]
        s = score_arx(self.par, X[COLS_RETARDS].values.astype(float), X[COLS_EXOG].values.astype(float))
        p = self.calib.predict(s); return np.column_stack([1 - p, p])


class ModeleScore:
    """Estimateur sklearn (régression logistique ou XGBoost) + calibration."""
    def __init__(self, estimateur, colonnes, calib, mode):
        self.estimateur, self.colonnes, self.calib, self.mode = estimateur, list(colonnes), calib, mode

    def predict_proba(self, X):
        Xn = X[self.colonnes].values.astype(float)
        s = self.estimateur.decision_function(Xn) if self.mode == "decision" else self.estimateur.predict_proba(Xn)[:, 1]
        p = self.calib.predict(s); return np.column_stack([1 - p, p])
