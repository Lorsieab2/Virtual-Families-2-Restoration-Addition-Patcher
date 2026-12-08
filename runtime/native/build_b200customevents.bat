@echo off
rem Build runtime\build\vf2customevents_b200.dll (32-bit, static CRT, no runtime DLL dependency):
rem the Custom Events and Content Filters companion DLL for the B200 executable. It holds no game address:
rem the executable hands it every game call (VF2CustomEventsHost); it finds the Family Tree (read only) by the
rem Last Names DLL's proven pins (b200lastnames_sites.h). Events written in the game are kept in the game's save
rem folder (Documents, shell32); gdi32 measures a list's widest row.
rem
rem   build_b200customevents.bat          the shipped DLL
rem   build_b200customevents.bat test     the harness DLL (exports B200CustomEvents_TestLoad,
rem                                       writes runtime\build\vf2customevents_b200_test.dll)
setlocal
set ROOT=%~dp0..
if not exist "%ROOT%\build" mkdir "%ROOT%\build"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
set DEFS=
set OUT=vf2customevents_b200
if /I "%1"=="test" (
  set DEFS=/DB200CUSTOMEVENTS_TEST
  set OUT=vf2customevents_b200_test
)
cl /nologo /O2 /MT /EHsc /W4 /WX %DEFS% /LD /GS "%ROOT%\native\b200customevents\b200customevents.cpp" /Fo"%ROOT%\build\%OUT%.obj" /Fe"%ROOT%\build\%OUT%.dll" /link kernel32.lib user32.lib gdi32.lib shell32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%ROOT%\build\%OUT%.dll" exit /b 1
