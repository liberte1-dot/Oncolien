"""Base de données : SQLite (prototype, tests) ou PostgreSQL (production), même schéma, mêmes méthodes.
`DB("chemin.db")` -> SQLite ;  `DB("postgresql://utilisateur:mdp@hote:5432/base")` -> PostgreSQL.
Les requêtes sont écrites avec des `?` et en SQL commun aux deux moteurs ; l'adaptation est faite dans `_Conn`."""
from __future__ import annotations
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

SCHEMA = """
CREATE TABLE IF NOT EXISTS patients(
  id_patient TEXT PRIMARY KEY, code_hash TEXT, age INT, metastase INT, chimio INT,
  antecedent_urgences INT, antecedent_hospitalisation INT, n_comorbidites INT, ecog_etat_general INT,
  ligne_traitement INT, duree_maladie_ans REAL, duree_cycle_jours REAL, nb_cycles_avant_suivi REAL,
  date_derniere_dose TEXT, date_debut_suivi TEXT);
CREATE TABLE IF NOT EXISTS fiches(
  id_patient TEXT, date TEXT, donnees TEXT, PRIMARY KEY(id_patient, date));
CREATE TABLE IF NOT EXISTS decisions(
  id_patient TEXT, date TEXT, grade_regles INT, niveau_final INT, risque_ml REAL, alerte_ml INT,
  mode_ombre INT, version_seuils TEXT, version_modele TEXT, raisons TEXT, PRIMARY KEY(id_patient, date));
CREATE TABLE IF NOT EXISTS alertes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, id_patient TEXT, date TEXT, niveau INT,
  statut TEXT DEFAULT 'nouvelle', cree_le TEXT, retour TEXT, note TEXT, affectee_a INT, UNIQUE(id_patient, date));
CREATE TABLE IF NOT EXISTS evenements(
  id_patient TEXT, date TEXT, type TEXT, PRIMARY KEY(id_patient, date, type));
CREATE TABLE IF NOT EXISTS comptes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT NOT NULL,
  identifiant TEXT NOT NULL UNIQUE, sel TEXT NOT NULL, mdp_hash TEXT NOT NULL, prenom TEXT, nom TEXT,
  id_patient TEXT, cree_le TEXT, actif INT DEFAULT 1, echecs INT DEFAULT 0, verrou_jusqua TEXT, doit_changer INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS consentements(
  id_compte INT, finalite TEXT, accorde INT, date TEXT, version_texte TEXT);
CREATE TABLE IF NOT EXISTS remarques(
  id_patient TEXT, date TEXT, texte TEXT, PRIMARY KEY(id_patient, date));
CREATE TABLE IF NOT EXISTS journal_acces(
  id INTEGER PRIMARY KEY AUTOINCREMENT, quand TEXT, id_compte INT, action TEXT, cible TEXT);
CREATE TABLE IF NOT EXISTS consultations(
  id INTEGER PRIMARY KEY AUTOINCREMENT, id_patient TEXT, id_soignant INT, date TEXT, motif TEXT,
  compte_rendu TEXT, statut TEXT DEFAULT 'realisee', cree_le TEXT);
CREATE TABLE IF NOT EXISTS notes_pro(
  id INTEGER PRIMARY KEY AUTOINCREMENT, id_patient TEXT, id_soignant INT, date TEXT, texte TEXT);
CREATE TABLE IF NOT EXISTS autorisations(
  id_soignant INT, id_patient TEXT, PRIMARY KEY(id_soignant, id_patient));
"""
STATIQUES_DB = ["age", "metastase", "chimio", "antecedent_urgences", "antecedent_hospitalisation",
                "n_comorbidites", "ecog_etat_general", "ligne_traitement", "duree_maladie_ans",
                "duree_cycle_jours", "nb_cycles_avant_suivi", "date_derniere_dose", "date_debut_suivi"]


def _hash(id_patient: str, code: str) -> str:
    return hashlib.sha256(f"oncolien:{id_patient}:{code}".encode()).hexdigest()


def _iso(d) -> str:
    return d.isoformat() if hasattr(d, "isoformat") else str(d)


