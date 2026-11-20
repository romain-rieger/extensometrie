@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Extensometrie - outils

rem ==================================================================
rem  Extensometrie (bancs de flexion et de torsion) - compilation
rem  Double-clic sur ce fichier, sur un PC Windows CONNECTE A INTERNET.
rem  Premier lancement : creation de venv_extenso et installation des
rem  dependances. Ensuite : menu.
rem  L'exe produit (dist\Extensometrie.exe) se copie tel quel sur les
rem  postes des bancs : Python inutile, driver NI-DAQmx requis.
rem
rem  Python accepte : 64 bits, de python.org. Sont refuses : Python du
rem  Microsoft Store (isole du systeme : NI-DAQmx renvoie -200090),
rem  Python 32 bits, Python conda/Spyder.
rem ==================================================================

set "VENV=venv_extenso"
set "VPY=%VENV%\Scripts\python.exe"
set "PYI_COMMON=--noconfirm --clean --specpath build --paths src --exclude-module tkinter --exclude-module matplotlib --exclude-module PyQt5 --exclude-module PyQt6 --exclude-module pytest --exclude-module pytestqt"
set "PYI_ACQ=--onedir --console --name Extensometrie_acquisition --distpath build\acq --workpath build\acq_work --collect-submodules nidaqmx --copy-metadata nidaqmx --copy-metadata nitypes --exclude-module PySide6 --exclude-module shiboken6"
rem --add-data : chemin ABSOLU (un chemin relatif est lu depuis le dossier build\)
set "PYI_GUI=--exclude-module nidaqmx --add-data "%CD%\build\acq\Extensometrie_acquisition:Extensometrie_acquisition""
set "CHK=import sys, struct; b = sys.base_prefix.lower(); sys.exit(struct.calcsize('P') != 8 or 'conda' in sys.version.lower() or 'windowsapps' in b)"

rem ---- Un venv existant construit sur un Python refuse est recree
if not exist "%VPY%" goto create_venv
"%VPY%" -c "%CHK%" >nul 2>nul
if not errorlevel 1 goto deps_check
echo.
echo L'environnement %VENV% existant repose sur un Python inadapte :
"%VPY%" -c "import sys; print('   ', sys.base_prefix)"
echo Suppression et recreation...
rmdir /s /q "%VENV%"

:create_venv
call :find_python
if errorlevel 1 goto end_error
echo Creation de l'environnement %VENV% avec : %PYCMD%
%PYCMD% -m venv "%VENV%"
if errorlevel 1 goto venv_error
goto deps_install

:deps_check
"%VPY%" -c "import nidaqmx, nitypes, numpy, PySide6, PyInstaller, pytest, pytestqt" >nul 2>nul
if not errorlevel 1 goto menu

:deps_install
echo.
echo Installation des dependances dans %VENV%...
"%VPY%" -m pip install --upgrade pip
"%VPY%" -m pip install -r requirements.txt
if errorlevel 1 goto pip_error

rem ==================================================================
:menu
echo.
echo ==============================================================
echo  Extensometrie  -  Python : %CD%\%VPY%
echo ==============================================================
echo   1 - Lancer l'application sans compiler (acquisition reelle)
echo   2 - Lancer l'application en SIMULATION (sans materiel)
echo   3 - Compiler l'exe de TEST       : console visible
echo   4 - Compiler l'exe DEFINITIF     : sans console, fichier unique
echo   5 - Compiler l'exe DEFINITIF     : en dossier, si l'antivirus bloque le 4
echo   6 - Lancer les tests automatiques
echo   7 - Reinstaller les dependances
echo   Q - Quitter
echo.
choice /c 1234567Q /n /m "Choix : "
if errorlevel 8 goto end
if errorlevel 7 goto deps_install
if errorlevel 6 goto run_tests
if errorlevel 5 goto build_dir
if errorlevel 4 goto build_final
if errorlevel 3 goto build_test
if errorlevel 2 goto run_sim
if errorlevel 1 goto run_app
goto menu

:run_app
"%VPY%" src\main.py
goto menu

:run_sim
"%VPY%" src\main.py --simulation
goto menu

:run_tests
"%VPY%" -m pytest -q
goto menu

