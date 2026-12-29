@echo off
setlocal
pushd "%~dp0" || exit /b 1
if /i "%~1"=="analyze" goto agentbridge
if /i "%~1"=="compare" goto agentbridge
echo Usage: nb analyze [FILE] or nb compare [BEFORE AFTER]
popd
exit /b 2
goto finish
:agentbridge
if not exist "%USERPROFILE%\.agentbridge\bin\agentbridge.exe" (
    echo Install AgentBridge with project support. See PROJECT_MAP.md. 1>&2
    popd
    exit /b 2
)
"%USERPROFILE%\.agentbridge\bin\agentbridge.exe" project %*
goto finish
:finish
set "rc=%errorlevel%"
popd
exit /b %rc%
