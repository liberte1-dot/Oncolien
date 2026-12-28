# OncoLien - moteur et interface (prototype)

Interface Streamlit conforme au cahier des charges v1.0 et à la maquette : une connexion commune, trois espaces
(Administrateur, Infirmier, Patiente), un moteur de règles (provisoire, en attendant le système expert) et le modèle ML ARX
(mode ombre par défaut), l'assistant médical étant un module provisoire à réponses prédéfinies (en attendant le NLP).

```
Navigateur --> Streamlit (frontend/)  --HTTP + jeton-->  FastAPI (backend/)  -->  PostgreSQL (SQLite en secours)
                                                              |-- moteur de règles (provisoire) + modèle ML ARX (mode ombre)
frontend/app.py             entrée de l'interface : navigation selon le rôle (aucun choix de rôle côté client)
frontend/pages/             authentification.py, patiente/, infirmier/, admin/
frontend/components/        cartes, grades, graphiques, icônes SVG, illustrations
frontend/gateway.py         CLIENT HTTP de l'API : seule porte de l'interface vers les données (aucun accès base/modèle)
frontend/assets/photos/     déposer connexion.png ou avatar_<id>.jpg pour remplacer les illustrations par des photos
backend/main.py             API FastAPI : routes /api/v1/{auth,moi,patiente,soignant,admin}, jetons, erreurs sans détail interne
backend/services.py         logique métier et DROITS (le rôle est relu en base à chaque requête ; dossiers autorisés ; journal)
backend/securite.py         jetons JWT à expiration glissante (patiente 30 min, professionnels 20 min, 12 h au plus)
backend/codec.py            transport JSON des tableaux de données, dates, clés entières
db.py                       base PostgreSQL ou SQLite (même schéma, mêmes méthodes) ; auth.py mots de passe (scrypt + sel), verrouillage
service.py / moteur.py / regles.py / predicteur.py / assistant.py / classement.py
```

## Lancer (développement)
```
pip install -r requirements.txt
# 1) PostgreSQL : créer l'utilisateur et la base, puis renseigner ONCOLIEN_DATABASE_URL (voir .env.example)
#    sudo -u postgres psql -c "CREATE USER oncolien WITH PASSWORD '...';" -c "CREATE DATABASE oncolien OWNER oncolien;"
export ONCOLIEN_DATABASE_URL=postgresql://oncolien:...@localhost:5432/oncolien
export ONCOLIEN_SECRET_JWT="$(python -c 'import secrets;print(secrets.token_urlsafe(48))')"
# 2) Données de démonstration (OPTIONNEL : 12 patientes FICTIVES, données simulées)
python seed_demo.py <OncoLien_dataset_complet_simule.xlsx>
# 3) API puis interface (deux terminaux, mêmes variables d'environnement)
uvicorn backend.main:app --port 8000
streamlit run frontend/app.py
# Tests : SQLite seul ; avec PostgreSQL (schéma temporaire par test) :
python -m pytest tests -q
ONCOLIEN_TEST_PG_URL=postgresql://oncolien:...@localhost:5432/oncolien python -m pytest tests -q     # 135 tests
```
Sans `ONCOLIEN_DATABASE_URL`, l'API utilise SQLite (`ONCOLIEN_DB`) : pratique pour essayer, pas pour la production.
Comptes de démo (après seed_demo.py) : patient01@demo.local … patient12@demo.local, infirmier dr.martin@demo.local,
administrateur admin@demo.local ; mot de passe `Demo2026ok`. À ne JAMAIS utiliser en production.
Création de comptes réels : `python creer_soignant.py <identifiant> <prenom> <nom>` ; le premier administrateur se crée avec `auth.creer_compte_admin`.
`train_demo.py` ÉCRASE modele/ par un modèle de démonstration : ne pas le lancer pour garder le modèle v2.
Variables : voir `.env.example` (ONCOLIEN_DATABASE_URL, ONCOLIEN_SECRET_JWT, ONCOLIEN_API_URL, ONCOLIEN_RISQUE_PATIENTE, ONCOLIEN_MODE_OMBRE, ONCOLIEN_DOCS, ONCOLIEN_REGLES, ONCOLIEN_MODELE).
`ONCOLIEN_RISQUE_PATIENTE` : 0 par défaut ; à 1 (API et interface), la patiente voit « au-dessus / sous le seuil de vigilance », sans pourcentage.

## Sécurité : ce qui est en place et ce qui reste à faire
En place : mots de passe scrypt + sel, verrouillage après 5 échecs ; jetons signés, rôle jamais fourni par le client (relu en base),
compte désactivé refusé immédiatement ; accès aux dossiers limité aux patientes autorisées ; requêtes SQL paramétrées ; journal d'accès ;
erreurs internes sans détail vers le client ; en-têtes `Cache-Control: no-store` ; documentation de l'API désactivée par défaut ;
aucun secret dans le code (variables d'environnement).
À faire avant tout usage réel : HTTPS (reverse proxy devant l'API et l'interface ; l'API ne doit pas être exposée en clair),
secret JWT et mot de passe PostgreSQL gérés par un coffre, sauvegardes chiffrées de la base, limitation de débit sur la connexion
(le verrouillage par compte existe ; pas de limitation par adresse IP), hébergement conforme aux données de santé, audit de sécurité.
Le jeton de session reste dans la mémoire du serveur Streamlit : il n'est pas envoyé au navigateur.

## Choix à connaître
- Grades affichés « Grade 1/2/3 » = niveaux 0/1/2 du moteur ; mot et icône accompagnent toujours la couleur.
- Un faible risque du modèle n'annule jamais un signe clinique ; le modèle peut seulement faire passer de Grade 1 à Grade 2 (hors mode ombre).
- Le risque en pourcentage n'est montré qu'aux infirmiers, comme indication (version du modèle, date de calcul, période prédite, observé distingué du prédit).
- Formulaire patiente : échelles validées (intensités 2 à 10 à cocher, capacités 1 à 10, température 30-43) et non le curseur 1-5 de la maquette.
- Docker/déploiement : non fournis ni testés.
- Mot de passe oublié : procédure par l'administrateur. Pas d'export/suppression de données patientes ni de durée de conservation : à définir.
- Textes de consentement, RGPD et hébergement de données de santé : à faire valider par le DPO / un juriste.
- Données de démonstration : fictives, issues du jeu simulé.

## Dépannage
- « Le service OncoLien est momentanément injoignable » : l'API ne tourne pas ou n'est pas à l'adresse `ONCOLIEN_API_URL`.
  Lancer `uvicorn backend.main:app --port 8000` (terminal séparé) et vérifier `http://127.0.0.1:8000/api/v1/auth/sante` -> `{"etat":"ok"}`.
- « Identifiant ou mot de passe incorrect » avec une base neuve : aucun compte n'existe encore (seed_demo.py, ou inscription d'une patiente,
  ou `auth.creer_compte_admin` pour le premier administrateur).
- L'interface et l'API doivent partager les mêmes variables d'environnement (ONCOLIEN_RISQUE_PATIENTE notamment).
- Streamlit 1.50 ou plus est requis.
