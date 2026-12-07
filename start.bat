@echo off
cd /d "%~dp0"
set CRAFT_LOCAL=1
if not exist .venv\Scripts\python.exe python -m venv .venv || goto :err
.venv\Scripts\python -m pip install -q -r requirements.txt || goto :err
rem blank line answers Streamlit's one-time email prompt
echo.| .venv\Scripts\python -m streamlit run app.py --browser.gatherUsageStats false
goto :eof
:err
echo Setup failed. Install Python 3.10+ and retry.
pause
