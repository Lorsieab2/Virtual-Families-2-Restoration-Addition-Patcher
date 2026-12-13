@echo off
rem Build runtime\build\vf2upgrades_b200.dll (32-bit, static CRT, no runtime DLL dependency): the "Details Screen
rem Upgrades" companion DLL for the B200 executable, loaded by vf2outfits_b200.dll (Fix Vanilla Game Bugs). It holds
rem no game address: it finds its pinned runs in the live image (b200upgrades\b200upgrades_sites.h, written by
rem runtime\tools\gen_b200_upgrades_sites.py, and the family's b200looks\b200looks_sites.h).
rem
rem   build_b200upgrades.bat          the shipped DLL
rem   build_b200upgrades.bat test     also the test build and its harness (tests/test_b200_details_upgrades.py)
setlocal
set ROOT=%~dp0..
if not exist "%ROOT%\build" mkdir "%ROOT%\build"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
rem The upgrade-row icons (b200upgrades\b200upgrades.rc: the Virtual Villagers patcher's, byte for byte)
rc /nologo /i "%ROOT%\native\b200upgrades" /fo"%ROOT%\build\vf2upgrades_b200.res" "%ROOT%\native\b200upgrades\b200upgrades.rc" || exit /b 1
cl /nologo /O2 /MT /EHsc /W4 /WX /LD /GS "%ROOT%\native\b200upgrades\b200upgrades.cpp" "%ROOT%\build\vf2upgrades_b200.res" /Fo"%ROOT%\build\vf2upgrades_b200.obj" /Fe"%ROOT%\build\vf2upgrades_b200.dll" /link kernel32.lib user32.lib gdi32.lib gdiplus.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%ROOT%\build\vf2upgrades_b200.dll" exit /b 1
rem Head Look (vf2headlook_b200.dll: Change Appearance's Auto / Young / Old head), started by and shipped with the DLL
rem above; its pins are b200headlook\b200headlook_sites.h (runtime\tools\gen_b200_headlook_sites.py).
cl /nologo /O2 /MT /EHsc /W4 /WX /LD /GS "%ROOT%\native\b200headlook\b200headlook.cpp" /Fo"%ROOT%\build\vf2headlook_b200.obj" /Fe"%ROOT%\build\vf2headlook_b200.dll" /link kernel32.lib user32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%ROOT%\build\vf2headlook_b200.dll" exit /b 1
if /I "%1"=="test" (
  cl /nologo /O2 /MT /EHsc /W4 /WX /LD /GS /DB200UPGRADES_TEST "%ROOT%\native\b200upgrades\b200upgrades.cpp" "%ROOT%\build\vf2upgrades_b200.res" /Fo"%ROOT%\build\vf2upgrades_test.obj" /Fe"%ROOT%\build\vf2upgrades_test.dll" /link kernel32.lib user32.lib gdi32.lib gdiplus.lib /SAFESEH:NO || exit /b 1
  cl /nologo /O2 /MT /EHsc /W4 /WX "%ROOT%\native\b200upgrades\upgrades_harness.cpp" /Fo"%ROOT%\build\vf2upgrades_harness.obj" /Fe"%ROOT%\build\vf2upgrades_harness.exe" /link kernel32.lib || exit /b 1
  if not exist "%ROOT%\build\vf2upgrades_harness.exe" exit /b 1
)
exit /b 0
