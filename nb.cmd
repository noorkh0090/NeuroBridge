@echo off
setlocal
pushd "%~dp0" || exit /b 1
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -X utf8 -B experiments\nb.py %*
) else (
    python -X utf8 -B experiments\nb.py %*
)
set "rc=%errorlevel%"
popd
exit /b %rc%