rem ---- Compilation ---------------------------------------------------
rem Deux etapes, un seul fichier livre :
rem  1. Extensometrie_acquisition (dossier, dans build\acq) : acquisition
rem     NI-DAQmx, SANS Qt. Sur les postes du TP, Qt et nidaqmx dans le meme
rem     processus font planter DAQmxCreateTask ; or, dans un exe PyInstaller,
rem     le hook de PySide6 charge Qt dans tout processus issu de l'exe.
rem  2. Extensometrie.exe : interface PySide6, SANS nidaqmx, qui embarque le
rem     dossier de l'etape 1 et le lance a chaque choix de banc.
rem --copy-metadata nidaqmx / nitypes : nidaqmx et nitypes lisent leur
rem propre version via importlib.metadata a l'import ; sans ces options
rem l'exe plante avec "PackageNotFoundError: No package metadata ...".
rem Un seul exe pour les 4 bancs : le banc est choisi dans l'application.
:build_test
set "PYI_MODE=--onefile --console"
set "PYI_NAME=Extensometrie_console"
set "PYI_OUT=dist\Extensometrie_console.exe"
goto build

:build_final
set "PYI_MODE=--onefile --windowed"
set "PYI_NAME=Extensometrie"
set "PYI_OUT=dist\Extensometrie.exe"
goto build

:build_dir
set "PYI_MODE=--onedir --windowed"
set "PYI_NAME=Extensometrie"
set "PYI_OUT=dist\Extensometrie\Extensometrie.exe"
goto build

:build
echo.
echo Tests automatiques avant compilation...
"%VPY%" -m pytest -q
if errorlevel 1 goto tests_error
if exist "%PYI_OUT%" del "%PYI_OUT%"
echo.
echo [1/2] Programme d'acquisition (sans Qt)...
"%VPY%" -m PyInstaller %PYI_COMMON% %PYI_ACQ% src\acquisition_main.py
if errorlevel 1 goto build_error
if not exist "build\acq\Extensometrie_acquisition\Extensometrie_acquisition.exe" goto build_error
echo.
echo [2/2] Interface (embarque le programme d'acquisition)...
"%VPY%" -m PyInstaller %PYI_COMMON% %PYI_GUI% %PYI_MODE% --name %PYI_NAME% src\main.py
if errorlevel 1 goto build_error
if not exist "%PYI_OUT%" goto build_error
echo.
echo ==============================================================
echo  OK : %CD%\%PYI_OUT%
echo  Un seul exe pour les 4 bancs (flexion S/N 645726 / 645730,
echo  torsion 1.x / 2.x) : le banc se choisit dans la liste.
echo  Deploiement : copier ce fichier (ou le dossier pour l'option 5)
echo  sur les postes des bancs. Python inutile, driver NI-DAQmx requis.
echo  Le banc doit etre A VIDE apres le choix du banc (mise a zero).
echo ==============================================================
goto menu

:tests_error
echo.
echo ECHEC des tests automatiques : compilation annulee.
goto menu

:build_error
echo.
echo ERREUR de compilation. Cause frequente : l'antivirus supprime l'exe
echo des sa creation - FileNotFoundError sur le fichier tout juste ecrit.
echo Remede : exclure ce dossier de l'antivirus, ou utiliser l'option 5.
goto menu

rem ---- Recherche d'un Python python.org 64 bits ------------------------
:find_python
set "PYCMD="
for %%P in ("%LOCALAPPDATA%\Programs\Python\Python312\python.exe" "%ProgramFiles%\Python312\python.exe" "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" "%ProgramFiles%\Python313\python.exe") do (
    if not defined PYCMD if exist "%%~P" (
        "%%~P" -c "%CHK%" >nul 2>nul && set "PYCMD="%%~P""
    )
)
if defined PYCMD exit /b 0
where py >nul 2>nul
if errorlevel 1 goto find_python_path
py -3.12 -c "%CHK%" >nul 2>nul
if not errorlevel 1 set "PYCMD=py -3.12"
if defined PYCMD exit /b 0
py -3 -c "%CHK%" >nul 2>nul
if not errorlevel 1 set "PYCMD=py -3"
if defined PYCMD exit /b 0
:find_python_path
python -c "%CHK%" >nul 2>nul
if not errorlevel 1 set "PYCMD=python"
if defined PYCMD exit /b 0
echo.
echo ERREUR : aucun Python 64 bits de python.org trouve sur ce poste.
echo  - Refuses : Python du Microsoft Store, Python 32 bits, Python de
echo    Spyder ou d'Anaconda.
echo  - Installer Python 3.12 depuis https://www.python.org/downloads/windows/
echo    "Windows installer 64-bit", cocher "Add python.exe to PATH",
echo    puis relancer ce script.
exit /b 1

rem ---- Erreurs -----------------------------------------------------------
:venv_error
echo ERREUR : creation de l'environnement %VENV% impossible.
goto end_error

:pip_error
echo.
echo ERREUR pendant l'installation des paquets. Verifier la connexion
echo internet ; derriere le proxy de l'ecole, definir HTTPS_PROXY avant
echo de relancer, ou ajouter --proxy http://hote:port aux commandes pip.
goto end_error

:end_error
echo.
pause
exit /b 1

:end
endlocal
exit /b 0
