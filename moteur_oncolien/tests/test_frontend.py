"""Parcours de l'interface (AppTest) pour les trois rôles, contre un VRAI serveur API (uvicorn) lancé en sous-processus."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

RACINE = Path(__file__).resolve().parent.parent

SCRIPT = r'''
import sys
sys.path.insert(0, r"%(racine)s")
import auth
from service import creer_service
from streamlit.testing.v1 import AppTest
S = creer_service()
P = {"age": 50.0, "metastase": 0.0, "chimio": 0.0, "antecedent_urgences": 0.0, "antecedent_hospitalisation": 0.0}
from datetime import date
P["date_debut_suivi"] = date.today()
auth.creer_compte_patient(S.db, "p@t.fr", "Motdepasse1", "Marie", "Test", P, {"traitement": True, "modele": False})
auth.creer_compte_soignant(S.db, "i@t.fr", "Motdepasse1", "Ines", "Inf")
auth.creer_compte_admin(S.db, "a@t.fr", "Motdepasse1", "Ad", "Min")
PAGES = {"p@t.fr": ["accueil", "suivi", "evolution", "assistant", "profil"],
         "i@t.fr": ["tableau", "patientes", "alertes", "consultations", "grades", "statistiques", "profil"],
         "a@t.fr": ["tableau", "utilisateurs", "parametres", "statistiques", "journal", "profil"]}
DOSSIER = {"p@t.fr": "patiente", "i@t.fr": "infirmier", "a@t.fr": "admin"}
for ident, pages in PAGES.items():
    at = AppTest.from_file(r"%(racine)s/frontend/app.py", default_timeout=90).run()
    assert not at.exception, at.exception
    assert not [b for b in at.button if "Soignant" in b.label or "Patiente" == b.label], "pas de choix de rôle côté client"
    at.text_input[0].set_value(ident); at.text_input[1].set_value("Motdepasse1")
    [b for b in at.button if b.label == "Se connecter"][0].click(); at.run()
    assert not at.exception and not at.error, (ident, at.exception, [e.value for e in at.error])
    for p in pages:
        at.switch_page(f"pages/{DOSSIER[ident]}/{p}.py").run()
        assert not at.exception, (ident, p, [x.value for x in at.exception])
# mauvais mot de passe : message générique
at = AppTest.from_file(r"%(racine)s/frontend/app.py", default_timeout=90).run()
at.text_input[0].set_value("p@t.fr"); at.text_input[1].set_value("faux")
[b for b in at.button if b.label == "Se connecter"][0].click(); at.run()
assert at.error, "une erreur doit s'afficher"
# la patiente remplit son suivi
at = AppTest.from_file(r"%(racine)s/frontend/app.py", default_timeout=90).run()
at.text_input[0].set_value("p@t.fr"); at.text_input[1].set_value("Motdepasse1")
[b for b in at.button if b.label == "Se connecter"][0].click(); at.run()
at.switch_page("pages/patiente/suivi.py").run()
for n in at.number_input:
    n.set_value(8 if n.label not in ("Température (°C)",) else 36.8)
[r for r in at.radio if r.label.startswith("Traitement")][0].set_value("Oui")
[b for b in at.button if b.label == "Valider mon suivi"][0].click(); at.run()
assert not at.exception and not at.error, [e.value for e in at.error]
assert any("enregistré" in s.value for s in at.success)
print("OK")
'''


def _port_libre():
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        return so.getsockname()[1]


def test_parcours_trois_roles(base):
    port = _port_libre()
    env = {**os.environ, "ONCOLIEN_DATABASE_URL" if base.startswith("postgresql") else "ONCOLIEN_DB": base,
           "ONCOLIEN_SECRET_JWT": "secret-de-test-" + "x" * 40, "ONCOLIEN_API_URL": f"http://127.0.0.1:{port}"}
    if not base.startswith("postgresql"):
        env.pop("ONCOLIEN_DATABASE_URL", None)
    api = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app", "--port", str(port), "--log-level", "warning"],
                           cwd=RACINE, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        for _ in range(80):
            try:
                if httpx.get(f"http://127.0.0.1:{port}/api/v1/auth/sante", timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.25)
        else:
            raise AssertionError("l'API ne démarre pas : " + (api.stdout.read() if api.poll() is not None else ""))
        r = subprocess.run([sys.executable, "-c", SCRIPT % {"racine": str(RACINE)}], env=env, capture_output=True, text=True, timeout=300)
        assert r.returncode == 0 and "OK" in r.stdout, r.stdout[-1500:] + r.stderr[-2500:]
    finally:
        api.terminate()
        api.wait(timeout=10)
