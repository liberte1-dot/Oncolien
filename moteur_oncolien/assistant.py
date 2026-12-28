"""Assistant IA — version de DÉMONSTRATION : réponses prédéfinies, aucun LLM, aucune donnée envoyée à l'extérieur.
Les textes sont à faire valider par l'équipe médicale avant tout usage réel."""
from __future__ import annotations
import json
import re
import unicodedata

from backend.constantes import AVERTISSEMENT, MESSAGES, RAPPEL, SUGGESTIONS  # noqa: F401




# Signes pour lesquels on renvoie toujours vers l'équipe, sans autre explication
_URGENCE = ["douleur thoracique", "douleur dans la poitrine", "difficulte a respirer", "du mal a respirer", "essouffle",
            "evanoui", "malaise", "saignement", "sang", "confusion", "convuls", "paralys", "envie de mourir"]


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFD", t.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _a(t: str, *mots) -> bool:
    return any(re.search(rf"\b{re.escape(m)}", t) for m in mots)


def _fmt(intervalles) -> str:
    """[(34,35,True,True),(37.6,38,True,False)] -> 'de 34 à 35 °C ou de 37,6 °C à moins de 38 °C'."""
    morceaux = []
    for lo, hi, inc_lo, inc_hi in intervalles:
        def n(x): return f"{x:g}".replace(".", ",")
        if lo == float("-inf"):
            morceaux.append(f"moins de {n(hi)} °C" if not inc_hi else f"{n(hi)} °C ou moins")
        elif hi == float("inf"):
            morceaux.append(f"{n(lo)} °C ou plus" if inc_lo else f"plus de {n(lo)} °C")
        else:
            morceaux.append(f"de {n(lo)} à {n(hi)} °C" if inc_hi else f"de {n(lo)} °C à moins de {n(hi)} °C")
    return " ou ".join(morceaux)


def repondre(question: str, regles, derniere_decision: dict | None) -> str:
    return _repondre(question, regles, derniere_decision) + "\n\n*" + RAPPEL + "*"


def _repondre(question: str, regles, derniere_decision: dict | None) -> str:
    t = _norm(question or "")
    if not t.strip():
        return "Posez votre question, ou choisissez l'une des suggestions."
    if any(m in t for m in _URGENCE):
        return ("Ce que vous décrivez peut être important. **N'attendez pas** : " + MESSAGES[2].lower()
                + " Cet assistant ne peut pas évaluer une urgence.")
    R = regles.regles
    if _a(t, "remplir", "formulaire", "fiche", "saisir", "comment"):
        return ("Dans l'onglet **Formulaire**, répondez chaque jour : cochez les symptômes que vous avez (nausées, douleurs, "
                "constipation, diarrhée) et indiquez leur intensité de 2 à 10 (non coché = aucun). Notez ensuite sur 10 vos capacités "
                "du jour (1 = très mauvais, 10 = excellent), puis votre température et si vous avez pris votre traitement.")
    if _a(t, "etat", "grade", "couleur", "resultat", "vert", "orange", "rouge", "signifie", "veut dire"):
        if not derniere_decision:
            return "Vous n'avez pas encore envoyé de fiche : remplissez le formulaire pour connaître votre grade du jour."
        n = int(derniere_decision["niveau_final"])
        txt = {0: "**Grade 1** : vos réponses du jour ne déclenchent pas d'alerte, mais cela ne remplace pas l'avis de votre équipe.",
               1: "**Grade 2** : certains signes méritent attention.",
               2: "**Grade 3** : des signes importants ont été relevés."}[n]
        raisons = json.loads(derniere_decision.get("raisons") or "[]")
        detail = ("\n\nCe qui a été relevé : " + " ; ".join(r["raison"] for r in raisons)) if raisons else ""
        return f"Votre dernier grade est {txt}\n\n{MESSAGES[n]}{detail}"
    if _a(t, "temperature", "fievre", "chaud", "frisson") and "temperature_c" in R:
        r = R["temperature_c"]
        return (f"Selon les règles de suivi, une température {_fmt(r.orange)} correspond au Grade 2 ; "
                f"{_fmt(r.rouge)} correspond au Grade 3. "
                "Mesurez-la le matin et saisissez-la dans la fiche ; en cas de doute, appelez votre équipe.")
    if _a(t, "traitement", "medicament", "oubli", "dose", "pris"):
        r = R.get("traitement_pris")
        base = f"{r.raison_orange.rstrip('.')}." if r else ""
        return (base + " Indiquez honnêtement dans la fiche si vous avez pris votre traitement : cela permet à l'équipe de vous aider. "
                "Ne doublez pas une dose sans avis de votre équipe.").strip()
    for nom, mots in {"nausee_vomissement": ("nausee", "vomi"), "douleurs_dyspnee_insomnies": ("douleur", "sommeil", "insomnie"),
                      "niveau_constipation": ("constipation",), "niveau_diarrhees": ("diarrhee",),
                      "niveau_fatigue": ("fatigue", "energie"), "niveau_appetit": ("appetit",),
                      "etat_emotionnel": ("moral", "emotion"), "capacite_cognitive": ("concentr", "memoire")}.items():
        if nom in R and _a(t, *mots):
            r = R[nom]
            return (f"{r.question}\n\nGrade 2 : {r.raison_orange}. Grade 3 : {r.raison_rouge}. "
                    "Si cela s'aggrave ou vous inquiète, contactez votre équipe soignante.")
    return ("Je n'ai pas de réponse prédéfinie à cette question. Essayez l'une des suggestions, ou contactez votre équipe "
            "soignante pour toute question médicale.")