class Ligne(dict):
    """Ligne de résultat : accessible par nom (r["id"]) comme par position (r[0]), comme sqlite3.Row."""
    def __getitem__(self, k):
        return list(self.values())[k] if isinstance(k, int) else super().__getitem__(k)


def _param(v):
    """Valeurs numpy -> Python ; NaN -> NULL ; dates -> texte ISO (les deux moteurs reçoivent les mêmes valeurs)."""
    if isinstance(v, np.generic):
        v = v.item()
    if isinstance(v, float) and v != v:
        return None
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return v


class _Cur:
    def __init__(self, cur, pg):
        self._cur, self._pg = cur, pg

    def _ligne(self, r):
        return r if r is None else (Ligne(r) if self._pg else r)

    @property
    def rowcount(self):
        return self._cur.rowcount

    def fetchone(self):
        return self._ligne(self._cur.fetchone())

    def fetchall(self):
        return [self._ligne(r) for r in self._cur.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())


class _Conn:
    """Enveloppe commune : `?` -> `%s` pour PostgreSQL, paramètres normalisés, lecture en DataFrame."""
    def __init__(self, con, pg):
        self.con, self.pg = con, pg

    def _sql(self, sql):
        return sql.replace("%", "%%").replace("?", "%s") if self.pg else sql

    def execute(self, sql, params=()):
        params = [_param(p) for p in params]
        if self.pg:
            cur = self.con.cursor()
            cur.execute(self._sql(sql), params)
            return _Cur(cur, True)
        return _Cur(self.con.execute(sql, params), False)

    def executemany(self, sql, lignes):
        lignes = [[_param(p) for p in l] for l in lignes]
        if self.pg:
            self.con.cursor().executemany(self._sql(sql), lignes)
        else:
            self.con.executemany(sql, lignes)

    def inserer(self, sql, params=()) -> int:
        """INSERT dans une table à identifiant auto-incrémenté ; retourne l'identifiant créé."""
        if self.pg:
            return self.execute(sql + " RETURNING id", params).fetchone()[0]
        return self.con.execute(sql, [_param(p) for p in params]).lastrowid

    def df(self, sql, params=()) -> pd.DataFrame:
        cur = self.execute(sql, params)
        cols = [d[0] if not self.pg else d.name for d in cur._cur.description]
        return pd.DataFrame([list(r.values()) if self.pg else tuple(r) for r in cur.fetchall()], columns=cols)


