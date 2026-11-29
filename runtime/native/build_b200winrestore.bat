@echo off
rem Build runtime\build\vf2winrestore_b200.dll (32-bit, static CRT, no runtime DLL dependency): Fix Vanilla Game
rem Bugs' frozen-picture fix (the game window coming back maximized or in full screen). It holds no game address.
rem vf2outfits_b200.dll loads it.
rem
rem   build_b200winrestore.bat           the shipped DLL
rem   build_b200winrestore.bat harness   also vf2winrestore_b200_test.dll (the same source with B200WINRESTORE_TEST,
rem                                      which only adds a counter for the tests) and window_restore_harness.exe,
rem                                      driven by tests\test_b200_window_restore.py
rem
rem VF2_WINRESTORE_BUILD_DIR, when set, is the folder the files are written to instead of runtime\build (the tests
rem build their own copy there).
setlocal
set ROOT=%~dp0..
set OUTDIR=%ROOT%\build
if not "%VF2_WINRESTORE_BUILD_DIR%"=="" set OUTDIR=%VF2_WINRESTORE_BUILD_DIR%
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
set SRC=%ROOT%\native\b200winrestore
cl /nologo /O2 /MT /W4 /WX /LD /GS "%SRC%\b200winrestore.c" /Fo"%OUTDIR%\vf2winrestore_b200.obj" /Fe"%OUTDIR%\vf2winrestore_b200.dll" /link user32.lib kernel32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%OUTDIR%\vf2winrestore_b200.dll" exit /b 1
if /i not "%~1"=="harness" exit /b 0
cl /nologo /O2 /MT /W4 /WX /LD /GS /DB200WINRESTORE_TEST "%SRC%\b200winrestore.c" /Fo"%OUTDIR%\vf2winrestore_b200_test.obj" /Fe"%OUTDIR%\vf2winrestore_b200_test.dll" /link user32.lib kernel32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
cl /nologo /O2 /MT /W4 /WX /GS /D_CRT_SECURE_NO_WARNINGS "%SRC%\window_restore_harness.c" /Fo"%OUTDIR%\window_restore_harness.obj" /Fe"%OUTDIR%\window_restore_harness.exe" /link user32.lib kernel32.lib || exit /b 1
if not exist "%OUTDIR%\window_restore_harness.exe" exit /b 1
