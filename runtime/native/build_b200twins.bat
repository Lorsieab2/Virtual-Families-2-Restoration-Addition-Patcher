@echo off
rem Build runtime\build\vf2twins_b200.dll (32-bit, static CRT, no runtime DLL dependency): Fraternal Twins/Triplets
rem (needs Fix Vanilla Game Bugs). It holds no game address. vf2outfits_b200.dll loads it.
rem
rem VF2_TWINS_BUILD_DIR, when set, is the folder the files are written to instead of runtime\build (the tests build
rem their own copy there).
setlocal
set ROOT=%~dp0..
set OUTDIR=%ROOT%\build
if not "%VF2_TWINS_BUILD_DIR%"=="" set OUTDIR=%VF2_TWINS_BUILD_DIR%
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
cl /nologo /O2 /MT /EHsc /W4 /WX /LD /GS "%ROOT%\native\b200twins\b200twins.cpp" /Fo"%OUTDIR%\vf2twins_b200.obj" /Fe"%OUTDIR%\vf2twins_b200.dll" /link kernel32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%OUTDIR%\vf2twins_b200.dll" exit /b 1
exit /b 0
