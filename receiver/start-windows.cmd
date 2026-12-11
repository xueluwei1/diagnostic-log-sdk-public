@echo off
cd /d "%~dp0"
py -3 -m venv .venv || goto failed
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto failed
if not exist "%USERPROFILE%\.diagnostic-log\diagnostic_receiver\identity.json" .venv\Scripts\python.exe setup_https.py || goto failed
.venv\Scripts\python.exe server.py
:failed
pause
