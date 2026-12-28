@echo off
rem Build runtime\build\vf2likes_b200.dll (32-bit, static CRT, no runtime DLL dependency): Custom Stuff: Your Own Likes
rem and Dislikes (needs Fix Vanilla Game Bugs). It holds no game address. vf2outfits_b200.dll loads it.
rem
rem   build_b200likes.bat           the shipped DLL
rem   build_b200likes.bat harness   and custom_likes_harness.exe, a stand-in game that rolls, renames and shows people,
rem                                 driven by tests\test_custom_likes.py
rem
rem VF2_CUSTOM_BUILD_DIR, when set, is the folder the files are written to instead of runtime\build (the tests
rem build their own copy there).
setlocal
set ROOT=%~dp0..
set OUTDIR=%ROOT%\build
if not "%VF2_CUSTOM_BUILD_DIR%"=="" set OUTDIR=%VF2_CUSTOM_BUILD_DIR%
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
cl /nologo /O2 /MT /EHsc /W4 /WX /LD /GS "%ROOT%\native\b200likes\b200likes.cpp" /Fo"%OUTDIR%\vf2likes_b200.obj" /Fe"%OUTDIR%\vf2likes_b200.dll" /link kernel32.lib user32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%OUTDIR%\vf2likes_b200.dll" exit /b 1
if /I not "%1"=="harness" exit /b 0
cl /nologo /DCL_VF2 /O2 /MT /EHsc /W4 /WX /GS /D_CRT_SECURE_NO_WARNINGS "%ROOT%\native\shared\custom_likes_harness.cpp" /Fo"%OUTDIR%\custom_likes_harness.obj" /Fe"%OUTDIR%\custom_likes_harness.exe" /link kernel32.lib user32.lib || exit /b 1
if not exist "%OUTDIR%\custom_likes_harness.exe" exit /b 1
exit /b 0
