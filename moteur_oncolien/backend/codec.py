"""Sérialisation JSON des résultats (DataFrames, dates, dictionnaires à clés entières) et opération inverse côté client."""
from __future__ import annotations
from datetime import date, datetime

import numpy as np
import pandas as pd


def encoder(o):
    if isinstance(o, pd.DataFrame):
        brut = o.astype(object).where(o.notna(), None)
        return {"__df__": {"colonnes": [str(c) for c in o.columns], "types": [str(t) for t in o.dtypes],
                           "lignes": [[encoder(v) for v in l] for l in brut.values.tolist()]}}
    if isinstance(o, pd.Timestamp):
        return {"__dt__": o.isoformat()}
    if isinstance(o, datetime):
        return {"__dt__": o.isoformat()}
    if isinstance(o, date):
        return {"__date__": o.isoformat()}
    if isinstance(o, np.generic):
        return encoder(o.item())
    if isinstance(o, float) and o != o:
        return None
    if isinstance(o, dict):
        if all(isinstance(k, str) for k in o):
            return {k: encoder(v) for k, v in o.items()}
        return {"__map__": [[encoder(k), encoder(v)] for k, v in o.items()]}
    if isinstance(o, (list, tuple, set)):
        return [encoder(v) for v in o]
    return o


def decoder(o):
    if isinstance(o, list):
        return [decoder(v) for v in o]
    if isinstance(o, dict):
        if "__df__" in o:
            d = o["__df__"]
            df = pd.DataFrame([[decoder(v) for v in l] for l in d["lignes"]], columns=d["colonnes"])
            for col, t in zip(d["colonnes"], d["types"]):
                if t.startswith("datetime64"):
                    df[col] = pd.to_datetime(df[col])
                elif t.startswith("float"):
                    df[col] = pd.to_numeric(df[col], errors="coerce").astype(float)
                elif t.startswith("int") or t.startswith("bool"):
                    df[col] = df[col].astype(t) if len(df) else df[col]
            return df
        if "__dt__" in o:
            return pd.Timestamp(o["__dt__"])
        if "__date__" in o:
            return date.fromisoformat(o["__date__"])
        if "__map__" in o:
            return {decoder(k): decoder(v) for k, v in o["__map__"]}
        return {k: decoder(v) for k, v in o.items()}
    return o
