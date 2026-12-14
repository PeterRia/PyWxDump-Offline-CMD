@echo off
setlocal
pushd "%~dp0" || exit /b 1
where uv.exe >nul 2>nul
if errorlevel 1 (
  echo This command requires uv. Install uv and try again.
  pause
  popd
  exit /b 1
)
uv.exe run --no-project --python 3.12 --with-requirements requirements.txt python -B -m pywxdump.cli info
set "APP_EXIT=%ERRORLEVEL%"
pause
popd
exit /b %APP_EXIT%
