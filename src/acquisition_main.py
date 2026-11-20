"""Programme d'acquisition autonome (exe : Extensometrie_acquisition.exe).

Lancé par l'interface, jamais directement. AUCUN import de Qt : dans un exe
PyInstaller, le hook de PySide6 charge Qt dans tout processus issu de l'exe
qui contient PySide6 ; l'acquisition est donc compilée à part, sans Qt.

    acquisition_main.py --banc torsion_1.x [--simulation]
Messages vers stdout (trames, voir protocole.py) ; fermer stdin l'arrête.
"""

import sys

from acquisition import main

if __name__ == "__main__":
    sys.exit(main())
