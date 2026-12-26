@echo off
setlocal
cd /d "%~dp0"
where git >nul 2>&1 || goto missing
where gh >nul 2>&1 || goto missing
if exist .git goto existing
git rev-parse --is-inside-work-tree >nul 2>&1 && goto existing
gh auth status || gh auth login --web --hostname github.com || goto fail
gh api user --jq .login || goto fail
echo The account above will receive a new PRIVATE repo called ad3-component-analyzer.
choice /M "Publish the project files and docs to that account"
if errorlevel 2 exit /b
git init -b main || goto fail
git add -- Analyzer.py test_analyzer.py README.md requirements.txt Start.cmd Build-Windows.cmd Publish-Private.cmd .gitignore docs/Wiring.pdf docs/Schematic.pdf docs/schematic.png docs/preview.png || goto fail
git -c user.name="AD3 Analyzer" -c user.email="analyzer@example.invalid" commit -m "Add AD3 analyzer, circuit diagrams and offline checks" || goto fail
gh repo create ad3-component-analyzer --private --source=. --remote=origin --push || goto fail
gh repo view --web
pause
exit /b
:missing
echo Git and GitHub CLI are required for publishing. The app runs without them.
goto fail
:existing
echo Already in a Git repository. No changes made. Use a fresh extracted copy outside other repositories.
:fail
pause
exit /b 1
