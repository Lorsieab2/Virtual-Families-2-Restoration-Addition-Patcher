@echo off
rem Build runtime\build\vf2hdart_b200.dll (32-bit, static CRT, no runtime DLL dependency): HD Upscaled Art, the
rem Picture tab's Upscaled Art style. vf2outfits_b200.dll starts it right after vf2sharp_b200.dll when it is beside it.
rem Its shaders (native\common\upscaled_art.hlsl, and the AI 4K style's edge-directed steps from sharp_picture.hlsl:
rem the picture kit's, the Fish and Plant Tycoon Fix Patcher's, byte for byte) are compiled first with the Windows
rem SDK's fxc (shader model 3, optimized) into headers the DLL includes, as the kit's own build does.
rem
rem VF2_HDART_BUILD_DIR, when set, is the folder the files are written to instead of runtime\build.
setlocal
set ROOT=%~dp0..
set OUTDIR=%ROOT%\build
if not "%VF2_HDART_BUILD_DIR%"=="" set OUTDIR=%VF2_HDART_BUILD_DIR%
if not exist "%OUTDIR%" mkdir "%OUTDIR%"
if "%VF2_VCVARS32%"=="" (
  echo Set VF2_VCVARS32 to the full path of Visual Studio's vcvars32.bat 1>&2
  exit /b 1
)
call "%VF2_VCVARS32%" >nul || exit /b 1
set "FXC=%WindowsSdkVerBinPath%x86\fxc.exe"
rem (no block here: the SDK's path holds "(x86)", whose ")" would end one)
if not exist "%FXC%" goto nofxc
set SRC=%ROOT%\native\b200hdart
set "COMMON=%ROOT%\..\native\common"
set "SHADERS=%OUTDIR%\vf2hdart_shaders"
if not exist "%SHADERS%" mkdir "%SHADERS%"
rem entry, profile, header, file (the kit's scripts\build_ftfp_upscaled_art.ps1)
for %%S in ("vs_quad vs_3_0 vs upscaled_art" "fit_rows ps_3_0 rows upscaled_art" "fit_columns ps_3_0 columns upscaled_art" "vs_draw vs_3_0 vs_draw upscaled_art" "draw_blend ps_3_0 draw_blend upscaled_art" "draw_copy ps_3_0 draw_copy upscaled_art" "center ps_3_0 center upscaled_art" "decide ps_3_0 decide upscaled_art" "apply ps_3_0 apply upscaled_art" "ed_step1 ps_3_0 ed_step1 sharp_picture" "ed_step2 ps_3_0 ed_step2 sharp_picture") do call :shader %%~S || exit /b 1
cl /nologo /O2 /MT /W4 /WX /LD /GS /I "%SHADERS%" /I "%COMMON%" "%SRC%\b200hdart.c" /Fo"%OUTDIR%\vf2hdart_b200.obj" /Fe"%OUTDIR%\vf2hdart_b200.dll" /link user32.lib kernel32.lib /DYNAMICBASE /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%OUTDIR%\vf2hdart_b200.dll" exit /b 1
exit /b 0
:shader
"%FXC%" /nologo /T %2 /E %1 /O3 /Vn g_ua_%1 /Fh "%SHADERS%\upscaled_art_%3.h" "%COMMON%\%4.hlsl" >nul
exit /b %errorlevel%
:nofxc
echo The Windows SDK's fxc.exe was not found: "%FXC%" 1>&2
exit /b 1
