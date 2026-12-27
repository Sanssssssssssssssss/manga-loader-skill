@echo off
python -X utf8 "%~dp0manga_loader.py" %*
exit /b %ERRORLEVEL%
