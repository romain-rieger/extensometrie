@echo off
setlocal EnableExtensions
cd /d "%~dp0"

rem ======================= PROPRE A L'APPLICATION =========================
set "APP=Extensometrie"
set "APP_TITRE=Extensometrie - bancs de flexion et de torsion (TP MSStc2)"
set "MODULES=nidaqmx, nitypes, numpy, PySide6, PyInstaller, pytest, pytestqt"
set "A_COPIER="
rem =========================================================================
rem  Script unique, identique dans Instab et Extensometrie : seules les
rem  4 lignes ci-dessus different.
rem
rem  Double-clic, sur un PC Windows CONNECTE A INTERNET :
rem   - 1er lancement : installe Python 3.12 et les bibliotheques DANS CE
rem     DOSSIER (sous-dossiers outils\ et .venv\), rien ailleurs sur le PC ;
rem   - ensuite : menu (lancer, compiler l'exe, tests).
rem  L'exe produit dans dist\ se copie sur les postes des bancs : ni Python
rem  ni internet necessaires sur ces postes, seulement le driver NI-DAQmx.
rem =========================================================================

set "BASE=%~dp0"
set "VPY=%BASE%.venv\Scripts\python.exe"
set "UV_INSTALL_DIR=%BASE%outils\uv"
set "UV_PYTHON_INSTALL_DIR=%BASE%outils\python"
set "UV_CACHE_DIR=%BASE%outils\cache"
set "UV_NO_MODIFY_PATH=1"
set "INSTALLER_NO_MODIFY_PATH=1"
title %APP% - outils

if not exist "%VPY%" goto installer
"%VPY%" -c "import %MODULES%" >nul 2>nul
if errorlevel 1 goto installer
goto menu

rem ---- Installation de Python et des bibliotheques (dans ce dossier) -------
:installer
echo.
echo Installation de Python 3.12 et des bibliotheques dans ce dossier...
call :trouver_uv
if not defined UV (
  echo [1/3] Telechargement de uv, gestionnaire Python...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
  call :trouver_uv
)
if not defined UV goto installer_repli
echo [2/3] Creation de l'environnement Python 3.12 dans .venv...
"%UV%" venv --allow-existing --python 3.12 "%BASE%.venv"
if errorlevel 1 goto installer_repli
echo [3/3] Installation des bibliotheques...
"%UV%" pip install --python "%VPY%" -r "%BASE%requirements.txt"
if errorlevel 1 goto installer_repli
goto installer_ok

:installer_repli
echo.
echo uv indisponible : essai avec le Python deja installe sur le PC (py -3)...
py -3 -m venv "%BASE%.venv"
if errorlevel 1 goto echec_install
"%VPY%" -m pip install --upgrade pip
"%VPY%" -m pip install -r "%BASE%requirements.txt"
if errorlevel 1 goto echec_install

:installer_ok
echo.
echo Installation terminee.

rem ---- Menu -----------------------------------------------------------------
:menu
echo.
echo ==============================================================
echo  %APP_TITRE%
echo ==============================================================
echo   1 - Lancer l'application sans compiler (version enseignant)
echo   2 - Lancer l'application en SIMULATION, sans materiel
echo   3 - Compiler l'exe : fichier unique  -  dist\%APP%.exe
echo   4 - Compiler l'exe : en dossier      -  dist\%APP%\  si l'antivirus bloque le 3
echo   5 - Lancer les tests automatiques
echo   6 - Afficher les modules NI detectes sur ce PC
echo   7 - Reinstaller Python et les bibliotheques
echo   Q - Quitter
echo.
choice /c 1234567Q /n /m "Choix : "
if errorlevel 8 goto fin
if errorlevel 7 goto installer
if errorlevel 6 goto modules_ni
if errorlevel 5 goto tests
if errorlevel 4 goto compiler_dossier
if errorlevel 3 goto compiler_fichier
if errorlevel 2 goto lancer_simulation
if errorlevel 1 goto lancer
goto menu

:lancer
"%VPY%" "%BASE%src\main.py"
goto menu

:lancer_simulation
"%VPY%" "%BASE%src\main.py" --simulation
goto menu

:tests
"%VPY%" -m pytest -q
goto menu

:modules_ni
"%VPY%" -c "import nidaqmx.system as s; print([d.name + ' : ' + d.product_type for d in s.System.local().devices] or 'aucun module NI detecte')"
goto menu

rem ---- Compilation ------------------------------------------------------------
rem  Deux etapes, un seul exe livre :
rem   1. %APP%_acquisition (build\acq\) : acquisition NI-DAQmx, SANS Qt. Dans
rem      un exe PyInstaller, le hook de PySide6 charge Qt dans tout processus
rem      issu de l'exe ; or Qt et nidaqmx dans le meme processus font planter
rem      DAQmxCreateTask sur les postes de TP.
rem   2. %APP% : interface PySide6, sans nidaqmx, qui embarque l'etape 1.
rem  --copy-metadata nidaqmx / nitypes : sans elles, nidaqmx ne se charge pas
rem  dans l'exe ("No package metadata was found for nitypes").
:compiler_fichier
set "MODE=--onefile"
set "SORTIE=dist\%APP%.exe"
set "DEST=dist"
goto compiler

:compiler_dossier
set "MODE=--onedir"
set "SORTIE=dist\%APP%\%APP%.exe"
set "DEST=dist\%APP%"
goto compiler

:compiler
echo.
echo Tests automatiques avant compilation...
"%VPY%" -m pytest -q
if errorlevel 1 goto echec_tests
if exist "%BASE%%SORTIE%" del "%BASE%%SORTIE%"
echo.
echo [1/2] Programme d'acquisition, sans Qt...
"%VPY%" -m PyInstaller --noconfirm --clean --console --onedir --name %APP%_acquisition ^
  --paths "%BASE%src" --collect-submodules nidaqmx --collect-data nidaqmx ^
  --copy-metadata nidaqmx --copy-metadata nitypes ^
  --exclude-module PySide6 --exclude-module shiboken6 --exclude-module pyqtgraph ^
  --exclude-module tkinter --exclude-module matplotlib --exclude-module pytest ^
  --distpath "%BASE%build\acq" --workpath "%BASE%build\acq_work" --specpath "%BASE%build" ^
  "%BASE%src\acquisition_main.py"
if errorlevel 1 goto echec_compil
if not exist "%BASE%build\acq\%APP%_acquisition\%APP%_acquisition.exe" goto echec_compil
echo.
echo [2/2] Interface, qui embarque le programme d'acquisition...
"%VPY%" -m PyInstaller --noconfirm --clean --windowed %MODE% --name %APP% ^
  --paths "%BASE%src" --exclude-module nidaqmx ^
  --icon "%BASE%src\icone.ico" --add-data "%BASE%src\icone.png:." ^
  --exclude-module tkinter --exclude-module matplotlib --exclude-module pytest --exclude-module pytestqt ^
  --add-data "%BASE%build\acq\%APP%_acquisition:%APP%_acquisition" ^
  --distpath "%BASE%dist" --workpath "%BASE%build" --specpath "%BASE%build" ^
  "%BASE%src\main.py"
if errorlevel 1 goto echec_compil
if not exist "%BASE%%SORTIE%" goto echec_compil
if defined A_COPIER copy /Y "%BASE%%A_COPIER%" "%BASE%%DEST%\" >nul
echo.
echo ==============================================================
echo  OK : %BASE%%SORTIE%
if defined A_COPIER echo  avec %A_COPIER% a cote, modifiable
echo  A copier sur les postes des bancs ; driver NI-DAQmx requis,
echo  Python inutile.
echo ==============================================================
goto menu

rem ---- Outils et erreurs --------------------------------------------------------
:trouver_uv
set "UV="
if exist "%UV_INSTALL_DIR%\uv.exe" set "UV=%UV_INSTALL_DIR%\uv.exe"
if exist "%UV_INSTALL_DIR%\bin\uv.exe" set "UV=%UV_INSTALL_DIR%\bin\uv.exe"
exit /b 0

:echec_tests
echo.
echo ECHEC des tests automatiques : compilation annulee.
goto menu

:echec_compil
echo.
echo ERREUR de compilation. Cause frequente : l'antivirus supprime l'exe
echo des sa creation. Remede : exclure ce dossier de l'antivirus, ou
echo utiliser l'option 4.
goto menu

:echec_install
echo.
echo ERREUR : installation impossible. Verifier la connexion internet ;
echo derriere le proxy de l'ecole, definir HTTPS_PROXY avant de relancer.
pause
exit /b 1

:fin
endlocal
exit /b 0
