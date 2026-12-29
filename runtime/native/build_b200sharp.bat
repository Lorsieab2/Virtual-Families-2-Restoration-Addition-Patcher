@echo off
rem Build runtime\build\vf2sharp_b200.dll (32-bit, static CRT, no runtime DLL dependency): Sharp Full Screen Picture
rem (AI 4K Filter, Pixel-Sharp). vf2outfits_b200.dll loads it when it is beside it. Its shaders (native\common\
rem sharp_picture.hlsl at the repository's top: the picture kit's, the Fish and Plant Tycoon Fix Patcher's, byte for
rem byte, with sharp_picture.h) are compiled first with the Windows SDK's fxc (shader model 3, optimized) into headers
rem the DLL includes.
rem
rem   build_b200sharp.bat           the shipped DLL
rem   build_b200sharp.bat harness   also vf2sharp_b200_test.dll (the same source with B200SHARP_TEST, which adds
rem                                 exports for the tests: the last picture drawn, the mapped copy of the game to look
rem                                 at, the frame proof alone and the step-down) and sharp_picture_harness.exe, driven
rem                                 by tests\test_b200_sharp_picture.py. The harness is linked at 0x30000000, clear of
rem                                 the game's own 0x400000.
rem
rem HD Graphics (runtime\native\b200sharp\hd: the Virtual Villagers Fun Patcher's HD renderer) is compiled into the
rem same DLL: its shaders, hd_shaders.hlsl byte for byte, are compiled the way VV's build compiles them, and Virtual
rem Families' own toned-row shader (hd_vf2_shaders.hlsl) beside them.
rem
rem VF2_SHARP_BUILD_DIR, when set, is the folder the files are written to instead of runtime\build (the tests build
rem their own copy there).
setlocal
set ROOT=%~dp0..
set OUTDIR=%ROOT%\build
if not "%VF2_SHARP_BUILD_DIR%"=="" set OUTDIR=%VF2_SHARP_BUILD_DIR%
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
set "FXC=%WindowsSdkVerBinPath%x86\fxc.exe"
rem (no block here: the SDK's path holds "(x86)", whose ")" would end one)
if not exist "%FXC%" goto nofxc
set SRC=%ROOT%\native\b200sharp
set "COMMON=%ROOT%\..\native\common"
set "SHADERS=%OUTDIR%\vf2sharp_shaders"
if not exist "%SHADERS%" mkdir "%SHADERS%"
"%FXC%" /nologo /T vs_3_0 /E vs_quad /O3 /Vn g_sp_vs_quad /Fh "%SHADERS%\sharp_picture_vs_quad.h" "%COMMON%\sharp_picture.hlsl" >nul || exit /b 1
for %%E in (ed_step1 ed_step2 fit_rows fit_columns pixel_sharp) do (
    "%FXC%" /nologo /T ps_3_0 /E %%E /O3 /Vn g_sp_%%E /Fh "%SHADERS%\sharp_picture_%%E.h" "%COMMON%\sharp_picture.hlsl" >nul || exit /b 1
)
"%FXC%" /nologo /T vs_3_0 /E vs_draw /O3 /Vn g_hd_vs_draw /Fh "%SHADERS%\hd_vs_draw.h" "%SRC%\hd\hd_shaders.hlsl" >nul || exit /b 1
for %%E in (ps_tex ps_color ps_box ps_tint ps_sdl ps_ex) do (
    "%FXC%" /nologo /T ps_3_0 /E %%E /O3 /Vn g_hd_%%E /Fh "%SHADERS%\hd_%%E.h" "%SRC%\hd\hd_shaders.hlsl" >nul || exit /b 1
)
"%FXC%" /nologo /T ps_3_0 /E ps_derive /O3 /Vn g_hd_ps_derive /Fh "%SHADERS%\hd_ps_derive.h" "%SRC%\hd\hd_vf2_shaders.hlsl" >nul || exit /b 1
for %%E in (ps_soft_tex ps_soft_sdl ps_soft_ex ps_soft_tint) do (
    "%FXC%" /nologo /T ps_3_0 /E %%E /O3 /Vn g_hd_%%E /Fh "%SHADERS%\hd_%%E.h" "%SRC%\hd\hd_vf2_shaders.hlsl" >nul || exit /b 1
)
cl /nologo /O2 /MT /W4 /WX /LD /GS /I "%SHADERS%" /I "%COMMON%" /I "%SRC%" /I "%SRC%\hd" "%SRC%\b200sharp.c" /Fo"%OUTDIR%\vf2sharp_b200.obj" /Fe"%OUTDIR%\vf2sharp_b200.dll" /link user32.lib kernel32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%OUTDIR%\vf2sharp_b200.dll" exit /b 1
if /i not "%~1"=="harness" exit /b 0
cl /nologo /O2 /MT /W4 /WX /LD /GS /DB200SHARP_TEST /I "%SHADERS%" /I "%COMMON%" /I "%SRC%" /I "%SRC%\hd" "%SRC%\b200sharp.c" /Fo"%OUTDIR%\vf2sharp_b200_test.obj" /Fe"%OUTDIR%\vf2sharp_b200_test.dll" /link user32.lib kernel32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
cl /nologo /O2 /MT /W4 /GS /D_CRT_SECURE_NO_WARNINGS "%SRC%\sharp_picture_harness.c" "%SRC%\vv4k_filters.c" /Fo"%OUTDIR%\\" /Fe"%OUTDIR%\sharp_picture_harness.exe" /link user32.lib gdi32.lib kernel32.lib /BASE:0x30000000 /DYNAMICBASE:NO || exit /b 1
if not exist "%OUTDIR%\sharp_picture_harness.exe" exit /b 1
exit /b 0
:nofxc
echo The Windows SDK's fxc.exe was not found: "%FXC%" 1>&2
exit /b 1
