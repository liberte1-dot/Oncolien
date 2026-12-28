"""Création d'un compte soignant par l'administrateur (les soignants ne s'inscrivent pas eux-mêmes).
Usage : python creer_soignant.py <e-mail ou téléphone> <prénom> <nom>   (le mot de passe est demandé à l'écran)
        python creer_soignant.py --reinit <identifiant>               (réinitialise un mot de passe)"""
import getpass
import sys

import auth
import config
from db import DB


def main(argv):
    db = DB(config.DB_PATH)
    try:
        if len(argv) == 3 and argv[1] == "--reinit":
            auth.reinitialiser_mdp(db, argv[2], getpass.getpass("Nouveau mot de passe : "))
            print("Mot de passe réinitialisé.")
        elif len(argv) == 4:
            mdp = getpass.getpass("Mot de passe : ")
            if mdp != getpass.getpass("Confirmer : "):
                sys.exit("Les deux mots de passe diffèrent.")
            auth.creer_compte_soignant(db, argv[1], mdp, argv[2], argv[3])
            print("Compte soignant créé.")
        else:
            sys.exit(__doc__)
    except auth.ErreurAuth as e:
        sys.exit(f"Erreur : {e}")


if __name__ == "__main__":
    main(sys.argv)
