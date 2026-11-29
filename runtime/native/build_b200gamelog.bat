@echo off
rem Build runtime\build\vf2gamelog_b200.dll (32-bit, static CRT, no runtime DLL dependency): the Keep the Game's Own
rem Log (ldwLog.txt) companion DLL for the B200 executable. It holds no game address (the executable passes the
rem address of its own ldwLog::WriteLine in a host table), so there is no sites header to regenerate.
rem
rem   build_b200gamelog.bat          the shipped DLL
rem   build_b200gamelog.bat test     also the test harness, game_log_harness.exe (tests/test_b200_game_log.py)
rem
rem VF2_GAMELOG_BUILD_DIR, when set, is the folder the files are written to instead of runtime\build.
setlocal
set ROOT=%~dp0..
set OUTDIR=%ROOT%\build
if not "%VF2_GAMELOG_BUILD_DIR%"=="" set OUTDIR=%VF2_GAMELOG_BUILD_DIR%
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
if exist "%OUTDIR%\vf2gamelog_b200.dll" del /q "%OUTDIR%\vf2gamelog_b200.dll"
if exist "%OUTDIR%\vf2gamelog_harness.exe" del /q "%OUTDIR%\vf2gamelog_harness.exe"
cl /nologo /O2 /MT /W4 /WX /LD /GS "%ROOT%\native\b200gamelog\b200gamelog.cpp" /Fo"%OUTDIR%\vf2gamelog_b200.obj" /Fe"%OUTDIR%\vf2gamelog_b200.dll" /link kernel32.lib shell32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO
if errorlevel 1 goto failed
if not exist "%OUTDIR%\vf2gamelog_b200.dll" goto failed
if /I not "%1"=="test" goto done
cl /nologo /O2 /MT /W4 /WX /GS "%ROOT%\native\b200gamelog\game_log_harness.cpp" /Fo"%OUTDIR%\vf2gamelog_harness.obj" /Fe"%OUTDIR%\vf2gamelog_harness.exe" /link kernel32.lib shell32.lib
if errorlevel 1 goto failed
if not exist "%OUTDIR%\vf2gamelog_harness.exe" goto failed
:done
exit /b 0
:failed
exit /b 1
