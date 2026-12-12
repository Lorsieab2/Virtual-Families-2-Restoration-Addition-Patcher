@echo off
rem Build runtime\build\vf2savefolder_b200.dll (32-bit, static CRT, no runtime DLL dependency): the Custom Save Folder
rem companion DLL for the B200 executable, which its loader starts first of all the companion DLLs. It holds no game
rem address (it finds the executable's own import of SHGetSpecialFolderPathA by name), so there is no sites header.
rem
rem   build_b200savefolder.bat          the shipped DLL
rem   build_b200savefolder.bat test     also the test harness, save_folder_harness.exe (tests/test_vf2_save_folder.py)
rem
rem VF2_SAVEFOLDER_BUILD_DIR, when set, is the folder the files are written to instead of runtime\build.
setlocal
set ROOT=%~dp0..
set OUTDIR=%ROOT%\build
if not "%VF2_SAVEFOLDER_BUILD_DIR%"=="" set OUTDIR=%VF2_SAVEFOLDER_BUILD_DIR%
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
if exist "%OUTDIR%\vf2savefolder_b200.dll" del /q "%OUTDIR%\vf2savefolder_b200.dll"
if exist "%OUTDIR%\save_folder_harness.exe" del /q "%OUTDIR%\save_folder_harness.exe"
cl /nologo /O2 /MT /W4 /WX /LD /GS /EHsc "%ROOT%\native\b200savefolder\b200savefolder.cpp" /Fo"%OUTDIR%\vf2savefolder_b200.obj" /Fe"%OUTDIR%\vf2savefolder_b200.dll" /link kernel32.lib shell32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO
if errorlevel 1 goto failed
if not exist "%OUTDIR%\vf2savefolder_b200.dll" goto failed
if /I not "%1"=="test" goto done
cl /nologo /O2 /MT /W4 /WX /GS /EHsc "%ROOT%\native\b200savefolder\save_folder_harness.cpp" /Fo"%OUTDIR%\save_folder_harness.obj" /Fe"%OUTDIR%\save_folder_harness.exe" /link kernel32.lib shell32.lib
if errorlevel 1 goto failed
if not exist "%OUTDIR%\save_folder_harness.exe" goto failed
:done
exit /b 0
:failed
exit /b 1
