@echo off
rem Build runtime\build\vf2lastnames_b200.dll (32-bit, static CRT, no runtime DLL dependency): the Last Names
rem companion DLL for the B200 executable.
rem Regenerate runtime\native\b200lastnames\b200lastnames_sites.h and b200lastnames_pool.h with
rem tools\gen_b200_lastnames_sites.py first if runtime\b200_lastnames_sites.py or src\vf2_last_names.py changed.
rem Names are read and written in the stored form with the Unicode text DLL's own rules
rem (runtime\native\b200unicode\b200unicode_text.h), hence the include path.
rem
rem   build_b200lastnames.bat          the shipped DLL
rem   build_b200lastnames.bat test     the harness DLL (exports the rule and planning test entry points,
rem                                    writes runtime\build\vf2lastnames_b200_test.dll)
setlocal
set ROOT=%~dp0..
if not exist "%ROOT%\build" mkdir "%ROOT%\build"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
set DEFS=
set OUT=vf2lastnames_b200
if /I "%1"=="test" (
  set DEFS=/DB200LASTNAMES_TEST
  set OUT=vf2lastnames_b200_test
)
cl /nologo /O2 /MT /EHsc /W4 /WX %DEFS% /LD /GS /I "%ROOT%\native\b200unicode" "%ROOT%\native\b200lastnames\b200lastnames.cpp" /Fo"%ROOT%\build\%OUT%.obj" /Fe"%ROOT%\build\%OUT%.dll" /link kernel32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%ROOT%\build\%OUT%.dll" exit /b 1
exit /b 0
