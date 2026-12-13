@echo off
setlocal
pushd "%~dp0" || exit /b 1
where uv.exe >nul 2>nul
if errorlevel 1 (
  echo This local web app requires uv. Install uv and try again.
  pause
  popd
  exit /b 1
)
uv.exe run --no-project --python 3.12 --with-requirements requirements.txt python -B webapp\server.py --open
set "APP_EXIT=%ERRORLEVEL%"
if not "%APP_EXIT%"=="0" pause
popd
exit /b %APP_EXIT%
