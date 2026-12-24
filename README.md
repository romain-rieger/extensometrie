# Extensométrie – acquisition des bancs de flexion et de torsion (TP MSStc2)

Une seule application, `Extensometrie.exe`, remplace les quatre exécutables `Flexion_SN645726.exe`, `Flexion_SN645730.exe`, `Torsion_1.x.exe` et `Torsion_2.x.exe`. L'étudiant choisit son banc dans une liste ; l'interface s'adapte (afficheurs des jauges, et de la force pour la flexion). Afficheurs numériques seulement, mise à zéro, quitter, aucun enregistrement.

| Banc dans la liste | Matériel | Afficheurs | Repère sur le banc |
|---|---|---|---|
| Flexion – capteur de force S/N 645726 | châssis cDAQ + 2 × NI-9219 | J1–J5 + force | S/N sur l'étiquette de la cellule de force |
| Flexion – capteur de force S/N 645730 | idem | idem | idem |
| Torsion 1.x (bancs 1.1 et 1.2) | cDAQ-9170 + NI-9235 | 2 rosettes (J4–J6 en haut, J1–J3 en bas) | numéro du banc |
| Torsion 2.x (bancs 2.1 et 2.2) | idem | idem | idem |

## Interface utilisateur

La fenêtre affiche le nom du banc, la liste de choix du banc, les afficheurs (déformations en µdef, et force en N pour la flexion), les boutons « Mise à zéro » et « Quitter », puis une ligne d'état et une ligne d'information sur le matériel (excitation, cadence, S/N ou facteurs de jauge).

Captures réalisées en mode simulation (étiquette « SIMULATION ») : les valeurs affichées sont simulées.

![Interface Extensometrie, banc de flexion](docs/figures/interface_flexion.png)

*Banc de flexion, capteur de force S/N 645726 : jauges J1 (supérieure) et J2 (inférieure), rosette J3 (gauche), J4 (centrale), J5 (droite), force appliquée.*

![Interface Extensometrie, banc de torsion](docs/figures/interface_torsion.png)

*Banc de torsion 1.x : rosette supérieure (J4–J6) et rosette inférieure (J1–J3), trois grilles chacune.*

## Utilisation en salle

1. Lancer `Extensometrie.exe`. Aucun banc n'est sélectionné : rien n'est acquis tant que l'étudiant n'a pas choisi.
2. Choisir le banc dans la liste, **banc à vide** : la mise à zéro initiale dure 5 s en flexion et 2 s en torsion.
3. Charger et relever les valeurs. Le bouton « Mise à zéro » refait la tare à tout moment. Échap ou « Quitter » ferment l'application.

