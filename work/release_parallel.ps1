# Run the independent release steps at the same time instead of one after another.
#
#   powershell -File work\release_parallel.ps1 -Python <python.exe> -ReleaseConfig data\vf2\build-matrix-release-bNNN.json `
#       -Worktrees C:\vf2w\bNNN-m1,C:\vf2w\bNNN-m2,C:\vf2w\bNNN-m3 -Vcvars32 <vcvars32.bat> `
#       -B200CoreExe <B200 core exe> -B201CoreExe <B201 core exe> -FsMouseCoreExe <B210 core exe> `
#       [-Workers 12] [-SkipMatrix] [-SeedsFrom <checkout>]
#
# -B200CoreExe is the B200 core (C:\vf2w\vf2\outputs\VF2-B200-matrix-core\Virtual Families 2 - B200.exe): the
# Translations sites and the room scan are pinned to it, so the limits generator takes it as --b200 (a newer core
# is refused). -FsMouseCoreExe is the core the Fullscreen Mouse and Window Restore pins were taken from (the B210
# core, outputs\VF2-B210-matrix-core\Virtual Families 2 - B210.exe); it becomes VF2_FSMOUSE_CORE_EXE, and the
# tests resolve every new matrix executable against it.
#
# -Worktrees takes any number of parts (8 since B206: C:\vf2w\b202-m1 ... b202-m8). -SeedsFrom is passed to
# work\build_matrix_parallel.ps1: each part gets the previous matrix's seed folders for its own variants from
# that checkout before it starts.
#
# Run it from the release worktree (the checkout the bundle is exported from). What runs, and why in this order:
#
#   at once:  the matrix, split over -Worktrees (work\build_matrix_parallel.ps1)
#             an early full test run here (scripts\run_tests_parallel.py --release), without the matrix: the
#               tests that need a matrix executable skip, everything else reports while the matrix builds
#             (and whatever the operator does by hand meanwhile: release notes, README, matrix manifest)
#   then:     the matrix is collected into this checkout (only now: tests glob outputs\ for matrix folders
#               and manifests, so folders arriving during the early run would be read half-copied), and
#             the release test run, --release, with VF2_KIDS_EXE and VF2_B200_MATRIX_GLOB pointing at the new
#               matrix, so the tests that need it run. This is the run the release gate reads.
#             Between the two: the patch strings (runtime\tools\gen_vf2_patch_strings.py) and the translation
#               limits (runtime\tools\gen_b200_translations_sites.py --b200 <B200 core> --limits-from <matrix>)
#               are regenerated from the new matrix and written (src\ and the work\ copies of both); commit
#               what changes.
#   last:     the companion DLLs (every runtime\native\build_b200*.bat, stats and skin included: the export ships
#               them all, and tests\test_parallel_runner.py checks the list). Last, because
#               tests\test_b200_time_controls.py, test_b200_up_to_28_children.py, test_b200_family_history.py,
#               test_b200_outfit_pictures.py, test_b200_store_refresh.py and test_b200_unicode_dll.py
#               rebuild the same runtime\build files; building the release DLLs after them means runtime\build
#               holds the build this script made on purpose.
#
# Exporting the bundle and the release gate stay manual steps after this script. It changes nothing about what
# is built: the matrix is work\build_matrix.ps1 with the same toggles, and the DLLs are the same batch files.
# Output: %TEMP%\vf2-release-parallel-<time>\ (test summaries and logs; not under outputs\, which tests read).
param(
    [Parameter(Mandatory = $true)] [string]$Python,
    [Parameter(Mandatory = $true)] [string]$ReleaseConfig,
    [Parameter(Mandatory = $true)] [string[]]$Worktrees,
    [Parameter(Mandatory = $true)] [string]$Vcvars32,
    [string]$B200CoreExe,
    [string]$B201CoreExe,
    [string]$FsMouseCoreExe,
    [string]$MatrixConfig = "data\vf2\build-matrix-toggles.json",
    [int]$Workers = 12,
    [string]$SeedsFrom,
    [switch]$SkipMatrix
)

