@echo off
rem Build runtime\build\vf2stats_b200.dll (32-bit, static CRT, no runtime DLL dependency): the Family Statistics
rem companion DLL for the B200 executable. It holds no game address and the executable never loads it: the Family
rem History DLL (vf2history_b200.dll) loads it and hands it the family at each save (docs\FAMILY_STATISTICS.md).
rem
rem   build_b200stats.bat           the shipped DLL
rem   build_b200stats.bat harness   also runtime\build\family_stats_harness.exe, which runs the very same
rem                                 family_stats.h on a test's files (tests\test_b200_family_statistics.py)
setlocal
set ROOT=%~dp0..
if not exist "%ROOT%\build" mkdir "%ROOT%\build"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
set "OUTDIR=%ROOT%\build"
if not "%VF2_STATS_BUILD_DIR%"=="" set "OUTDIR=%VF2_STATS_BUILD_DIR%"
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
cl /nologo /O2 /MT /EHsc /W4 /WX /LD /GS "%ROOT%\native\b200stats\b200stats.cpp" /Fo"%OUTDIR%\vf2stats_b200.obj" /Fe"%OUTDIR%\vf2stats_b200.dll" /link kernel32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%OUTDIR%\vf2stats_b200.dll" exit /b 1
if /I "%1"=="harness" (
  cl /nologo /O2 /MT /EHsc /W4 /WX "%ROOT%\native\b200stats\family_stats_harness.cpp" /Fo"%OUTDIR%\family_stats_harness.obj" /Fe"%OUTDIR%\family_stats_harness.exe" /link kernel32.lib || exit /b 1
  if not exist "%OUTDIR%\family_stats_harness.exe" exit /b 1
)
