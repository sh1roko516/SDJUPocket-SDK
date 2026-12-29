@echo off
python -I -B "%~dp0sdplugin" %*
exit /b %ERRORLEVEL%
