@echo off
cd /d "%~dp0"
python -B "%~dp0provider_login.py" qwen --login-only
pause
