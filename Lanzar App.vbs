Dim appDir
appDir = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)

' Arrancar el servidor sin ventana
Dim shell
Set shell = CreateObject("WScript.Shell")
shell.Run """" & appDir & "\backend\venv\Scripts\uvicorn.exe"" backend.main:app --port 8000", 0, False

' Esperar a que arranque
WScript.Sleep 3000

' Abrir la app en el navegador
shell.Run "http://localhost:8000/", 1, False
