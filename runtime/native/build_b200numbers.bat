@echo off
rem Build runtime\build\vf2numbers_b200.dll (32-bit, static CRT, no runtime DLL dependency): the Number Duplicate
rem Names Automatically companion DLL for the B200 executable. It holds no game address and the executable never
rem loads it: the Last Names DLL (vf2lastnames_b200.dll) loads it and asks it for each baby's number
rem (docs\NUMBER_NAMES.md).
rem
rem   build_b200numbers.bat           the shipped DLL
rem   build_b200numbers.bat harness   also numbers_harness.exe, which runs the very same number_names.h
rem                                   (tests\test_b200_number_names.py)
rem
rem Set VF2_NUMBERS_BUILD_DIR to build somewhere other than runtime\build (the tests give each run its own folder).
setlocal
set ROOT=%~dp0..
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
set "OUTDIR=%ROOT%\build"
if not "%VF2_NUMBERS_BUILD_DIR%"=="" set "OUTDIR=%VF2_NUMBERS_BUILD_DIR%"
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
cl /nologo /O2 /MT /EHsc /W4 /WX /LD /GS "%ROOT%\native\b200numbers\b200numbers.cpp" /Fo"%OUTDIR%\vf2numbers_b200.obj" /Fe"%OUTDIR%\vf2numbers_b200.dll" /link kernel32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%OUTDIR%\vf2numbers_b200.dll" exit /b 1
if /I "%1"=="harness" (
  cl /nologo /O2 /MT /EHsc /W4 /WX "%ROOT%\native\b200numbers\numbers_harness.cpp" /Fo"%OUTDIR%\numbers_harness.obj" /Fe"%OUTDIR%\numbers_harness.exe" /link kernel32.lib || exit /b 1
  if not exist "%OUTDIR%\numbers_harness.exe" exit /b 1
)
