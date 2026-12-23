@echo off
cd /d "%~dp0"
where pyw >nul 2>nul && (start "" pyw -3 app.py & exit /b)
where pythonw >nul 2>nul && (start "" pythonw app.py & exit /b)
echo Python is not installed. Get it from https://www.python.org/downloads/
pause
