@echo off
chcp 65001 >nul
rem office-drm-bridge worker launcher. The user starts it and stops it (Ctrl+C).
rem   Run run_bridge_worker.bat from the project folder, or give --root <project folder>.
rem   run_bridge_worker.bat --confirm   asks y/N for every request.
rem   Keep this file ASCII with chcp first: cmd misreads a UTF-8 batch file when lines with
rem   non-ASCII text are read before chcp 65001 (it ran a fragment of a comment line).
if /I "%CD%\"=="%~dp0" if not defined AI_PROJECT_ROOT if "%~1"=="" (
  echo Run this from the project folder, or give --root ^<project folder^>.
  echo python "%~dp0bridge_worker.py" --root "D:\work\project"
  pause
  exit /b 2
)
python "%~dp0bridge_worker.py" %*
pause
