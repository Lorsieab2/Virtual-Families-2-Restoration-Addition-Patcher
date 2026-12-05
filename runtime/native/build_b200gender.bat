@echo off
rem Build runtime\build\vf2gender_b200.dll (32-bit, static CRT, no runtime DLL dependency): the "Change Sex and Gender Presentation"
rem companion DLL for the B200 executable, loaded by the Story / Cheat Upgrades DLL. It holds no game address: it
rem finds its pinned runs in the live image (b200looks\b200looks_sites.h, gen_b200_looks_sites.py).
setlocal
set ROOT=%~dp0..
if not exist "%ROOT%\build" mkdir "%ROOT%\build"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
cl /nologo /O2 /MT /EHsc /W4 /WX /LD /GS "%ROOT%\native\b200gender\b200gender.cpp" /Fo"%ROOT%\build\vf2gender_b200.obj" /Fe"%ROOT%\build\vf2gender_b200.dll" /link kernel32.lib user32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%ROOT%\build\vf2gender_b200.dll" exit /b 1
