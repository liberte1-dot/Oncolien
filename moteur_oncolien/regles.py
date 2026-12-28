"""Moteur de regles : lit Regle.xlsx (colonnes *_machine + feuille Parametres) et calcule le grade du jour."""
from __future__ import annotations
import hashlib
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl

_NUM = r"-?inf|-?\d+(?:[.,]\d+)?"
_INTERV = re.compile(rf"([\[\]])\s*({_NUM})\s*;\s*({_NUM})\s*([\[\]])")
_SERIE = re.compile(r"consecutif\(\s*(-?\d+(?:[.,]\d+)?)\s*;\s*(\d+)\s*\)")


def _num(s: str) -> float:
    s = s.replace(",", ".")
    return math.inf if s == "inf" else -math.inf if s == "-inf" else float(s)


def parse_intervalles(txt) -> list[tuple]:
    """'[34;35] | [37.6;38[' -> [(34,35,True,True), (37.6,38,True,False)]"""
    if txt is None or str(txt).strip() in ("", "-"):
        return []
    out = []
    for part in str(txt).split("|"):
        m = _INTERV.fullmatch(part.strip())
        if not m:
            raise ValueError(f"Condition illisible : {part.strip()!r}")
        lb, lo, hi, rb = m.groups()
        out.append((_num(lo), _num(hi), lb == "[", rb == "]"))
    return out


def dans(v: float, intervalles: list[tuple]) -> bool:
    for lo, hi, inc_lo, inc_hi in intervalles:
        if (lo < v < hi) or (inc_lo and v == lo) or (inc_hi and v == hi):
            return True
    return False


@dataclass
class Regle:
    nom: str
    question: str
    type: str
    valeurs_possibles: str
    orange: list
    rouge: list
    serie: tuple | None          # (valeur, n_jours_consecutifs) pour le rouge, sinon None
    raison_orange: str
    raison_rouge: str

    def bornes(self):
        """(min, max) deduits de 'valeurs_possibles' (ex '1-10', '30 – 43', '0 ou 1')."""
        nums = [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", str(self.valeurs_possibles))]
        return (min(nums), max(nums)) if nums else (-math.inf, math.inf)


@dataclass
class Regles:
    regles: dict
    params: dict
    version: str


@dataclass
class Resultat:
    grade: int                   # 0 vert, 1 orange, 2 rouge
    details: list = field(default_factory=list)   # [{var, valeur, niveau, raison}]
    n_rouges: int = 0
    n_oranges: int = 0


def _liste(s) -> list[str]:
    return [x.strip() for x in str(s).split(";") if x.strip()]


def load_regles(path: str | Path) -> Regles:
    path = Path(path)
    version = hashlib.sha1(path.read_bytes()).hexdigest()[:10]
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.worksheets[0]
    entetes = [c.value for c in ws[1]]
    need = ["symptome", "question_patient", "type", "valeurs_possibles", "orange_machine",
            "rouge_machine", "raison_orange", "raison_rouge"]
    manque = [n for n in need if n not in entetes]
    if manque:
        raise ValueError(f"Colonnes manquantes dans {path.name} : {manque}")
    ix = {n: entetes.index(n) for n in need}
    regles = {}
    for rn, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        nom = row[ix["symptome"]]
        if not nom or not str(nom).strip():
            continue
        nom = str(nom).strip()
        try:
            orange = parse_intervalles(row[ix["orange_machine"]])
            rouge_txt = str(row[ix["rouge_machine"]] or "")
            m = _SERIE.fullmatch(rouge_txt.strip())
            serie = (float(m.group(1).replace(",", ".")), int(m.group(2))) if m else None
            rouge = [] if m else parse_intervalles(rouge_txt)
        except ValueError as e:
            raise ValueError(f"{path.name}, ligne {rn} ({nom}) : {e}") from None
        if not orange and not rouge and not serie:
            raise ValueError(f"{path.name}, ligne {rn} ({nom}) : aucune condition orange/rouge")
        regles[nom] = Regle(nom, str(row[ix["question_patient"]] or ""), str(row[ix["type"]] or ""),
                            str(row[ix["valeurs_possibles"]] or ""), orange, rouge, serie,
                            str(row[ix["raison_orange"]] or ""), str(row[ix["raison_rouge"]] or ""))
    params = {}
    if "Parametres" in wb.sheetnames:
        for k, v, *_ in wb["Parametres"].iter_rows(min_row=2, values_only=True):
            if k:
                params[str(k).strip()] = v
    for cle in ("rouge_direct", "orange_direct"):
        params[cle] = _liste(params.get(cle, ""))
        inconnus = [x for x in params[cle] if x not in regles]     # faute de frappe = regle desactivee en silence
        if inconnus:
            raise ValueError(f"{path.name}, parametre {cle} : variable inconnue {inconnus}")
    for cle, defaut in (("rouge_min_rouges", 2), ("orange_min_rouges", 1), ("orange_min_oranges", 2)):
        params[cle] = int(params.get(cle, defaut))
    return Regles(regles, params, version)


def _vide(v) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v))


def evaluer(regles: Regles, fiche: dict, precedents: list[dict] | None = None) -> Resultat:
    """fiche = valeurs du jour. precedents = fiches des jours precedents, du plus ancien au plus recent."""
    precedents = precedents or []
    res = Resultat(0)
    for nom, r in regles.regles.items():
        v = fiche.get(nom)
        if _vide(v):
            continue
        niveau = None
        if r.serie:
            valeur, n = r.serie
            if v == valeur:
                cpt = 1
                for p in reversed(precedents):
                    if p.get(nom) == valeur:
                        cpt += 1
                    else:
                        break
                if cpt >= n:
                    niveau = "rouge"
        if niveau is None and dans(v, r.rouge):
            niveau = "rouge"
        if niveau is None and dans(v, r.orange):
            niveau = "orange"
        if niveau:
            res.details.append({"var": nom, "valeur": v, "niveau": niveau,
                                "raison": r.raison_rouge if niveau == "rouge" else r.raison_orange})
    res.n_rouges = sum(d["niveau"] == "rouge" for d in res.details)
    res.n_oranges = sum(d["niveau"] == "orange" for d in res.details)
    p = regles.params
    rouge_direct = any(d["var"] in p["rouge_direct"] and d["niveau"] == "rouge" for d in res.details)
    orange_direct = any(d["var"] in p["orange_direct"] and d["niveau"] in ("orange", "rouge") for d in res.details)
    if rouge_direct or res.n_rouges >= p["rouge_min_rouges"]:
        res.grade = 2
    elif orange_direct or res.n_rouges >= p["orange_min_rouges"] or res.n_oranges >= p["orange_min_oranges"]:
        res.grade = 1
    return res


def valider_fiche(regles: Regles, fiche: dict) -> list[str]:
    """Retourne la liste des erreurs de saisie (valeur absente ou hors bornes)."""
    erreurs = []
    for nom, r in regles.regles.items():
        v = fiche.get(nom)
        if _vide(v):
            erreurs.append(f"{nom} : valeur manquante")
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            erreurs.append(f"{nom} : un nombre est attendu")
            continue
        # les seuils supposent des notes entieres et une temperature au dixieme
        if nom == "temperature_c" and abs(v * 10 - round(v * 10)) > 1e-6:
            erreurs.append(f"{nom} : une seule décimale est acceptée")
        elif nom != "temperature_c" and v != int(v):
            erreurs.append(f"{nom} : un nombre entier est attendu")
        lo, hi = r.bornes()
        if not (lo <= v <= hi):
            erreurs.append(f"{nom} : {v} hors de [{lo:g} ; {hi:g}]")
    return erreurs
