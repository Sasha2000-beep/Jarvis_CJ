@echo off
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
    py -3.11 -m venv venv || goto failed
)
if not exist "venv\jarvis-ready" (
    "venv\Scripts\python.exe" -m pip install -r requirements.txt || goto failed
    type nul > "venv\jarvis-ready"
)
start "" "venv\Scripts\pythonw.exe" "jarvis_agent.py"
exit /b
:failed
echo Install Python 3.11 with the Python launcher and check your internet connection.
pause
exit /b 1
