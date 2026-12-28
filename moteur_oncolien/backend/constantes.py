"""Constantes partagées par l'interface et le serveur (aucune dépendance lourde)."""

# Messages montrés à la patiente selon le niveau du moteur (0, 1, 2 = Grade 1, 2, 3)
MESSAGES = {0: "Votre fiche est bien reçue. Continuez votre traitement, bonne journée.",
            1: "Certains signes méritent attention : l'infirmière va vous rappeler.",
            2: "Appelez l'infirmière tout de suite ou rendez-vous aux urgences."}

# Consentements (textes provisoires, à faire valider par le DPO)
FINALITES = {
    "traitement": "J'accepte que mes données de santé (fiche quotidienne) soient enregistrées et consultées par l'équipe de soins pour mon suivi.",
    "modele": "J'accepte que mes données soient utilisées pour calculer un risque d'aggravation à 7 jours, indicatif et réservé à l'équipe de soins (facultatif).",
}

# Assistant
AVERTISSEMENT = ("Assistant de démonstration : il donne des informations générales à partir des règles de suivi. "
                 "Il ne remplace pas l'avis de votre équipe soignante.")
RAPPEL = "Je ne remplace pas un professionnel de santé et je ne pose ni diagnostic ni prescription."
SUGGESTIONS = ["Comment remplir ma fiche ?", "Que veut dire mon grade du jour ?", "Quand dois-je m'inquiéter pour ma température ?",
               "Que faire si j'ai des nausées ?", "Que se passe-t-il si j'oublie mon traitement ?"]

# Rôles, alertes, journal
ROLES = {"patient": "Patiente", "soignant": "Infirmier", "admin": "Administrateur"}
STATUTS_ALERTE = {"nouvelle": "Nouvelle", "en_cours": "En cours", "traitee": "Traitée", "cloturee": "Clôturée"}
ACTIONS = {"connexion": "Connexion", "connexion_echec": "Échec de connexion", "creation_compte": "Inscription d'une patiente",
           "creation_compte_soignant": "Création d'un compte infirmier", "creation_compte_admin": "Création d'un compte administrateur",
           "suivi_enregistre": "Suivi quotidien enregistré", "suivi_corrige": "Suivi quotidien corrigé",
           "consultation_dossier": "Consultation d'un dossier", "consultation_enregistree": "Consultation enregistrée",
           "alerte_creee": "Alerte déclenchée", "alerte_maj": "Alerte mise à jour", "note_ajoutee": "Note professionnelle ajoutée",
           "evenement_urgence": "Passage aux urgences déclaré", "evenement_hospitalisation": "Hospitalisation déclarée",
           "changement_mdp": "Changement de mot de passe", "reinitialisation_mdp": "Réinitialisation de mot de passe",
           "compte_modifie": "Compte modifié", "compte_active": "Compte réactivé", "compte_desactive": "Compte désactivé",
           "autorisations_modifiees": "Autorisations de dossiers modifiées", "profil_modifie": "Profil modifié"}
