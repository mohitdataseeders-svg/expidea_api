@echo off
REM ============================================================
REM  Expedia API - deploy
REM  Saare changes GitHub par push karta hai. Render GitHub se
REM  auto-deploy karta hai, to push hote hi live API update ho jayegi.
REM  Use: deploy.bat  (ya)  deploy.bat "commit message"
REM ============================================================
cd /d "%~dp0"

git rev-parse --is-inside-work-tree >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Ye folder git repo nahi hai.
    pause
    exit /b 1
)

REM .env / .venv / .idea kabhi GitHub par na jaye (pehle galti se gaye ho to index se hatao)
git rm -r --cached --quiet --ignore-unmatch .env .venv venv .idea >nul 2>&1

set "MSG=%~1"
if "%MSG%"=="" set /p MSG="Commit message (Enter = auto): "
if "%MSG%"=="" set "MSG=update %date% %time:~0,8%"

echo.
echo ---- Changed files ----
git status --short
echo -----------------------

git add -A
git diff --cached --quiet
if not errorlevel 1 (
    echo Kuch naya change nahi hai, commit skip.
) else (
    git commit -m "%MSG%"
    if errorlevel 1 (
        echo [ERROR] Commit fail hua.
        pause
        exit /b 1
    )
)

for /f "delims=" %%b in ('git rev-parse --abbrev-ref HEAD') do set "BRANCH=%%b"
echo Pushing to origin/%BRANCH% ...
git push origin %BRANCH%
if errorlevel 1 (
    echo [ERROR] Push fail hua. Internet / GitHub login check karo, ya pehle "git pull" karo.
    pause
    exit /b 1
)

echo.
echo [OK] GitHub par push ho gaya. Render 2-3 minute mein naya version deploy kar dega.
echo      Render dashboard ^> Events mein deploy status dikhega.
pause
