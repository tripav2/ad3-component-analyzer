@echo off
cd /d "%~dp0"
py -m venv .build-env || goto fail
.build-env\Scripts\python -m pip install -r requirements.txt pyinstaller || goto fail
.build-env\Scripts\python -m PyInstaller --noconfirm --onefile --windowed --name AD3-Analyzer --hidden-import matplotlib.backends.backend_tkagg Analyzer.py || goto fail
echo Built dist\AD3-Analyzer.exe
pause
exit /b
:fail
echo Build stopped. See the error above.
pause
exit /b 1