class DB:
    def __init__(self, chemin):
        self.chemin = str(chemin)
        self.pg = self.chemin.startswith(("postgresql://", "postgres://"))
        self._pool = None
        if self.pg:
            from psycopg.rows import dict_row                      # noqa: F401  (vérifie la présence du pilote)
            from psycopg_pool import ConnectionPool
            self._pool = ConnectionPool(self.chemin, min_size=1, max_size=10, open=True,
                                        kwargs={"row_factory": dict_row, "autocommit": False})
            with self._c() as c:
                for instr in self._schema_pg().split(";"):
                    if instr.strip():
                        c.execute(instr)
                c.execute("ALTER TABLE comptes ADD COLUMN IF NOT EXISTS doit_changer INT DEFAULT 0")
        else:
            with self._c() as c:
                c.con.executescript(SCHEMA)
                self._migrer(c.con)

    @staticmethod
    def _schema_pg() -> str:
        return SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY").replace(" REAL", " DOUBLE PRECISION")

    @staticmethod
    def _migrer(c):
        """Bases SQLite créées avant l'espace administrateur : rôle 'admin' autorisé, alertes affectables."""
        sql = (c.execute("SELECT sql FROM sqlite_master WHERE name='comptes'").fetchone() or [""])[0] or ""
        if "CHECK(role IN" in sql:
            c.executescript("""ALTER TABLE comptes RENAME TO comptes_ancienne;
                CREATE TABLE comptes(id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT NOT NULL,
                  identifiant TEXT NOT NULL UNIQUE, sel TEXT NOT NULL, mdp_hash TEXT NOT NULL, prenom TEXT, nom TEXT,
                  id_patient TEXT, cree_le TEXT, actif INT DEFAULT 1, echecs INT DEFAULT 0, verrou_jusqua TEXT);
                INSERT INTO comptes SELECT id, role, identifiant, sel, mdp_hash, prenom, nom, id_patient, cree_le,
                  actif, echecs, verrou_jusqua FROM comptes_ancienne;
                DROP TABLE comptes_ancienne;""")
        if "affectee_a" not in {r[1] for r in c.execute("PRAGMA table_info(alertes)")}:
            c.execute("ALTER TABLE alertes ADD COLUMN affectee_a INT")
        if "doit_changer" not in {r[1] for r in c.execute("PRAGMA table_info(comptes)")}:
            c.execute("ALTER TABLE comptes ADD COLUMN doit_changer INT DEFAULT 0")

    @contextmanager
    def _c(self):
        if self.pg:
            with self._pool.connection() as con:                   # validation (commit) en sortie, annulation sur erreur
                yield _Conn(con, True)
            return
        con = sqlite3.connect(self.chemin)
        con.row_factory = sqlite3.Row
        try:
            yield _Conn(con, False)
            con.commit()
        finally:
            con.close()

    # ---- patients -------------------------------------------------------
    def ajouter_patient(self, id_patient: str, code: str, profil: dict):
        vals = {k: profil.get(k) for k in STATIQUES_DB}
        for k in ("date_derniere_dose", "date_debut_suivi"):
            if vals[k] is not None:
                vals[k] = _iso(vals[k])
        with self._c() as c:
            cols = ["code_hash", *STATIQUES_DB]
            c.execute(f"INSERT INTO patients(id_patient, {','.join(cols)}) VALUES(?,?,{','.join('?' * len(STATIQUES_DB))}) "
                      f"ON CONFLICT(id_patient) DO UPDATE SET {','.join(k + '=excluded.' + k for k in cols)}",
                      [id_patient, _hash(id_patient, code)] + [vals[k] for k in STATIQUES_DB])

    def verifier_code(self, id_patient: str, code: str) -> bool:
        with self._c() as c:
            r = c.execute("SELECT code_hash FROM patients WHERE id_patient=?", (id_patient,)).fetchone()
        return bool(r) and r["code_hash"] == _hash(id_patient, code)

    def patient(self, id_patient: str) -> dict | None:
        with self._c() as c:
            r = c.execute("SELECT * FROM patients WHERE id_patient=?", (id_patient,)).fetchone()
        return dict(r) if r else None

    def ids_patients(self) -> list[str]:
        with self._c() as c:
            return [r[0] for r in c.execute("SELECT id_patient FROM patients ORDER BY id_patient")]

    # ---- fiches ---------------------------------------------------------
    def enregistrer_fiche(self, id_patient: str, jour, fiche: dict):
        propre = {k: (None if (isinstance(v, float) and np.isnan(v)) else v) for k, v in fiche.items()}
        with self._c() as c:
            c.execute("INSERT INTO fiches VALUES(?,?,?) ON CONFLICT(id_patient,date) DO UPDATE SET donnees=excluded.donnees", (id_patient, _iso(jour), json.dumps(propre)))

    def fiche(self, id_patient: str, jour) -> dict | None:
        with self._c() as c:
            r = c.execute("SELECT donnees FROM fiches WHERE id_patient=? AND date=?",
                          (id_patient, _iso(jour))).fetchone()
        return json.loads(r[0]) if r else None

    def historique(self, id_patient: str, jusqu_a, n: int = 14) -> pd.DataFrame:
        """Une ligne par jour calendaire (jour sans fiche : questionnaire_rempli=0), du plus ancien au jour courant."""
        p = self.patient(id_patient)
        fin = date.fromisoformat(_iso(jusqu_a))
        debut = fin - timedelta(days=n - 1)
        if p and p["date_debut_suivi"]:
            debut = max(debut, date.fromisoformat(p["date_debut_suivi"]))
        with self._c() as c:
            rows = {r["date"]: json.loads(r["donnees"]) for r in c.execute(
                "SELECT date, donnees FROM fiches WHERE id_patient=? AND date>=? AND date<=?",
                (id_patient, _iso(debut), _iso(fin)))}
        lignes = []
        d = debut
        while d <= fin:
            f = rows.get(_iso(d))
            ligne = {"date": pd.Timestamp(d), "questionnaire_rempli": int(f is not None)}
            ligne.update({k: (np.nan if v is None else v) for k, v in (f or {}).items()})
            if p:
                for k in ("age", "metastase", "chimio", "antecedent_urgences", "antecedent_hospitalisation",
                          "n_comorbidites", "ecog_etat_general", "ligne_traitement", "duree_maladie_ans",
                          "duree_cycle_jours"):
                    ligne[k] = p[k]
                if p["chimio"] and p["date_derniere_dose"] and p["duree_cycle_jours"]:
                    delta = (d - date.fromisoformat(p["date_derniere_dose"])).days
                    duree = int(p["duree_cycle_jours"])
                    ligne["jour_dans_cycle"] = delta % duree + 1
                    ligne["nb_cycles_recus"] = (p["nb_cycles_avant_suivi"] or 0) + delta // duree
                else:
                    ligne["jour_dans_cycle"] = np.nan
                    ligne["nb_cycles_recus"] = np.nan
            lignes.append(ligne)
            d += timedelta(days=1)
        df = pd.DataFrame(lignes)
        for col in ("temperature_c", "traitement_pris"):
            if col not in df:
                df[col] = np.nan
        return df

    def silencieux(self, jour) -> list[str]:
        """Patients suivis sans fiche pour ce jour."""
        with self._c() as c:
            tous = [r[0] for r in c.execute(
                "SELECT id_patient FROM patients WHERE date_debut_suivi IS NULL OR date_debut_suivi<=?", (_iso(jour),))]
            ont = {r[0] for r in c.execute("SELECT id_patient FROM fiches WHERE date=?", (_iso(jour),))}
        return [p for p in tous if p not in ont]

    # ---- decisions / alertes -------------------------------------------
    def enregistrer_decision(self, id_patient, jour, d: dict):
        with self._c() as c:
            c.execute("INSERT INTO decisions VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id_patient,date) DO UPDATE SET "
                      "grade_regles=excluded.grade_regles, niveau_final=excluded.niveau_final, risque_ml=excluded.risque_ml, "
                      "alerte_ml=excluded.alerte_ml, mode_ombre=excluded.mode_ombre, version_seuils=excluded.version_seuils, "
                      "version_modele=excluded.version_modele, raisons=excluded.raisons",
                      (id_patient, _iso(jour), d["grade_regles"], d["niveau_final"], d["risque_ml"],
                       int(d["alerte_ml"]), int(d["mode_ombre"]), d["version_seuils"], d["version_modele"],
                       json.dumps(d["raisons"], ensure_ascii=False)))

    def decisions(self) -> pd.DataFrame:
        with self._c() as c:
            return c.df("SELECT * FROM decisions ORDER BY id_patient, date")

    def creer_alerte(self, id_patient, jour, niveau: int, rouvrir: bool = False):
        with self._c() as c:
            c.execute("INSERT INTO alertes(id_patient,date,niveau,cree_le) VALUES(?,?,?,?) "
                      "ON CONFLICT(id_patient,date) DO UPDATE SET niveau=excluded.niveau",
                      (id_patient, _iso(jour), niveau, datetime.now().isoformat(timespec="seconds")))
            if rouvrir:      # la situation s'aggrave : l'alerte revient dans les alertes actives
                c.execute("UPDATE alertes SET statut='nouvelle', retour=NULL WHERE id_patient=? AND date=?",
                          (id_patient, _iso(jour)))

    def niveau_du_jour(self, id_patient, jour) -> int | None:
        with self._c() as c:
            r = c.execute("SELECT niveau_final FROM decisions WHERE id_patient=? AND date=?",
                          (id_patient, _iso(jour))).fetchone()
        return None if r is None else int(r[0])

    def consentement_modele(self, id_patient) -> bool | None:
        """Dernier choix pour le calcul de risque ; None si la patiente n'a pas de compte (rejeu, tests)."""
        with self._c() as c:
            r = c.execute("SELECT k.accorde FROM consentements k JOIN comptes c ON c.id=k.id_compte "
                          "WHERE c.id_patient=? AND k.finalite='modele' ORDER BY k.date DESC LIMIT 1", (id_patient,)).fetchone()
        return None if r is None else bool(r[0])

    def alertes(self, statut: str | None = None) -> pd.DataFrame:
        q = ("SELECT a.*, d.risque_ml, d.raisons FROM alertes a LEFT JOIN decisions d "
             "ON d.id_patient=a.id_patient AND d.date=a.date")
        args = ()
        if statut:
            q += " WHERE a.statut=?"
            args = (statut,)
        q += " ORDER BY a.niveau DESC, a.date ASC"
        with self._c() as c:
            return c.df(q, args)

    def retour_alerte(self, id_alerte: int, retour: str, note: str = ""):
        """retour : 'justifiee' ou 'fausse_alerte'."""
        assert retour in ("justifiee", "fausse_alerte")
        with self._c() as c:
            c.execute("UPDATE alertes SET statut='traitee', retour=?, note=? WHERE id=?", (retour, note, id_alerte))

    def maj_alerte(self, id_alerte: int, statut: str | None = None, affectee_a: int | None = None,
                   retour: str | None = None, note: str | None = None):
        """statut : nouvelle | en_cours | traitee | cloturee ; retour : justifiee | fausse_alerte."""
        assert statut in (None, "nouvelle", "en_cours", "traitee", "cloturee")
        assert retour in (None, "justifiee", "fausse_alerte")
        champs = {k: v for k, v in {"statut": statut, "affectee_a": affectee_a, "retour": retour, "note": note}.items()
                  if v is not None}
        if not champs:
            return
        with self._c() as c:
            c.execute(f"UPDATE alertes SET {','.join(k + '=?' for k in champs)} WHERE id=?", [*champs.values(), id_alerte])

    def alerte(self, id_alerte: int) -> dict | None:
        with self._c() as c:
            r = c.execute("SELECT * FROM alertes WHERE id=?", (id_alerte,)).fetchone()
        return dict(r) if r else None

    def declarer_evenement(self, id_patient, jour, type_: str):
        assert type_ in ("urgence", "hospitalisation")
        with self._c() as c:
            c.execute("INSERT INTO evenements VALUES(?,?,?) ON CONFLICT DO NOTHING", (id_patient, _iso(jour), type_))

    def evenements(self) -> pd.DataFrame:
        with self._c() as c:
            return c.df("SELECT * FROM evenements")

    # ---- comptes, consentements, remarques, journal ------------------------------------
    def ajouter_compte(self, role, identifiant, sel, mdp_hash, prenom, nom, id_patient=None) -> int:
        with self._c() as c:
            return c.inserer("INSERT INTO comptes(role,identifiant,sel,mdp_hash,prenom,nom,id_patient,cree_le) VALUES(?,?,?,?,?,?,?,?)",
                             (role, identifiant, sel, mdp_hash, prenom, nom, id_patient, datetime.now().isoformat(timespec="seconds")))

    def compte(self, identifiant: str) -> dict | None:
        with self._c() as c:
            r = c.execute("SELECT * FROM comptes WHERE identifiant=?", (identifiant,)).fetchone()
        return dict(r) if r else None

    def maj_compte(self, id_compte: int, **champs):
        autorises = {"sel", "mdp_hash", "echecs", "verrou_jusqua", "actif", "doit_changer"}
        assert set(champs) <= autorises, "champ de compte non modifiable"
        with self._c() as c:
            c.execute(f"UPDATE comptes SET {','.join(k + '=?' for k in champs)} WHERE id=?", [*champs.values(), id_compte])

    def comptes_patients(self) -> dict:
        """id_patient -> 'Prénom Nom' (les patients sans compte n'y figurent pas)."""
        with self._c() as c:
            return {r["id_patient"]: f"{r['prenom'] or ''} {r['nom'] or ''}".strip()
                    for r in c.execute("SELECT id_patient, prenom, nom FROM comptes WHERE role='patient' AND id_patient IS NOT NULL")}

    def reserver_id_patient(self) -> str:
        """Réserve un identifiant : la clé primaire empêche deux inscriptions d'obtenir le même dossier."""
        with self._c() as c:
            n = c.execute("SELECT COUNT(*) FROM patients WHERE id_patient LIKE 'PAT-%'").fetchone()[0]
        while True:
            n += 1
            pid = f"PAT-{n:03d}"
            with self._c() as c:
                if c.execute("INSERT INTO patients(id_patient) VALUES(?) ON CONFLICT DO NOTHING", (pid,)).rowcount == 1:
                    return pid

    def supprimer_patient_reserve(self, id_patient: str):
        with self._c() as c:
            c.execute("DELETE FROM patients WHERE id_patient=?", (id_patient,))

    def affecter_orphelines(self):
        """Toute patiente sans infirmier actif est confiée à celui qui a le moins de dossiers."""
        with self._c() as c:
            charge = {r[0]: 0 for r in c.execute("SELECT id FROM comptes WHERE role='soignant' AND actif=1")}
            if not charge:
                return
            suivies = set()
            for r in c.execute("SELECT id_soignant, id_patient FROM autorisations"):
                if r[0] in charge:
                    charge[r[0]] += 1
                    suivies.add(r[1])
            patientes = [r[0] for r in c.execute("SELECT id_patient FROM comptes WHERE role='patient' AND id_patient IS NOT NULL")]
            for pid in patientes:
                if pid not in suivies:
                    infirmier = min(charge, key=lambda i: (charge[i], i))
                    c.execute("INSERT INTO autorisations VALUES(?,?) ON CONFLICT DO NOTHING", (infirmier, pid))
                    charge[infirmier] += 1

    def ajouter_consentement(self, id_compte: int, finalite: str, accorde: bool, version_texte: str):
        with self._c() as c:
            c.execute("INSERT INTO consentements VALUES(?,?,?,?,?)",
                      (id_compte, finalite, int(accorde), datetime.now().isoformat(timespec="seconds"), version_texte))

    def consentements(self, id_compte: int) -> pd.DataFrame:
        with self._c() as c:
            return c.df("SELECT * FROM consentements WHERE id_compte=? ORDER BY date", (id_compte,))

    def ajouter_remarque(self, id_patient: str, jour, texte: str):
        with self._c() as c:
            c.execute("INSERT INTO remarques VALUES(?,?,?) ON CONFLICT(id_patient,date) DO UPDATE SET texte=excluded.texte", (id_patient, _iso(jour), texte))

    def remarques(self, id_patient: str) -> pd.DataFrame:
        with self._c() as c:
            return c.df("SELECT date, texte FROM remarques WHERE id_patient=? ORDER BY date DESC", (id_patient,))

    def journaliser(self, id_compte, action: str, cible: str = ""):
        with self._c() as c:
            c.execute("INSERT INTO journal_acces(quand,id_compte,action,cible) VALUES(?,?,?,?)",
                      (datetime.now().isoformat(timespec="seconds"), id_compte, action, cible))

    def journal(self, n: int = 200) -> pd.DataFrame:
        with self._c() as c:
            return c.df("SELECT * FROM journal_acces ORDER BY id DESC LIMIT ?", (n,))

    # ---- lectures utiles aux interfaces -------------------------------------------------
    def decisions_patient(self, id_patient: str) -> pd.DataFrame:
        with self._c() as c:
            return c.df("SELECT * FROM decisions WHERE id_patient=? ORDER BY date", (id_patient,))

    def fiches_patient(self, id_patient: str) -> pd.DataFrame:
        """Une ligne par fiche (date + valeurs saisies), de la plus ancienne à la plus récente."""
        with self._c() as c:
            lignes = c.execute("SELECT date, donnees FROM fiches WHERE id_patient=? ORDER BY date", (id_patient,)).fetchall()
        if not lignes:
            return pd.DataFrame(columns=["date"])
        df = pd.DataFrame([{"date": r["date"], **json.loads(r["donnees"])} for r in lignes])
        df["date"] = pd.to_datetime(df["date"])
        return df


    # ---- gestion des comptes (administrateur) ----------------------------------------
    def comptes(self, role: str | None = None) -> pd.DataFrame:
        q = "SELECT id, role, identifiant, prenom, nom, id_patient, cree_le, actif FROM comptes"
        args = ()
        if role:
            q += " WHERE role=?"
            args = (role,)
        with self._c() as c:
            return c.df(q + " ORDER BY id", args)

    def compte_par_id(self, id_compte: int) -> dict | None:
        with self._c() as c:
            r = c.execute("SELECT * FROM comptes WHERE id=?", (id_compte,)).fetchone()
        return dict(r) if r else None

    def maj_identite(self, id_compte: int, prenom: str, nom: str, role: str | None = None):
        assert role in (None, "patient", "soignant", "admin")
        with self._c() as c:
            c.execute("UPDATE comptes SET prenom=?, nom=?" + (", role=?" if role else "") + " WHERE id=?",
                      [prenom, nom] + ([role] if role else []) + [id_compte])

    # ---- autorisations : quels dossiers un soignant peut ouvrir -------------------------
    def autorisations(self, id_soignant: int) -> list[str]:
        with self._c() as c:
            return [r[0] for r in c.execute("SELECT id_patient FROM autorisations WHERE id_soignant=? ORDER BY id_patient",
                                             (id_soignant,))]

    def definir_autorisations(self, id_soignant: int, ids_patients: list[str]):
        with self._c() as c:
            c.execute("DELETE FROM autorisations WHERE id_soignant=?", (id_soignant,))
            c.executemany("INSERT INTO autorisations VALUES(?,?) ON CONFLICT DO NOTHING", [(id_soignant, p) for p in ids_patients])

    # ---- consultations et notes professionnelles ----------------------------------------
    def ajouter_consultation(self, id_patient: str, id_soignant: int, jour, motif: str, compte_rendu: str, statut: str):
        assert statut in ("planifiee", "realisee", "annulee")
        with self._c() as c:
            c.execute("INSERT INTO consultations(id_patient,id_soignant,date,motif,compte_rendu,statut,cree_le) "
                      "VALUES(?,?,?,?,?,?,?)", (id_patient, id_soignant, _iso(jour), motif, compte_rendu, statut,
                                                datetime.now().isoformat(timespec="seconds")))

    def consultations(self, id_patient: str | None = None) -> pd.DataFrame:
        q = ("SELECT k.*, c.prenom || ' ' || c.nom AS soignant FROM consultations k "
             "LEFT JOIN comptes c ON c.id = k.id_soignant")
        args = ()
        if id_patient:
            q += " WHERE k.id_patient=?"
            args = (id_patient,)
        with self._c() as c:
            return c.df(q + " ORDER BY k.date DESC, k.id DESC", args)

    def ajouter_note(self, id_patient: str, id_soignant: int, jour, texte: str):
        with self._c() as c:
            c.execute("INSERT INTO notes_pro(id_patient,id_soignant,date,texte) VALUES(?,?,?,?)",
                      (id_patient, id_soignant, _iso(jour), texte))

    def notes(self, id_patient: str) -> pd.DataFrame:
        with self._c() as c:
            return c.df("SELECT n.*, c.prenom || ' ' || c.nom AS auteur FROM notes_pro n "
                                     "LEFT JOIN comptes c ON c.id = n.id_soignant WHERE n.id_patient=? ORDER BY n.id DESC",
                                     (id_patient,))

    # ---- statistiques agrégées (sans donnée de santé individuelle) ---------------------------
    def fiches_par_jour(self, depuis) -> pd.DataFrame:
        with self._c() as c:
            return c.df("SELECT date, COUNT(*) AS fiches FROM fiches WHERE date>=? GROUP BY date ORDER BY date",
                                     (_iso(depuis),))

    def alertes_par_jour(self, depuis) -> pd.DataFrame:
        with self._c() as c:
            return c.df("SELECT date, COUNT(*) AS alertes FROM alertes WHERE date>=? GROUP BY date ORDER BY date",
                                     (_iso(depuis),))

    def activite_recente(self, n: int = 8) -> pd.DataFrame:
        actions = ("creation_compte", "creation_compte_soignant", "creation_compte_admin", "suivi_enregistre", "suivi_corrige",
                   "consultation_enregistree", "alerte_creee")
        with self._c() as c:
            return c.df(
                f"SELECT quand, action, cible FROM journal_acces WHERE action IN ({','.join('?' * len(actions))}) "
                "ORDER BY id DESC LIMIT ?", (*actions, n))
