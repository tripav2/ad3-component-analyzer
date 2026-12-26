@echo off
cd /d "%~dp0"
py Analyzer.py
if errorlevel 1 (
 echo Check Python and WaveForms. For missing Python packages run:
 echo py -m pip install -r requirements.txt
 pause
)
