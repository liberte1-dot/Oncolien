"""Services métier du serveur : toutes les opérations de l'API passent ici.

Chaque fonction :
  1. relit le compte dans la base (rôle et activation) : l'identité du jeton n'est jamais crue sur parole ;
  2. refuse tout ce qui sort des droits du rôle (AccesRefuse) ;
  3. journalise les actions sensibles.
L'API (backend/main.py) n'est qu'une enveloppe HTTP autour de cette classe.
"""
from __future__ import annotations
import json
import os
from datetime import date, timedelta

import pandas as pd

import assistant
import auth
import classement as cl
import config
from backend.constantes import ACTIONS, MESSAGES, ROLES, STATUTS_ALERTE
from service import Service, creer_service

RISQUE_PATIENTE = os.getenv("ONCOLIEN_RISQUE_PATIENTE", "0") == "1"   # affichage du risque du modèle à la patiente


class AccesRefuse(PermissionError):
    """L'utilisateur n'a pas le droit de faire cela (message affichable)."""


def _sans_secret(c: dict) -> dict:
    return {k: c[k] for k in ("id", "role", "identifiant", "prenom", "nom", "id_patient", "doit_changer")}


def _profil_valide(p: dict) -> dict:
    """Contrôle côté serveur du profil médical envoyé à l'inscription."""
    def nombre(cle, mini, maxi, obligatoire=False):
        v = p.get(cle)
        if v is None and not obligatoire:
            return None
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not mini <= v <= maxi:
            raise ValueError(f"Profil : valeur invalide pour {cle}.")
        return float(v)

    out = {"age": nombre("age", 18, 110, True)}
    for cle in ("metastase", "chimio", "antecedent_urgences", "antecedent_hospitalisation"):
        out[cle] = nombre(cle, 0, 1, True)
        if out[cle] not in (0.0, 1.0):
            raise ValueError(f"Profil : valeur invalide pour {cle}.")
    out["n_comorbidites"] = nombre("n_comorbidites", 0, 20)
    out["duree_maladie_ans"] = nombre("duree_maladie_ans", 0, 60)
    out["duree_cycle_jours"] = nombre("duree_cycle_jours", 7, 42)
    dose = p.get("date_derniere_dose")
    if dose is not None:
        dose = dose if isinstance(dose, date) else date.fromisoformat(str(dose))
        if dose > date.today():
            raise ValueError("Profil : la dernière dose ne peut pas être dans le futur.")
    out["date_derniere_dose"] = dose
    out["date_debut_suivi"] = date.today()
    return out


