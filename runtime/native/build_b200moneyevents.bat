@echo off
rem Build runtime\build\vf2moneyevents_b200.dll (32-bit, static CRT, no runtime DLL dependency): Random Events Scale
rem With Money for the B200 executable. It holds no game address and the executable never loads it: the Family
rem History DLL (vf2history_b200.dll) loads it while vf2moneyevents.ini says EventsScaleWithMoney=1.
rem NOT PROVEN: its pins (runtime\b200_money_events_sites.py) are not yet checked on a B200 core executable.
setlocal
set ROOT=%~dp0..
if not exist "%ROOT%\build" mkdir "%ROOT%\build"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
set "OUTDIR=%ROOT%\build"
if not "%VF2_MONEY_EVENTS_BUILD_DIR%"=="" set "OUTDIR=%VF2_MONEY_EVENTS_BUILD_DIR%"
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
cl /nologo /O2 /MT /EHsc /W4 /WX /LD /GS "%ROOT%\native\b200moneyevents\b200moneyevents.cpp" /Fo"%OUTDIR%\vf2moneyevents_b200.obj" /Fe"%OUTDIR%\vf2moneyevents_b200.dll" /link kernel32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%OUTDIR%\vf2moneyevents_b200.dll" exit /b 1
