@echo off
setlocal

set "ROOT=%~dp0"
set "PY=%ROOT%backend\.venv\Scripts\python.exe"
set "DIST=%ROOT%frontend\dist\index.html"

if not exist "%PY%" (
    echo [ReqForge] Setting up Python virtual environment...
    pushd "%ROOT%backend" || goto :fail
    where uv >nul 2>&1
    if not errorlevel 1 (
        uv venv --python 3.12 .venv || goto :fail_popd
        uv pip install --python .venv\Scripts\python.exe -e ".[dev]" || goto :fail_popd
    ) else (
        py -3.12 -m venv .venv 2>nul || python -m venv .venv || goto :fail_popd
        "%PY%" -m pip install -e ".[dev]" || goto :fail_popd
    )
    popd
)

if not exist "%DIST%" (
    echo [ReqForge] Building frontend bundle...
    pushd "%ROOT%frontend" || goto :fail
    if not exist "node_modules" (
        call npm install || goto :fail_popd
    )
    call npm run build || goto :fail_popd
    popd
)

pushd "%ROOT%backend" || goto :fail
"%PY%" -m app.main %*
set "EXIT_CODE=%errorlevel%"
popd

if not "%EXIT_CODE%"=="0" (
    echo.
    echo [ReqForge] Application exited with code %EXIT_CODE%.
    pause
)
exit /b %EXIT_CODE%

:fail_popd
popd
:fail
echo.
echo [ReqForge] Startup failed. Check the error output above.
pause
exit /b 1
