@echo off
rem Build runtime\build\vf2ball_b200.dll (32-bit, static CRT, no runtime DLL dependency):
rem the Add the Red Ball companion DLL for the B200 executable (started by vf2outfits_b200.dll).
rem Regenerate runtime\native\b200ball\b200ball_sites.h with tools\gen_b200_ball_sites.py first
rem if runtime\b200_ball_sites.py changed.
rem
rem   build_b200ball.bat          the shipped DLL
rem   build_b200ball.bat test     the harness DLL (exports the test entry points, writes
rem                               runtime\build\vf2ball_b200_test.dll) and the harness
rem                               runtime\build\ball_harness.exe
rem Set VF2_BALL_BUILD_DIR to build somewhere else (the tests build in a temporary folder).
setlocal
set ROOT=%~dp0..
set BUILD=%ROOT%\build
if not "%VF2_BALL_BUILD_DIR%"=="" set BUILD=%VF2_BALL_BUILD_DIR%
if not exist "%BUILD%" mkdir "%BUILD%"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
set DEFS=
set OUT=vf2ball_b200
if /I "%1"=="test" (
  set DEFS=/DB200BALL_TEST
  set OUT=vf2ball_b200_test
)
cl /nologo /O2 /MT /EHsc /W4 /WX %DEFS% /LD /GS "%ROOT%\native\b200ball\b200ball.cpp" /Fo"%BUILD%\%OUT%.obj" /Fe"%BUILD%\%OUT%.dll" /link kernel32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%BUILD%\%OUT%.dll" exit /b 1
if /I "%1"=="test" (
  cl /nologo /O2 /MT /W4 /WX "%ROOT%\native\b200ball\ball_harness.c" /Fo"%BUILD%\ball_harness.obj" /Fe"%BUILD%\ball_harness.exe" /link kernel32.lib || exit /b 1
  if not exist "%BUILD%\ball_harness.exe" exit /b 1
)
