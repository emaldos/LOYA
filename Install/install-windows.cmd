@echo off
set LOYA_PYTHON=python
where py >nul 2>nul && set LOYA_PYTHON=py -3
%LOYA_PYTHON% "%~dp0windows_installer.py" install %*
pause