class Services:
    def __init__(self, service: Service):
        self.S = service
        self.db = service.db

    # ------------------------------------------------------------------ identité et droits
    def _qui(self, compte: dict, *roles: str) -> dict:
        c = self.db.compte_par_id(int((compte or {}).get("id", -1)))
        if not c or not c["actif"]:
            raise AccesRefuse("Votre session n'est plus valide. Veuillez vous reconnecter.")
        if roles and c["role"] not in roles:
            raise AccesRefuse("Vous n'avez pas accès à cette fonction.")
        return c

    def _pid_autorise(self, c: dict, id_patient: str) -> str:
        if id_patient not in self.db.autorisations(c["id"]):
            raise AccesRefuse("Ce dossier ne fait pas partie des patientes qui vous sont autorisées.")
        return id_patient

    def _noms(self) -> dict:
        return self.db.comptes_patients()

    def _nom_compte(self, id_compte) -> str:
        c = self.db.compte_par_id(int(id_compte)) if pd.notna(id_compte) else None
        return f"{c['prenom']} {c['nom']}".strip() if c else "—"

    # ------------------------------------------------------------------ authentification
    def connecter(self, identifiant: str, mdp: str) -> dict:
        return _sans_secret(auth.connecter(self.db, identifiant, mdp))

    def inscrire_patiente(self, identifiant, mdp, prenom, nom, profil, consentements) -> dict:
        auth.creer_compte_patient(self.db, identifiant, mdp, prenom, nom, _profil_valide(profil), consentements)
        return self.connecter(identifiant, mdp)

    def journaliser(self, compte: dict, action: str, cible: str = ""):
        self.db.journaliser(compte["id"], action, cible)

    # ------------------------------------------------------------------ profil (tous les rôles)
    def mon_profil(self, compte: dict) -> dict:
        c = self._qui(compte)
        return {**_sans_secret(c), "cree_le": c["cree_le"], "role_libelle": ROLES[c["role"]]}

    def modifier_mon_profil(self, compte: dict, prenom: str, nom: str):
        c = self._qui(compte)
        if not prenom.strip() or not nom.strip():
            raise ValueError("Le prénom et le nom sont obligatoires.")
        self.db.maj_identite(c["id"], prenom.strip(), nom.strip())
        self.db.journaliser(c["id"], "profil_modifie", "")

    def changer_mon_mdp(self, compte: dict, ancien: str, nouveau: str):
        c = self._qui(compte)
        auth.changer_mdp(self.db, c["id"], ancien, nouveau)

    # ================================================================== PATIENTE
    def formulaire(self, compte: dict) -> list[dict]:
        self._qui(compte, "patient")
        return self.S.champs_formulaire()

    def suivi_du_jour(self, compte: dict) -> dict | None:
        c = self._qui(compte, "patient")
        return self.db.fiche(c["id_patient"], date.today())

    def enregistrer_suivi(self, compte: dict, fiche: dict, remarque: str = "", correction: bool = False) -> dict:
        c = self._qui(compte, "patient")
        pid = c["id_patient"]
        if self.db.fiche(pid, date.today()) and not correction:
            raise ValueError("Un suivi existe déjà pour aujourd'hui. Choisissez « Corriger ma saisie » pour le remplacer.")
        dec = self.S.soumettre_fiche(pid, date.today(), fiche)        # valide les bornes, enregistre, évalue, alerte
        if remarque.strip():
            self.db.ajouter_remarque(pid, date.today(), remarque.strip())
        self.db.journaliser(c["id"], "suivi_corrige" if correction else "suivi_enregistre", pid)
        if dec.niveau_final >= 1:
            self.db.journaliser(c["id"], "alerte_creee", pid)
        return {"niveau": int(dec.niveau_final), "message": dec.message, "raisons": [r["raison"] for r in dec.raisons]}

    def _grade_message(self, niveau: int) -> str:
        return MESSAGES[int(niveau)]

    def resume_patiente(self, compte: dict) -> dict:
        c = self._qui(compte, "patient")
        d = self.db.decisions_patient(c["id_patient"])
        f = self.db.fiches_patient(c["id_patient"])
        dern = d.iloc[-1] if len(d) else None
        n7 = int((f["date"] >= pd.Timestamp(date.today() - timedelta(days=6))).sum()) if len(f) else 0
        return {"dernier_suivi": None if dern is None else dern["date"],
                "niveau": None if dern is None else int(dern["niveau_final"]),
                "message": None if dern is None else self._grade_message(dern["niveau_final"]),
                "suivi_aujourdhui": bool(len(d) and d.iloc[-1]["date"] == date.today().isoformat()),
                "suivis_7j": n7, "risque_visible": RISQUE_PATIENTE}

    def evolution_patiente(self, compte: dict, jours: int) -> dict:
        c = self._qui(compte, "patient")
        pid = c["id_patient"]
        debut = date.today() - timedelta(days=jours - 1)
        f, d = self.db.fiches_patient(pid), self.db.decisions_patient(pid)
        if len(f):
            f = f[f["date"] >= pd.Timestamp(debut)]
        if len(d):
            d = d[d["date"] >= debut.isoformat()].copy()
        presents = set(pd.to_datetime(f["date"]).dt.date) if len(f) else set()
        premier = self.db.patient(pid)["date_debut_suivi"]
        depuis = max(debut, date.fromisoformat(premier)) if premier else debut
        manquants = [depuis + timedelta(days=k) for k in range((date.today() - depuis).days + 1)
                     if (depuis + timedelta(days=k)) not in presents]
        out = {"fiches": f, "decisions": d, "jours_sans_suivi": manquants, "predictions": None, "risque_visible": RISQUE_PATIENTE}
        if RISQUE_PATIENTE:
            out["predictions"] = self._predictions(pid, depuis_jour=debut)
        return out

    def profil_medical_patiente(self, compte: dict) -> dict:
        c = self._qui(compte, "patient")
        p = self.db.patient(c["id_patient"]) or {}
        return {k: p.get(k) for k in ("age", "metastase", "chimio", "antecedent_urgences", "antecedent_hospitalisation",
                                       "n_comorbidites", "duree_maladie_ans", "duree_cycle_jours", "date_derniere_dose",
                                       "date_debut_suivi")}

    def repondre_assistant(self, compte: dict, question: str) -> str:
        c = self._qui(compte, "patient")
        d = self.db.decisions_patient(c["id_patient"])
        derniere = d.iloc[-1].to_dict() if len(d) else None
        return assistant.repondre(question, self.S.regles, derniere)

    # ================================================================== prédictions (partagé)
    def _observe(self, decisions: pd.DataFrame, evenements: pd.DataFrame, jour: str) -> bool | None:
        """Aggravation réellement observée dans les 7 jours qui suivent `jour` (None tant que la période n'est pas écoulée)."""
        j = date.fromisoformat(jour)
        if j + timedelta(days=7) > date.today():
            return None
        fin = (j + timedelta(days=7)).isoformat()
        rouge = ((decisions["grade_regles"] == 2) & (decisions["date"] > jour) & (decisions["date"] <= fin)).any()
        ev = len(evenements) > 0 and ((evenements["date"] > jour) & (evenements["date"] <= fin)).any()
        return bool(rouge or ev)

    def _predictions(self, pid: str, depuis_jour: date | None = None) -> pd.DataFrame:
        d = self.db.decisions_patient(pid)
        if d.empty:
            return pd.DataFrame(columns=["date", "periode", "risque", "calcule", "version", "observe"])
        ev = self.db.evenements()
        ev = ev[ev["id_patient"] == pid] if len(ev) else ev
        lignes = []
        for _, r in d.iterrows():
            if depuis_jour and r["date"] < depuis_jour.isoformat():
                continue
            j = date.fromisoformat(r["date"])
            lignes.append({"date": r["date"], "periode": f"{(j + timedelta(days=1)):%d/%m} au {(j + timedelta(days=7)):%d/%m}",
                           "risque": None if pd.isna(r["risque_ml"]) else float(r["risque_ml"]),
                           "calcule": pd.notna(r["risque_ml"]), "version": r["version_modele"],
                           "au_dessus_seuil": bool(pd.notna(r["risque_ml"]) and r["risque_ml"] >= self.S.predicteur.seuil),
                           "observe": self._observe(d, ev, r["date"])})
        return pd.DataFrame(lignes)

    # ================================================================== INFIRMIER
    def _autorisees(self, c: dict) -> list[str]:
        return self.db.autorisations(c["id"])

    def liste_patientes(self, compte: dict) -> pd.DataFrame:
        c = self._qui(compte, "soignant")
        df = cl.classement(self.db, date.today())
        return df[df["id_patient"].isin(self._autorisees(c))].reset_index(drop=True)

    def tableau_soignant(self, compte: dict) -> dict:
        c = self._qui(compte, "soignant")
        liste = self.liste_patientes(compte)
        pids = self._autorisees(c)
        al = self.db.alertes()
        al = al[al["id_patient"].isin(pids)] if len(al) else al
        actives = al[al["statut"].isin(["nouvelle", "en_cours"])] if len(al) else al
        jours = [date.today() - timedelta(days=k) for k in range(6, -1, -1)]
        par_jour = (al.groupby("date").size() if len(al) else pd.Series(dtype=int))
        evol = pd.DataFrame({"date": [j.isoformat() for j in jours],
                             "alertes": [int(par_jour.get(j.isoformat(), 0)) for j in jours]})
        return {"n_patientes": len(liste), "alertes_actives": len(actives),
                "grades_eleves": int((liste["niveau"] == 2).sum()) if len(liste) else 0,
                "suivi_regulier": self._suivi_regulier(pids), "grades": self._repartition(liste),
                "evolution_alertes": evol, "priorite": liste.head(8), "statuts": self._statuts(al)}

    @staticmethod
    def _repartition(liste: pd.DataFrame) -> dict:
        n = liste["niveau"] if len(liste) else pd.Series(dtype=float)
        return {"Grade 1": int((n == 0).sum()), "Grade 2": int((n == 1).sum()), "Grade 3": int((n == 2).sum()),
                "Sans suivi aujourd'hui": int(n.isna().sum())}

    @staticmethod
    def _statuts(al: pd.DataFrame) -> dict:
        return {lib: int((al["statut"] == k).sum()) if len(al) else 0 for k, lib in STATUTS_ALERTE.items()}

    def _suivi_regulier(self, pids: list[str]) -> float | None:
        """Part des patientes suivies depuis au moins 7 jours qui ont envoyé un suivi au moins 5 jours sur les 7 derniers."""
        debut = (date.today() - timedelta(days=6)).isoformat()
        eligibles = reguliers = 0
        for pid in pids:
            p = self.db.patient(pid)
            if not p or not p["date_debut_suivi"] or p["date_debut_suivi"] > debut:
                continue
            eligibles += 1
            f = self.db.fiches_patient(pid)
            if len(f) and int((f["date"] >= pd.Timestamp(debut)).sum()) >= 5:
                reguliers += 1
        return None if eligibles == 0 else reguliers / eligibles

    def dossier(self, compte: dict, id_patient: str) -> dict:
        c = self._qui(compte, "soignant")
        pid = self._pid_autorise(c, id_patient)
        self.db.journaliser(c["id"], "consultation_dossier", pid)
        d, f = self.db.decisions_patient(pid), self.db.fiches_patient(pid)
        al = self.db.alertes()
        al = al[al["id_patient"] == pid] if len(al) else al
        return {"id_patient": pid, "nom": self._noms().get(pid, pid), "profil": self.db.patient(pid) or {},
                "decisions": d, "fiches": f, "predictions": self._predictions(pid), "alertes": al,
                "consultations": self.db.consultations(pid), "notes": self.db.notes(pid),
                "remarques": self.db.remarques(pid), "seuil": self.S.predicteur.seuil,
                "version_modele": self.S.predicteur.version, "version_regles": self.S.regles.version,
                "mode_ombre": self.S.moteur.mode_ombre}

    def grade_a_la_date(self, compte: dict, id_patient: str, jour: date) -> dict | None:
        c = self._qui(compte, "soignant")
        pid = self._pid_autorise(c, id_patient)
        d = self.db.decisions_patient(pid)
        ligne = d[d["date"] == jour.isoformat()]
        if ligne.empty:
            return None
        r = ligne.iloc[-1]
        return {"niveau": int(r["niveau_final"]), "version_regles": r["version_seuils"], "date": r["date"],
                "raisons": json.loads(r["raisons"] or "[]")}

    def ajouter_note(self, compte: dict, id_patient: str, texte: str):
        c = self._qui(compte, "soignant")
        pid = self._pid_autorise(c, id_patient)
        if not texte.strip():
            raise ValueError("La note est vide.")
        self.db.ajouter_note(pid, c["id"], date.today(), texte.strip())
        self.db.journaliser(c["id"], "note_ajoutee", pid)

    def declarer_evenement(self, compte: dict, id_patient: str, type_: str):
        c = self._qui(compte, "soignant")
        pid = self._pid_autorise(c, id_patient)
        self.db.declarer_evenement(pid, date.today(), type_)
        self.db.journaliser(c["id"], f"evenement_{type_}", pid)

    # ---- alertes
    def alertes_soignant(self, compte: dict) -> pd.DataFrame:
        c = self._qui(compte, "soignant")
        al = self.db.alertes()
        if al.empty:
            return al.assign(patiente=[], affectee=[])
        al = al[al["id_patient"].isin(self._autorisees(c))].copy()
        noms = self._noms()
        al["patiente"] = al["id_patient"].map(lambda p: noms.get(p, p))
        al["affectee"] = al["affectee_a"].map(self._nom_compte)
        return al.sort_values(["niveau", "date"], ascending=[False, False]).reset_index(drop=True)

    def agir_alerte(self, compte: dict, id_alerte: int, statut: str | None = None, affectee_a: int | None = None,
                    retour: str | None = None, note: str | None = None):
        c = self._qui(compte, "soignant")
        a = self.db.alerte(int(id_alerte))
        if not a:
            raise ValueError("Alerte introuvable.")
        self._pid_autorise(c, a["id_patient"])
        if statut is not None and statut not in STATUTS_ALERTE:
            raise ValueError("Statut d'alerte inconnu.")
        if retour not in (None, "justifiee", "fausse_alerte"):
            raise ValueError("Retour d'évaluation inconnu.")
        if affectee_a is not None:
            cible = self.db.compte_par_id(int(affectee_a))
            if not cible or cible["role"] != "soignant" or not cible["actif"]:
                raise ValueError("L'affectation n'est possible qu'à un infirmier actif.")
        self.db.maj_alerte(int(id_alerte), statut, affectee_a, retour, note)
        self.db.journaliser(c["id"], "alerte_maj", f"{a['id_patient']}:{statut or 'affectation'}")

    def infirmiers_actifs(self, compte: dict) -> dict:
        self._qui(compte, "soignant", "admin")
        df = self.db.comptes("soignant")
        return {int(r.id): f"{r.prenom} {r.nom}" for r in df.itertuples() if r.actif}

    # ---- consultations
    def consultations_soignant(self, compte: dict) -> pd.DataFrame:
        c = self._qui(compte, "soignant")
        k = self.db.consultations()
        if k.empty:
            return k.assign(patiente=[])
        k = k[k["id_patient"].isin(self._autorisees(c))].copy()
        noms = self._noms()
        k["patiente"] = k["id_patient"].map(lambda p: noms.get(p, p))
        return k.reset_index(drop=True)

    def enregistrer_consultation(self, compte: dict, id_patient: str, jour: date, motif: str, compte_rendu: str, statut: str):
        c = self._qui(compte, "soignant")
        pid = self._pid_autorise(c, id_patient)
        if not motif.strip():
            raise ValueError("Indiquez le motif de la consultation.")
        self.db.ajouter_consultation(pid, c["id"], jour, motif.strip(), compte_rendu.strip(), statut)
        self.db.journaliser(c["id"], "consultation_enregistree", pid)

    def statistiques_soignant(self, compte: dict) -> dict:
        c = self._qui(compte, "soignant")
        pids = self._autorisees(c)
        return self._stats(pids)

    def _stats(self, pids: list[str]) -> dict:
        depuis = date.today() - timedelta(days=29)
        d = self.db.decisions()
        d = d[d["id_patient"].isin(pids) & (d["date"] >= depuis.isoformat())] if len(d) else d
        al = self.db.alertes()
        al = al[al["id_patient"].isin(pids)] if len(al) else al
        fiches = d.groupby("date").size().rename("suivis").reset_index() if len(d) else pd.DataFrame(columns=["date", "suivis"])
        grades = (d.assign(grade=d["niveau_final"].map({0: "Grade 1", 1: "Grade 2", 2: "Grade 3"}))
                  .groupby(["date", "grade"]).size().rename("patientes").reset_index()) if len(d) else pd.DataFrame(columns=["date", "grade", "patientes"])
        k = self.db.consultations()
        return {"suivis_par_jour": fiches, "grades_par_jour": grades, "statuts_alertes": self._statuts(al),
                "n_consultations": int(k["id_patient"].isin(pids).sum()) if len(k) else 0}

    # ================================================================== ADMINISTRATEUR
    def tableau_admin(self, compte: dict) -> dict:
        self._qui(compte, "admin")
        cs = self.db.comptes()
        liste = cl.classement(self.db, date.today())
        al = self.db.alertes()
        act = self.db.activite_recente(8)
        act["libelle"] = act["action"].map(lambda a: ACTIONS.get(a, a))
        return {"n_patientes": int((cs["role"] == "patient").sum()), "n_infirmiers": int((cs["role"] == "soignant").sum()),
                "n_admins": int((cs["role"] == "admin").sum()), "actifs": int(cs["actif"].sum()),
                "desactives": int((cs["actif"] == 0).sum()), "n_consultations": int(len(self.db.consultations())),
                "alertes_actives": int(al["statut"].isin(["nouvelle", "en_cours"]).sum()) if len(al) else 0,
                "n_alertes": int(len(al)), "grades": self._repartition(liste), "activite": act}

    def utilisateurs(self, compte: dict) -> pd.DataFrame:
        self._qui(compte, "admin")
        return self.db.comptes()

    def creer_utilisateur(self, compte: dict, role: str, identifiant: str, mdp: str, prenom: str, nom: str):
        c = self._qui(compte, "admin")
        if role == "soignant":
            auth.creer_compte_soignant(self.db, identifiant, mdp, prenom, nom)
        elif role == "admin":
            auth.creer_compte_admin(self.db, identifiant, mdp, prenom, nom)
        else:
            raise ValueError("Les comptes patientes se créent par l'inscription de la patiente.")
        self.db.journaliser(c["id"], "compte_modifie", f"création:{identifiant}")

    def modifier_utilisateur(self, compte: dict, id_compte: int, prenom: str, nom: str, role: str | None = None):
        c = self._qui(compte, "admin")
        cible = self.db.compte_par_id(int(id_compte))
        if not cible:
            raise ValueError("Compte introuvable.")
        if role and role != cible["role"]:
            if "patient" in (role, cible["role"]):
                raise ValueError("Le rôle patiente ne peut pas être attribué ou retiré : il est lié à un dossier de suivi.")
            if cible["role"] == "admin" and self._seul_admin(cible):
                raise ValueError("Impossible : ce compte est le dernier administrateur actif.")
        if not prenom.strip() or not nom.strip():
            raise ValueError("Le prénom et le nom sont obligatoires.")
        self.db.maj_identite(int(id_compte), prenom.strip(), nom.strip(), role if role != cible["role"] else None)
        self.db.affecter_orphelines()
        self.db.journaliser(c["id"], "compte_modifie", cible["identifiant"])

    def _seul_admin(self, cible: dict) -> bool:
        admins = self.db.comptes("admin")
        return int(admins["actif"].sum()) <= 1 and bool(cible["actif"])

    def changer_activation(self, compte: dict, id_compte: int, actif: bool):
        c = self._qui(compte, "admin")
        cible = self.db.compte_par_id(int(id_compte))
        if not cible:
            raise ValueError("Compte introuvable.")
        if not actif and cible["id"] == c["id"]:
            raise ValueError("Vous ne pouvez pas désactiver votre propre compte.")
        if not actif and cible["role"] == "admin" and self._seul_admin(cible):
            raise ValueError("Impossible : ce compte est le dernier administrateur actif.")
        self.db.maj_compte(int(id_compte), actif=int(actif))
        self.db.affecter_orphelines()
        self.db.journaliser(c["id"], "compte_active" if actif else "compte_desactive", cible["identifiant"])

    def reinitialiser_mdp_utilisateur(self, compte: dict, id_compte: int, nouveau_mdp: str):
        c = self._qui(compte, "admin")
        cible = self.db.compte_par_id(int(id_compte))
        if not cible:
            raise ValueError("Compte introuvable.")
        auth.reinitialiser_mdp(self.db, cible["identifiant"], nouveau_mdp)
        self.db.journaliser(c["id"], "reinitialisation_mdp", cible["identifiant"])

    def patientes_pour_autorisation(self, compte: dict) -> dict:
        self._qui(compte, "admin")
        return self._noms()

    def autorisations_de(self, compte: dict, id_soignant: int) -> list[str]:
        self._qui(compte, "admin")
        return self.db.autorisations(int(id_soignant))

    def definir_autorisations(self, compte: dict, id_soignant: int, ids_patients: list[str]):
        c = self._qui(compte, "admin")
        cible = self.db.compte_par_id(int(id_soignant))
        if not cible or cible["role"] != "soignant":
            raise ValueError("Les autorisations concernent uniquement les comptes infirmiers.")
        self.db.definir_autorisations(int(id_soignant), list(ids_patients))
        self.db.journaliser(c["id"], "autorisations_modifiees", cible["identifiant"])

    def parametres(self, compte: dict) -> dict:
        self._qui(compte, "admin")
        regles = pd.DataFrame([{"Variable": n, "Orange": r.raison_orange, "Rouge": r.raison_rouge}
                               for n, r in self.S.regles.regles.items()])
        return {"generaux": {"Mode ombre du modèle (le modèle n'influence pas la décision)": "oui" if self.S.moteur.mode_ombre else "non",
                             "Affichage du risque du modèle à la patiente": "oui" if RISQUE_PATIENTE else "non",
                             "Historique minimal avant prédiction": f"{config.MIN_HISTORIQUE_ML} jours",
                             "Fenêtre d'historique relue": f"{config.FENETRE_HISTORIQUE} jours",
                             "Seuil d'alerte du modèle": f"{self.S.predicteur.seuil:.1%}",
                             "Déconnexion automatique (patiente / professionnels)": "30 min / 20 min",
                             "Verrouillage après échecs de connexion": f"{auth.ECHECS_MAX} échecs, {auth.VERROU_MINUTES} min"},
                "versions": {"Version du modèle": self.S.predicteur.version, "Version des règles (empreinte de Regle.xlsx)": self.S.regles.version},
                "regles": regles, "params_regles": self.S.regles.params}

    def journal(self, compte: dict, n: int = 500) -> pd.DataFrame:
        self._qui(compte, "admin")
        j = self.db.journal(n)
        if j.empty:
            return j.assign(Action=[], Utilisateur=[])
        j["Action"] = j["action"].map(lambda a: ACTIONS.get(a, a))
        j["Utilisateur"] = j["id_compte"].map(self._nom_compte)
        return j

    def statistiques_admin(self, compte: dict) -> dict:
        self._qui(compte, "admin")
        return self._stats(self.db.ids_patients())


def services(service: Service | None = None) -> Services:
    return Services(service or creer_service())
