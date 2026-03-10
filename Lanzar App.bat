@echo off
title Mi Gestion Personal - Servidor
cd /d "%~dp0"

echo Arrancando Mi Gestion Personal...

:: Iniciar servidor
start "" /B backend\venv\Scripts\uvicorn.exe backend.main:app --port 8000

:: Esperar a que arranque
timeout /t 3 /nobreak >nul

:: Abrir la app en el navegador
start "" "http://localhost:8000/"

echo.
echo La app esta corriendo en http://localhost:8000/
echo Mantén esta ventana abierta. Al cerrarla, la app se apagara.
echo.
pause
