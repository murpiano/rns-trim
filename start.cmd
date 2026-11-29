@echo off
chcp 65001 >nul
set ELECTRON_RUN_AS_NODE=
pushd "%~dp0"
if exist "%LOCALAPPDATA%\Programs\RnsCalibration\CalibrationRNS.exe" goto installed
if exist "dist\desktop-win\CalibrationRNS.exe" goto desktop
echo Десктопная сборка не найдена: dist\desktop-win\CalibrationRNS.exe
pause
popd
exit /b 1
:installed
start "" "%LOCALAPPDATA%\Programs\RnsCalibration\CalibrationRNS.exe"
popd
exit /b 0
:desktop
start "" "dist\desktop-win\CalibrationRNS.exe"
popd
