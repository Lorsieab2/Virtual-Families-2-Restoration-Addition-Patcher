@echo off
rem Build runtime\build\vf2story_b200.dll (32-bit, static CRT, no runtime DLL dependency):
rem the Story / Cheat Upgrades companion DLL for the B200 executable. It holds no game address:
rem the executable hands it every game call (VF2StoryHost).
rem
rem   build_b200story.bat          the shipped DLL
rem   build_b200story.bat test     the test build (/DB200STORY_TEST: no ISOLATION_AWARE wrappers,
rem                                writes runtime\build\vf2story_b200_test.dll)
setlocal
set ROOT=%~dp0..
if not exist "%ROOT%\build" mkdir "%ROOT%\build"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
set DEFS=
set OUT=vf2story_b200
if /I "%1"=="test" (
  set DEFS=/DB200STORY_TEST
  set OUT=vf2story_b200_test
)
cl /nologo /O2 /MT /EHsc /W4 /WX %DEFS% /LD /GS "%ROOT%\native\b200story\b200story.cpp" /Fo"%ROOT%\build\%OUT%.obj" /Fe"%ROOT%\build\%OUT%.dll" /link kernel32.lib user32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%ROOT%\build\%OUT%.dll" exit /b 1
