@echo off
rem Build runtime\build\VF2 Save Folder.dll (32-bit, static CRT): the Virtual Villagers patcher's save folder companion,
rem runtime\native\vvfp_save_folder\ copied byte for byte (data\save_folder_source.json), with the same switches as its
rem own scripts\build_vvfp_save_folder.ps1 and the Virtual Families 1 patcher's native\build_save_folder.bat. Only the
rem file name differs: the DLL finds its choice ("VF2 Save Folder.txt") and its log ("VF2 Save Folder Log.txt") beside
rem itself, named after itself.
rem
rem VF2_SAVEFOLDER_BUILD_DIR, when set, is the folder the DLL is written to instead of runtime\build.
setlocal
set ROOT=%~dp0..
set "OUTDIR=%ROOT%\build"
if not "%VF2_SAVEFOLDER_BUILD_DIR%"=="" set "OUTDIR=%VF2_SAVEFOLDER_BUILD_DIR%"
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
if exist "%OUTDIR%\VF2 Save Folder.dll" del /q "%OUTDIR%\VF2 Save Folder.dll"
cl /nologo /LD /O2 /MT /W4 /WX "%ROOT%\native\vvfp_save_folder\vvfp_save_folder.c" /Fo"%OUTDIR%\vvfp_save_folder.obj" /link /Brepro "/DEF:%ROOT%\native\vvfp_save_folder\vvfp_save_folder.def" "/OUT:%OUTDIR%\VF2 Save Folder.dll" /RELEASE kernel32.lib || exit /b 1
if not exist "%OUTDIR%\VF2 Save Folder.dll" exit /b 1
exit /b 0