Choix du banc et erreurs :
- **Mauvais type de banc** (flexion choisie sur un poste de torsion, ou l'inverse) : les modules NI ne correspondent pas. Les afficheurs restent à « --- » et la barre d'état l'indique, par exemple « Le matériel branché correspond à un banc de torsion : choisir le bon banc dans la liste ». L'application retente toutes les 3 s.
- **Mauvais banc dans la bonne famille** (S/N 645726 au lieu de 645730, ou 1.x au lieu de 2.x) : le logiciel ne peut pas le détecter. Le banc choisi est affiché en titre, dans la liste et sur la ligne d'information (S/N et mV/V, ou facteurs de jauge).
- Châssis débranché en cours de séance : reconnexion automatique toutes les 3 s, et le zéro est conservé.
- Changer de banc dans la liste relance l'acquisition et refait la mise à zéro.

Le poste n'est lié à aucun banc : le même exe sert sur tous les PC, et les PC peuvent être échangés entre deux séries de TP.

## Windows : compiler l'exe et le déployer

Le même script **`build_windows.bat`** sert dans Instab et dans Extensometrie ; seules ses 4 premières lignes diffèrent. (Il s'appelait `build_exe.bat` jusqu'au 11/12/2026, et `run_simulation_mac.command` s'appelait `lancer_mac.command`.)

1. Sur un PC Windows **connecté à internet** : télécharger l'archive du dépôt (https://github.com/romain-rieger/extensometrie : bouton « Code », puis « Download ZIP »), la décompresser, puis double-cliquer sur `build_windows.bat`.
2. **Au premier lancement**, le script installe Python 3.12 et les bibliothèques **dans le dossier** (sous-dossiers `outils\` et `.venv\`), sans rien toucher d'autre sur le PC. Cela prend quelques minutes, et il n'est pas nécessaire d'installer Python au préalable.
3. Choisir **3** dans le menu. Les tests automatiques passent d'abord ; si l'un échoue, la compilation est annulée. Le script produit ensuite `dist\Extensometrie.exe`.
4. Copier `dist\Extensometrie.exe` sur les postes des bancs. Sur ces postes, Python et internet sont inutiles ; seul le **driver NI-DAQmx** est requis.

| Option | Rôle |
|---|---|
| 1 | Lancer l'application sans compiler (version enseignant) |
| 2 | Lancer en simulation, sans matériel |
| 3 | Compiler l'exe en fichier unique : `dist\Extensometrie.exe` |
| 4 | Compiler l'exe en dossier `dist\Extensometrie\`, si l'antivirus supprime l'exe de l'option 3 |
| 5 | Tests automatiques |
| 6 | Afficher les modules NI vus par ce PC |
| 7 | Réinstaller Python et les bibliothèques |

L'exe est compilé en deux étapes : `Extensometrie_acquisition`, l'acquisition NI-DAQmx **sans Qt**, est embarqué dans `Extensometrie.exe`. Un seul fichier est donc livré. Voir « Architecture » pour la raison.

## Sur Mac : simulation et tests

- `bash run_simulation_mac.command` : lance l'application en simulation (NI-DAQmx n'existe pas sous macOS). Le premier lancement crée `.venv_mac`, qui n'installe que ce qui manque.
- `bash run_simulation_mac.command --tests` : lance les tests automatiques.

L'exe accepte `--simulation` (sans matériel) et `--banc <clé>` (banc présélectionné, pour les essais), par exemple `Extensometrie.exe --banc torsion_2.x`. Clés possibles : `flexion_645726`, `flexion_645730`, `torsion_1.x`, `torsion_2.x`.

## Modifier ou ajouter un banc

Tout est dans **`src/bancs.py`** : facteurs de jauge, S/N et étalonnage des cellules de force, voies, disposition des cartes, cadence, durées de moyenne et de tare. Pour un nouveau banc, il suffit d'ajouter une entrée dans `BANCS` : la liste et l'interface s'adaptent. Il faut ensuite relancer les tests (option 5) et recompiler (option 3).

| Réglage | Flexion | Torsion |
|---|---|---|
| Cadence | 2 éch/s, mode *High resolution* du NI-9219 | 1000 éch/s demandés (NI-9235, arrondi par DAQmx) |
| Moyenne glissante affichée | 3 s | 1 s (rejet du 50 Hz) |
| Mise à zéro | moyenne sur 5 s | moyenne sur 2 s |
| Excitation | première acceptée parmi 2,5 / 2,0 / 2,2 / 2,7 / 3,3 V | 2,0 V (fixe sur le NI-9235) |
| Affichage | µdef entiers, force au dixième de N | µdef entiers |

## Architecture

```
src/bancs.py              profils des 4 bancs (données uniquement)
src/mesure.py             moyenne glissante, mise à zéro, format français
src/daq.py                NI-DAQmx : détection du châssis, tâche, lecture, simulation
src/acquisition.py        boucle d'acquisition : ouverture, reconnexion, messages
src/acquisition_main.py   programme d'acquisition autonome (sans Qt)
src/protocole.py          trames échangées par le tube (pickle + longueur)
src/gui.py                interface PySide6
src/main.py               point d'entrée de l'interface
src/icone.ico, icone.png  icône de l'exe (Bureau) et de la fenêtre / barre des tâches
src/ressources.py         chemin des ressources (sources ou exe compilé)
docs/figures/             captures de l'interface (section « Interface utilisateur »)
tests/                    tests pytest ; faux nidaqmx (fake_nidaqmx.py)
build_windows.bat         Windows : installation, lancement, compilation, tests (menu)
run_simulation_mac.command simulation et tests sur Mac
```

**Deux processus.** Sur les postes du TP, charger Qt et nidaqmx dans le même processus fait planter `DAQmxCreateTask` (« access violation reading 0x0 »). L'interface (PySide6) lance donc un programme d'acquisition séparé, **sans Qt**, et communique avec lui par un tube.

`multiprocessing` ne suffit pas dans un exe : le hook PyInstaller de PySide6 importe `PySide6.QtCore` dans **tout** processus lancé depuis un exe qui contient PySide6. `build_windows.bat` compile donc d'abord le programme d'acquisition seul (`build\acq\Extensometrie_acquisition\`, sans PySide6). Il l'embarque ensuite dans `Extensometrie.exe`, qui le relance à chaque choix de banc. Un seul fichier est livré.

Si le programme d'acquisition s'arrête brutalement (plantage du driver, par exemple), l'interface l'indique dans une boîte de message, avec les dernières lignes d'erreur.

Points repris des programmes précédents, validés sur les bancs :
- détection automatique du châssis : le nom `cDAQn` dépend du PC, et un châssis débranché gardant son nom dans NI MAX est écarté ;
- une seule tâche cadencée par banc ;
- recherche de l'excitation acceptée (erreur -200077 sinon) ;
- NI-9235 : horloge configurée même pour une tâche de test (erreur -201087 sinon) ;
- lecture de tout le buffer disponible à chaque cycle (erreur -200279 sinon) ;
- `--copy-metadata nidaqmx/nitypes`.

## Tests

`pytest` (option 5 de `build_windows.bat`, ou `bash run_simulation_mac.command --tests`). Les tests tournent sans matériel ni driver, grâce à un faux `nidaqmx` qui reproduit les cas rencontrés sur les postes :
- in1266 en cDAQ2 ;
- châssis fantôme ;
- mauvais type de banc ;
- 9235 sans horloge (-201087) ;
- excitation refusée (-200077) ;
- coupure USB ;
- driver absent.

Ils couvrent aussi :
- les valeurs des 4 profils ;
- la tare et la moyenne ;
- l'interface (panneau adaptatif, messages, mise à zéro) ;
- le programme d'acquisition séparé (absence de Qt, arrêt, plantage).

## Validation sur les bancs (à faire)

Pour chacun des 4 bancs :
1. Lancer `Extensometrie.exe` et choisir le bon banc. Vérifier le châssis et la cadence sur la ligne d'information.
2. Choisir volontairement un banc de l'autre type : le message « Le matériel branché correspond à un banc de … » doit apparaître.
3. Comparer avec l'ancien exe, à vide puis sous charge (flexion : 25 / 50 / 75 / 100 N ; torsion : masses). Les valeurs doivent être identiques au bruit près.
4. Débrancher puis rebrancher l'USB du châssis : reconnexion, et le zéro est conservé.
