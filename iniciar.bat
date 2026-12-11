@echo off
setlocal
cd /d "%~dp0" || goto :error

set "LUMINA_PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%LUMINA_PYTHON%" (
    echo No se encontro el entorno virtual .venv en esta carpeta.
    echo Sigue los pasos de instalacion del README y vuelve a abrir iniciar.bat.
    goto :error
)

"%LUMINA_PYTHON%" -c "import pypdf, google.genai, openpyxl, pydantic, dotenv" >nul 2>&1
if errorlevel 1 goto :dependencies
"%LUMINA_PYTHON%" -m pip check
if errorlevel 1 goto :dependencies

"%LUMINA_PYTHON%" -X utf8 web.py --port 0 --open-browser
if errorlevel 1 goto :error
exit /b 0

:dependencies
echo Faltan dependencias o hay versiones incompatibles.
echo Instala con .venv\Scripts\python.exe -m pip install -r requirements.txt
:error
pause
exit /b 1
