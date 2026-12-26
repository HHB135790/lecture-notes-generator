@echo off
chcp 65001 >nul
set PYTHONUTF8=1
set "FIGPY=%~dp0..\..\..\python\python.exe"
if not exist "%FIGPY%" set "FIGPY=python"
"%FIGPY%" "%~dp0figkit.py" %*
