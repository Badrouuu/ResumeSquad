@echo off
rem ====================================================================
rem ResumeSquad - Agent Autonome LinkedIn et Portails Carrieres
rem Conforme Mobilite Internationale EILCO : Suisse, Luxembourg, Belgique
rem Multi-PC Ready (PC 1 et PC 2) - Auto-Setup et Portabilite Totale
rem ====================================================================
chcp 65001 >nul
cd /d "%~dp0"

:menu
echo ====================================================================
echo    ResumeSquad - Agent Autonome LinkedIn [Pipeline Two-Stage]
echo    Couverture : Toute l'Union Europeenne + Suisse [France Exclue - EILCO]
echo    Priorite   : IA / Agentic / Vision / ML / Cloud / Dev / Data
echo    Filtres    : Stage 1 Gatekeeper, Regle 6 (ATS externes autorises), CV Stateless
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
        echo Veuillez installer Python - version 3.10 ou superieure - depuis python.org
        echo en pensant a COCHER la case "Add Python to PATH".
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
    echo [*] Installation automatique des dependances Python...
    %PY_CMD% -m pip install -r backend\requirements.txt
    echo [*] Installation du navigateur Chromium Playwright...
    %PY_CMD% -m playwright install chromium
    echo [OK] Environnement configure avec succes sur ce PC !
    echo.
)

rem 3. Verification du fichier .env
if not exist "backend\.env" if not exist ".env" if exist "backend\.env.example" (
    copy "backend\.env.example" "backend\.env" >nul
    echo [INFO MULTI-PC] Fichier backend\.env initialise depuis le template.
    echo [ATTENTION] N'oubliez pas d'indiquer votre cle GEMINI_API_KEY dans backend\.env
    echo.
)

rem 4. Verification de la session LinkedIn sur cette machine
set HAS_SESSION=1
if not exist "backend\data\cookies.json" if not exist "backend\data\linkedin_user_profile\Default" set HAS_SESSION=0
if "%HAS_SESSION%"=="0" (
    echo [INFO MULTI-PC] Aucune session LinkedIn locale detectee sur ce PC.
    echo [CONSEIL] Utilisez l'option [5] ci-dessous pour vous connecter une premiere
    echo           fois a LinkedIn et memoriser la session sur cette machine.
    echo.
)

echo.
echo  [1] Mode 100%% AUTONOME 24/7 Europe + UE [Daemon silencieux toutes les 60 min, delais humains, Regle 6]
echo  [2] Mode Volume MAX Europe + UE [1 cycle visible, 25 offres, Priorite IA vers Data, Regle 6]
echo  [3] Mode Easy Apply Exclusif Europe [100%% sur LinkedIn, 1 cycle, Priorite IA vers Data]
echo  [4] Mode Cible Suisse + Luxembourg [Scanne Suisse PUIS Luxembourg, 7 jours, 25 offres chacun]
echo  [5] Mode Startups IA Europe [Greenhouse + Lever API direct, formulaires 1-page sans login !]
echo  [6] Mode Simulation Dry-Run Europe [Sans envoi reel, audit des formulaires et offres]
echo  [7] Connexion Manuelle / Verification Session LinkedIn [Fenetre ouverte]
echo  [8] Lancer le Dashboard Web [Next.js sur http://localhost:3000]
echo  [9] Diagnostiquer / Reinstaller les dependances sur ce PC
echo  [0] Quitter
echo.
set "choice="
set /p choice="Votre choix (0-9) : "

if "%choice%"=="1" (
    echo.
    echo [*] Demarrage du Mode 100%% AUTONOME 24/7 [Headless Daemon 60 min, delais 25-55s, toutes concurrences + Regle 6]...
    echo [*] Appuyez sur Ctrl+C pour arreter proprement le worker autonome.
    %PY_CMD% backend\run_linkedin_easy_apply.py --daemon --headless --interval 60 --all-jobs --location "Europe" --keywords "all" --time-filter 24h --max-apps 15 --min-delay 25 --max-delay 55 --exclude-france --allow-high-competition
    echo.
    pause
    goto menu
)
if "%choice%"=="2" (
    echo.
    echo [*] Lancement du Mode Volume MAX Europe + UE [Priorite P1-P10, 25 candidatures, Stage 1+2, Regle 6]...
    %PY_CMD% backend\run_linkedin_easy_apply.py --once --all-jobs --location "Europe" --keywords "all" --time-filter 24h --max-apps 25 --min-delay 15 --max-delay 35 --exclude-france --allow-high-competition
    echo.
    pause
    goto menu
)
if "%choice%"=="3" (
    echo.
    echo [*] Lancement du Mode Easy Apply Exclusif Europe [Priorite P1-P10, 100%% LinkedIn, Stage 1+2, Regle 6]...
    %PY_CMD% backend\run_linkedin_easy_apply.py --once --location "Europe" --keywords "all" --time-filter 24h --max-apps 25 --min-delay 15 --max-delay 35 --exclude-france --allow-high-competition
    echo.
    pause
    goto menu
)
if "%choice%"=="4" (
    echo.
    echo [*] [1/2] Lancement du scan cible SUISSE [7 jours, Priorite P1-P10, 25 offres]...
    %PY_CMD% backend\run_linkedin_easy_apply.py --once --all-jobs --location "Suisse" --keywords "all" --time-filter week --max-apps 25 --min-delay 15 --max-delay 35 --exclude-france --allow-high-competition
    echo.
    echo [*] [2/2] Lancement du scan cible LUXEMBOURG [7 jours, Priorite P1-P10, 25 offres]...
    %PY_CMD% backend\run_linkedin_easy_apply.py --once --all-jobs --location "Luxembourg" --keywords "all" --time-filter week --max-apps 25 --min-delay 15 --max-delay 35 --exclude-france --allow-high-competition
    echo.
    pause
    goto menu
)
if "%choice%"=="5" (
    echo.
    echo [*] Lancement du Mode Startups IA Europe [Greenhouse + Lever, formulaires 1-page sans login]...
    %PY_CMD% backend\run_ats_boards.py --max-apps 15
    echo.
    pause
    goto menu
)
if "%choice%"=="6" (
    echo.
    echo [*] Lancement en mode simulation Dry-Run Europe [Sans envoi reel, Stage 1+2, Regle 6]...
    %PY_CMD% backend\run_linkedin_easy_apply.py --once --all-jobs --location "Europe" --keywords "all" --time-filter 24h --dry-run --exclude-france --allow-high-competition
    echo.
    pause
    goto menu
)
if "%choice%"=="7" (
    echo.
    echo [*] Ouverture du navigateur Chromium pour connexion LinkedIn...
    echo [*] Gardez la fenetre ouverte pour valider le code 2FA / e-mail si demande.
    %PY_CMD% backend\run_linkedin_easy_apply.py --login
    echo.
    pause
    goto menu
)
if "%choice%"=="8" (
    echo.
    echo [*] Demarrage du serveur web local Next.js...
    pushd "%~dp0frontend"
    call npm run dev
    popd
    echo.
    pause
    goto menu
)
if "%choice%"=="9" (
    echo.
    echo [*] Reinstallation complete des dependances Python et Playwright...
    %PY_CMD% -m pip install --upgrade -r backend\requirements.txt
    %PY_CMD% -m playwright install chromium
    echo [OK] Diagnostic et reinstallation termines !
    echo.
    pause
    goto menu
)
if "%choice%"=="0" (
    exit /b 0
)

echo.
echo [!] Choix "%choice%" non reconnu. Veuillez choisir un chiffre entre 0 et 9.
echo.
pause
goto menu
