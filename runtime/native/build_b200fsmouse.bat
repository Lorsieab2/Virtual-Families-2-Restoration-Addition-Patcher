@echo off
rem Build runtime\build\vf2fsmouse_b200.dll (32-bit, static CRT, no runtime DLL dependency): Fix Vanilla Game Bugs'
rem full screen mouse fix. vf2outfits_b200.dll loads it. Regenerate runtime\native\b200fsmouse\b200fsmouse_sites.h
rem with tools\gen_b200_fsmouse_sites.py first if runtime\b200_fsmouse_sites.py changed.
rem
rem   build_b200fsmouse.bat           the shipped DLL
rem   build_b200fsmouse.bat harness   also vf2fsmouse_b200_test.dll (the same source with B200FSMOUSE_TEST, which adds
rem                                   exports for the tests: the mapped copy of the game to look at, the two
rem                                   conversions and the caller proof alone) and fullscreen_mouse_harness.exe, driven
rem                                   by tests\test_b200_fullscreen_mouse.py. The harness is linked at 0x30000000,
rem                                   clear of the game's own 0x400000.
rem
rem VF2_FSMOUSE_BUILD_DIR, when set, is the folder the files are written to instead of runtime\build (the tests build
rem their own copy there).
setlocal
set ROOT=%~dp0..
set OUTDIR=%ROOT%\build
if not "%VF2_FSMOUSE_BUILD_DIR%"=="" set OUTDIR=%VF2_FSMOUSE_BUILD_DIR%
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
set SRC=%ROOT%\native\b200fsmouse
cl /nologo /O2 /MT /EHsc /W4 /WX /LD /GS "%SRC%\b200fsmouse.cpp" /Fo"%OUTDIR%\vf2fsmouse_b200.obj" /Fe"%OUTDIR%\vf2fsmouse_b200.dll" /link kernel32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%OUTDIR%\vf2fsmouse_b200.dll" exit /b 1
if /i not "%~1"=="harness" exit /b 0
cl /nologo /O2 /MT /EHsc /W4 /WX /LD /GS /DB200FSMOUSE_TEST "%SRC%\b200fsmouse.cpp" /Fo"%OUTDIR%\vf2fsmouse_b200_test.obj" /Fe"%OUTDIR%\vf2fsmouse_b200_test.dll" /link kernel32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
cl /nologo /O2 /MT /W4 /GS /D_CRT_SECURE_NO_WARNINGS "%SRC%\fullscreen_mouse_harness.c" /Fo"%OUTDIR%\fullscreen_mouse_harness.obj" /Fe"%OUTDIR%\fullscreen_mouse_harness.exe" /link user32.lib kernel32.lib /BASE:0x30000000 /DYNAMICBASE:NO || exit /b 1
if not exist "%OUTDIR%\fullscreen_mouse_harness.exe" exit /b 1
