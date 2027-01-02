@echo off
setlocal
pushd "%~dp0" || exit /b 1
if /i "%~1"=="analyze" goto agentbridge
if /i "%~1"=="compare" goto agentbridge
if /i "%~1"=="refs" (
    if exist ".venv\Scripts\python.exe" (
        ".venv\Scripts\python.exe" -X utf8 -B research\refs.py %2 %3 %4
    ) else (
        python -X utf8 -B research\refs.py %2 %3 %4
    )
    goto finish
)
if /i "%~1"=="play" if /i "%~2"=="platformer" (
    ".venv\Scripts\python.exe" -X utf8 -B research\experiments\phase81b\game.py %3 %4 %5 %6 %7 %8 %9
    goto finish
)
if /i "%~1"=="research81a" (
    ".venv\Scripts\python.exe" -B research\experiments\phase81a\run81a.py %2 %3
    goto finish
)
if /i "%~1"=="research80f" (
    ".venv\Scripts\python.exe" -B research\experiments\phase80f\run80f.py %2
    goto finish
)
if /i "%~1"=="research80e" (
    ".venv\Scripts\python.exe" -B research\experiments\phase80e\bench80e.py %2 %3 %4
    goto finish
)
if /i "%~1"=="research80d" (
    ".venv\Scripts\python.exe" -B research\experiments\phase80d\bench80d.py %2
    goto finish
)
if /i "%~1"=="research80c" (
    ".venv\Scripts\python.exe" -B research\experiments\phase80c\suite80c.py %2 %3
    goto finish
)
if /i "%~1"=="research80b" (
    ".venv\Scripts\python.exe" -B research\experiments\phase80b\bench.py %2
    goto finish
)
if /i "%~1"=="gaming" (
    ".venv\Scripts\python.exe" -X utf8 -B research\experiments\phase77\gaming.py
    goto finish
)
for %%m in (play monitor research63) do if /i "%~1"=="%%m" (
    ".venv\Scripts\python.exe" -X utf8 -B research\experiments\phase63\launch.py %%m
    goto finish
)
if /i "%~1"=="research62" (
    ".venv\Scripts\python.exe" -X utf8 -B research\experiments\phase62\suite62.py
    goto finish
)
if /i "%~1"=="research61" (
    ".venv\Scripts\python.exe" -X utf8 -B research\experiments\phase61\suite61.py
    goto finish
)
if /i "%~1"=="research60" (
    ".venv\Scripts\python.exe" -X utf8 -B research\experiments\phase60\suite60.py
    goto finish
)
if /i "%~1"=="research59" (
    ".venv\Scripts\python.exe" -X utf8 -B research\experiments\phase59\suite59.py
    goto finish
)
if /i "%~1"=="research58" (
    ".venv\Scripts\python.exe" -X utf8 -B research\experiments\phase58\suite58.py
    goto finish
)
if /i "%~1"=="research57" (
    ".venv\Scripts\python.exe" -X utf8 -B research\experiments\phase57\suite57.py
    goto finish
)
if /i "%~1"=="research56" (
    ".venv\Scripts\python.exe" -X utf8 -B research\experiments\phase56\suite56.py
    goto finish
)
if /i "%~1"=="research55" (
    ".venv\Scripts\python.exe" -X utf8 -B research\experiments\phase55\suite55.py
    goto finish
)
if /i "%~1"=="research54" (
    ".venv\Scripts\python.exe" -X utf8 -B research\experiments\phase54\suite.py
    goto finish
)
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -X utf8 -B experiments\nb.py %*
) else (
    python -X utf8 -B experiments\nb.py %*
)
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
