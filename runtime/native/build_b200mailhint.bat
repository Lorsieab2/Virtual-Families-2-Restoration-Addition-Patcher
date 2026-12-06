@echo off
rem Build runtime\build\vf2mailhint_b200.dll (32-bit, static CRT, no runtime DLL dependency): the e-mail hint
rem "Drag {him/her} to the computer to read message!" names the person (part of Fix Vanilla Game Bugs). It holds no
rem game address. vf2outfits_b200.dll loads it.
rem Regenerate runtime\native\b200mailhint\b200mailhint_sites.h with tools\gen_b200_mailhint_sites.py first if
rem runtime\b200_mailhint_sites.py changed.
rem
rem   build_b200mailhint.bat          the shipped DLL
rem   build_b200mailhint.bat test     the harness DLL (exports the test entry points,
rem                                   writes vf2mailhint_b200_test.dll), driven by tests\test_b200_mail_hint.py
rem
rem VF2_MAILHINT_BUILD_DIR, when set, is the folder the files are written to instead of runtime\build (the tests
rem build their own copy there).
setlocal
set ROOT=%~dp0..
set OUTDIR=%ROOT%\build
if not "%VF2_MAILHINT_BUILD_DIR%"=="" set OUTDIR=%VF2_MAILHINT_BUILD_DIR%
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
set DEFS=
set OUT=vf2mailhint_b200
if /I "%1"=="test" (
  set DEFS=/DB200MAILHINT_TEST
  set OUT=vf2mailhint_b200_test
)
cl /nologo /O2 /MT /W4 /WX %DEFS% /LD /GS "%ROOT%\native\b200mailhint\b200mailhint.cpp" /Fo"%OUTDIR%\%OUT%.obj" /Fe"%OUTDIR%\%OUT%.dll" /link kernel32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%OUTDIR%\%OUT%.dll" exit /b 1
exit /b 0
