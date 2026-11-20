"""Point d'entrée de l'application Extensométrie (exe : Extensometrie.exe).

L'acquisition est un programme séparé, sans Qt (acquisition_main.py,
compilé en Extensometrie_acquisition.exe et embarqué dans cet exe).

Lancement : python src/main.py [--simulation]
"""

import sys

if __name__ == "__main__":
    from gui import main
    sys.exit(main())