$ErrorActionPreference = "Stop"
$Worktrees = @($Worktrees | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $root
$release = Get-Content -LiteralPath $ReleaseConfig -Raw | ConvertFrom-Json
$prefix = $release.output_prefix
$exeName = $release.exe_name
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$runDir = Join-Path ([IO.Path]::GetTempPath()) "vf2-release-parallel-$stamp"
New-Item -ItemType Directory -Path $runDir -Force | Out-Null
$ps = Join-Path $PSHOME "powershell.exe"

$env:VF2_VCVARS32 = $Vcvars32
if ($B200CoreExe) { $env:VF2_B200_CORE_EXE = $B200CoreExe }
if ($B201CoreExe) { $env:VF2_B201_CORE_EXE = $B201CoreExe }
if ($FsMouseCoreExe) { $env:VF2_FSMOUSE_CORE_EXE = $FsMouseCoreExe }

$matrix = $null
if (-not $SkipMatrix) {
    $matrixArgs = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$(Join-Path $root 'work\build_matrix_parallel.ps1')`"",
                    "-Python", "`"$Python`"", "-MatrixConfig", "`"$MatrixConfig`"", "-ReleaseConfig", "`"$ReleaseConfig`"",
                    "-Worktrees", "`"$($Worktrees -join ',')`"")
    if ($SeedsFrom) { $matrixArgs += @("-SeedsFrom", "`"$SeedsFrom`"") }
    $matrix = Start-Process $ps -ArgumentList $matrixArgs -WorkingDirectory $root -PassThru -NoNewWindow `
        -RedirectStandardOutput (Join-Path $runDir "matrix.log") -RedirectStandardError (Join-Path $runDir "matrix.err.log")
    $null = $matrix.Handle      # keeps the handle open, or ExitCode is empty after the process exits
    Write-Host "matrix: started (log $runDir\matrix.log)"
}

# The early run: no matrix yet, so the tests that need one skip rather than read a half-built folder.
$saved = @{ kids = $env:VF2_KIDS_EXE; glob = $env:VF2_B200_MATRIX_GLOB; refresh = $env:VF2_REFRESH_EXE; unicode = $env:VF2_UNICODE_EXE; outfits = $env:VF2_OUTFITS_EXE }
Remove-Item Env:VF2_KIDS_EXE, Env:VF2_B200_MATRIX_GLOB, Env:VF2_REFRESH_EXE, Env:VF2_UNICODE_EXE, Env:VF2_OUTFITS_EXE -ErrorAction SilentlyContinue
& $Python scripts\run_tests_parallel.py --release --workers $Workers --out (Join-Path $runDir "tests-early")
$early = $LASTEXITCODE
Write-Host "early test run: exit $early"

if ($matrix) {
    $matrix.WaitForExit()
    if ($matrix.ExitCode -ne 0) { throw "The matrix failed (exit $($matrix.ExitCode)); see $runDir\matrix.log and matrix.err.log." }
    # Collected only now, after the early run: tests here glob outputs\ for matrix folders and the newest
    # manifest, so folders arriving mid-run would be read half-copied.
    & $ps -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root "work\build_matrix_parallel.ps1") -Python $Python `
        -MatrixConfig $MatrixConfig -ReleaseConfig $ReleaseConfig -Worktrees ($Worktrees -join ',') -CollectOnly -CollectInto $root
    if ($LASTEXITCODE -ne 0) { throw "Collecting the matrix failed." }
    Write-Host "matrix: built and collected"
}
$env:VF2_KIDS_EXE = Join-Path $root "outputs\$prefix-core\$exeName"
$env:VF2_B200_MATRIX_GLOB = Join-Path $root "outputs\$prefix-*\*.exe"
# The R Refreshes the Store tests run the new core executable's own .vf2rfsh loader and .vf2flea byte.
$env:VF2_REFRESH_EXE = $env:VF2_KIDS_EXE
# The Unicode text tests run the DLL's resolver and hooks over the new core executable.
$env:VF2_UNICODE_EXE = $env:VF2_KIDS_EXE
# The outfit pictures tests check that the new core executable's own loader starts vf2outfits_b200.dll.
$env:VF2_OUTFITS_EXE = $env:VF2_KIDS_EXE
if (-not (Test-Path -LiteralPath $env:VF2_KIDS_EXE)) { throw "No core executable at $env:VF2_KIDS_EXE" }
# The patch strings and the translation limits from the new matrix. The limits generator proves its sites on the
# B200 core (a newer core is refused), so it needs -B200CoreExe.
if (-not $B200CoreExe) { throw "-B200CoreExe is needed: the translation limits are proved on the B200 core." }
$matrixExes = @(Get-ChildItem (Join-Path $root "outputs") -Directory -Filter "$prefix-*" |
    ForEach-Object { Get-ChildItem $_.FullName -Filter *.exe } | ForEach-Object { $_.FullName })
& $Python runtime\tools\gen_vf2_patch_strings.py --vanilla (Join-Path $root "work\vanilla_runtime_payload\Virtual Families 2.exe") `
    --exes $matrixExes --write
if ($LASTEXITCODE -ne 0) { throw "gen_vf2_patch_strings.py failed." }
& $Python runtime\tools\gen_b200_translations_sites.py --b200 $B200CoreExe --limits-from $matrixExes --write
if ($LASTEXITCODE -ne 0) { throw "gen_b200_translations_sites.py failed." }
# work\ holds copies of both files (the export and its tests read them there; the parity test compares them)
foreach ($name in @("vf2_patch_strings.json", "vf2_translation_limits.json")) {
    Copy-Item -LiteralPath (Join-Path $root "src\$name") -Destination (Join-Path $root "work\$name") -Force
}
& $Python scripts\run_tests_parallel.py --release --workers $Workers --out (Join-Path $runDir "tests-release")
$gate = $LASTEXITCODE
if ($null -ne $saved.kids) { $env:VF2_KIDS_EXE = $saved.kids }
if ($null -ne $saved.glob) { $env:VF2_B200_MATRIX_GLOB = $saved.glob }
if ($null -ne $saved.refresh) { $env:VF2_REFRESH_EXE = $saved.refresh } else { Remove-Item Env:VF2_REFRESH_EXE -ErrorAction SilentlyContinue }
if ($null -ne $saved.unicode) { $env:VF2_UNICODE_EXE = $saved.unicode } else { Remove-Item Env:VF2_UNICODE_EXE -ErrorAction SilentlyContinue }
if ($null -ne $saved.outfits) { $env:VF2_OUTFITS_EXE = $saved.outfits } else { Remove-Item Env:VF2_OUTFITS_EXE -ErrorAction SilentlyContinue }
if ($gate -ne 0) { throw "The release test run still fails alone; see $runDir\tests-release\summary.txt. DLLs not built." }

foreach ($bat in @("build_b200time.bat", "build_b200kids.bat", "build_b200history.bat", "build_b200moneyevents.bat", "build_b200outfits.bat", "build_b200refresh.bat", "build_b200unicode.bat", "build_b200titlebox.bat", "build_b200tr.bat", "build_b200gamelog.bat", "build_save_folder.bat", "build_b200revive.bat", "build_b200lastnames.bat", "build_b200numbers.bat", "build_b200winrestore.bat", "build_b200fsmouse.bat", "build_b200sharp.bat", "build_b200slots.bat", "build_b200customevents.bat", "build_b200stats.bat", "build_b200skin.bat", "build_b200story.bat", "build_b200ball.bat", "build_b200details.bat", "build_b200mailhint.bat", "build_b200custom.bat", "build_b200likes.bat", "build_b200twins.bat", "build_b200gender.bat", "build_b200origlook.bat", "build_b200upgrades.bat", "build_b200layers.bat", "build_b200freeplace.bat")) {
    & cmd.exe /d /c "`"$(Join-Path $root "runtime\native\$bat")`"" > (Join-Path $runDir "$bat.log") 2>&1
    if ($LASTEXITCODE -ne 0) { throw "$bat failed; see $runDir\$bat.log" }
}
# Copy and Paste in Text Boxes: the Unicode text source built a second time (vf2clip_b200.dll)
& cmd.exe /d /c "`"$(Join-Path $root "runtime\native\build_b200unicode.bat")`" clip" > (Join-Path $runDir "build_b200clip.log") 2>&1
if ($LASTEXITCODE -ne 0) { throw "build_b200unicode.bat clip failed; see $runDir\build_b200clip.log" }
Get-ChildItem (Join-Path $root "runtime\build") -Filter "*.dll" |
    ForEach-Object { "{0}  {1}" -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash, $_.Name } |
    Tee-Object -FilePath (Join-Path $runDir "dlls.txt")
Write-Host "Done. Early run exit $early; release run passed; DLLs built. Next: export the bundle and run the release gate."
