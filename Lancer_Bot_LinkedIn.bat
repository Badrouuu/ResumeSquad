@echo off
rem ====================================================================
rem ResumeSquad - Radar & Preparation Dossiers Europe (Hors France)
rem Mode 0 Envoi Auto : Scan exhaustif + CV/Lettre PDF + Discord + Supabase
rem ====================================================================
chcp 65001 >nul
cd /d "%~dp0"

:menu
echo ====================================================================
echo    ResumeSquad - Scan Complet Europe [Mode Preparation - 0 Envoi Auto]
echo    Couverture : Toute l'Europe + Suisse [France Exclue - EILCO]
echo    Sources    : LinkedIn (Easy Apply + Externes 7j) + Greenhouse/Lever
echo    Sortie     : CV + Lettre PDF sur-mesure + Contact RH + Discord + Supabase
echo ====================================================================

rem 1. Verification de Python (support python et py launcher)
set "PY_CMD=python"
python --version >nul 2>&1
if errorlevel 1 (
    py --version >nul 2>&1
    if not errorlevel 1 (
        set "PY_CMD=py"
    ) else (
        echo.
        echo [ERREUR] Python n'est pas detecte dans votre PATH sur ce PC !
        echo Veuillez installer Python 3.10+ depuis python.org en cochant "Add Python to PATH".
        echo.
        pause
        exit /b 1
    )
)

rem 2. Verification automatique des dependances (pour nouveaux PC)
%PY_CMD% -c "import playwright, reportlab, google.genai" >nul 2>&1
if errorlevel 1 (
    echo.
    echo [*] Configuration initiale detectee sur cette machine...
    %PY_CMD% -m pip install -r backend\requirements.txt
    %PY_CMD% -m playwright install chromium
    echo [OK] Environnement configure avec succes !
    echo.
)

rem 3. Verification du fichier .env
if not exist "backend\.env" if not exist ".env" if exist "backend\.env.example" (
    copy "backend\.env.example" "backend\.env" >nul
    echo [INFO] Fichier backend\.env initialise depuis le template.
)

rem 4. Verification de la session LinkedIn
set HAS_SESSION=1
if not exist "backend\data\cookies.json" if not exist "backend\data\linkedin_user_profile\Default" set HAS_SESSION=0
if "%HAS_SESSION%"=="0" (
    echo [INFO] Aucune session LinkedIn detectee. Utilisez [2] pour vous connecter une premiere fois.
    echo.
)

echo.
echo  [1] SCAN COMPLET EUROPE [LinkedIn Easy Apply + Externes 7j pagines + Greenhouse/Lever - 0 envoi auto]
echo  [2] Connexion / Verification Session LinkedIn [Fenetre ouverte]
echo  [3] Lancer le Dashboard Web ResumeSquad [http://localhost:3000]
echo  [0] Quitter
echo.
set "choice="
set /p choice="Votre choix (0-3) : "

if "%choice%"=="1" (
    echo.
    echo ====================================================================
    echo  [ETAPE 1/2] Scan Exhaustif LinkedIn Europe [7 jours, Easy Apply + Externes, 12 pistes, pages 1-2]
    echo  Aucun envoi automatique : generation CV + Lettre + Discord + Supabase
    echo ====================================================================
    %PY_CMD% backend\run_linkedin_easy_apply.py --once --all-jobs --exhaustive --prepare-only --location "Europe" --keywords "all" --time-filter week --max-apps 200 --exclude-france --allow-high-competition
    echo.
    echo ====================================================================
    echo  [ETAPE 2/2] Scan Startups IA Europe [Greenhouse + Lever API direct - 0 envoi auto]
    echo ====================================================================
    %PY_CMD% backend\run_ats_boards.py --prepare-only --max-apps 100
    echo.
    echo [OK] Scan Complet Europe termine ! Tous les dossiers prets sont dans backend\output\, Discord et Supabase.
    pause
    goto menu
)
if "%choice%"=="2" (
    echo.
    echo [*] Ouverture du navigateur Chromium pour connexion LinkedIn...
    %PY_CMD% backend\run_linkedin_easy_apply.py --login
    echo.
    pause
    goto menu
)
if "%choice%"=="3" (
    echo.
    echo [*] Demarrage du serveur web local Next.js...
    pushd "%~dp0frontend"
    call npm run dev
    popd
    echo.
    pause
    goto menu
)
if "%choice%"=="0" (
    exit /b 0
)

echo.
echo [!] Choix "%choice%" non reconnu. Veuillez choisir 0, 1, 2 ou 3.
echo.
pause
goto menu
