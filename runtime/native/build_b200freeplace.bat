@echo off
rem Build runtime\build\vf2freeplace_b200.dll (32-bit, static CRT, no runtime DLL dependency): Free Placement, any
rem piece of furniture anywhere the game can still use it. It holds no game address. vf2outfits_b200.dll loads it.
rem Regenerate runtime\native\b200freeplace\b200freeplace_sites.h with tools\gen_b200_freeplace_sites.py first if
rem runtime\b200_freeplace_sites.py changed.
rem
rem   build_b200freeplace.bat          the shipped DLL
rem   build_b200freeplace.bat test     the harness DLL (exports the test entry points,
rem                                    writes vf2freeplace_b200_test.dll), driven by tests\test_b200_free_placement.py
rem
rem VF2_FREEPLACE_BUILD_DIR, when set, is the folder the files are written to instead of runtime\build (the tests
rem build their own copy there).
setlocal
set ROOT=%~dp0..
set OUTDIR=%ROOT%\build
if not "%VF2_FREEPLACE_BUILD_DIR%"=="" set OUTDIR=%VF2_FREEPLACE_BUILD_DIR%
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
set DEFS=
set OUT=vf2freeplace_b200
if /I "%1"=="test" (
  set DEFS=/DB200FREEPLACE_TEST
  set OUT=vf2freeplace_b200_test
)
cl /nologo /O2 /MT /W4 /WX %DEFS% /LD /GS "%ROOT%\native\b200freeplace\b200freeplace.cpp" /Fo"%OUTDIR%\%OUT%.obj" /Fe"%OUTDIR%\%OUT%.dll" /link kernel32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%OUTDIR%\%OUT%.dll" exit /b 1
exit /b 0
