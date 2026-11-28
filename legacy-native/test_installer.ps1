# Hyrule HUD Suite for Longshot: installer and connection tests, on throwaway copies of Longshot's nx2\ and host\ only.
#   powershell -NoProfile -ExecutionPolicy Bypass -File tests\test_installer.ps1 -Work <empty scratch folder> -Longshot <clone>
# The clone is only read (git archive). Needs the new and the 1.1-preview package ZIPs (dist-longshot3\, dist\).
param([Parameter(Mandatory)] [string]$Work, [Parameter(Mandatory)] [string]$Longshot, [string]$Python = 'python')
$ErrorActionPreference = 'Stop'
$native = Split-Path -Parent $PSScriptRoot
$fail = 0; $pass = 0
function Ok([bool]$cond, [string]$what) {
    if ($cond) { $script:pass++; Write-Host "  ok   $what" -ForegroundColor Green }
    else { $script:fail++; Write-Host "  FAIL $what" -ForegroundColor Red }
}
function Sha([string]$p) { (Get-FileHash -Algorithm SHA256 -LiteralPath $p).Hash }
function Tree([string]$ref) {
    $d = Join-Path $Work $ref
    if (Test-Path $d) { Remove-Item -Recurse -Force $d }
    New-Item -ItemType Directory -Force $d | Out-Null
    $zip = Join-Path $Work ("$ref.zip")
    if (-not (Test-Path $zip)) { & git -C $Longshot archive --format=zip -o $zip $ref nx2 host }
    Expand-Archive -LiteralPath $zip -DestinationPath $d
    return $d
}
function Unzip([string]$zipDir, [string]$to) {
    New-Item -ItemType Directory -Force $to | Out-Null
    foreach ($z in Get-ChildItem -LiteralPath $zipDir -Filter '*.zip') { Expand-Archive -Force -LiteralPath $z.FullName -DestinationPath $to }
}
$env:HHS_HOME = Join-Path $Work 'home'
$store = Join-Path $env:HHS_HOME 'installed'
$game = Join-Path $Work 'game'; New-Item -ItemType Directory -Force (Join-Path $game 'bin') | Out-Null
Set-Content (Join-Path $game 'longshot_version.txt') 'version=v3.0.0'
$new = Join-Path $Work 'pkgs'; $old = Join-Path $Work 'old'
Unzip (Join-Path $native 'dist-longshot3') $new; Unzip (Join-Path $native 'dist') $old
function Inst([string]$pkgDir, [string]$root, [switch]$Un, [switch]$OldPkg) {
    $ps = Join-Path $pkgDir 'hhs\install.ps1'
    if (-not (Test-Path $ps)) { $ps = Join-Path $pkgDir 'install.ps1' }   # (a remembered copy in the store)
    $a = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $ps, '-Longshot', $root, '-Store', $store, '-Force', '-GameFolder', $game)
    if (-not $OldPkg) { $a += '-Quiet' }
    if ($Un) { $a += '-Uninstall' }
    $out = & powershell @a 2>&1 | Out-String
    return @{ Code = $LASTEXITCODE; Out = $out }
}
function P([string]$name) { Join-Path $new $name }
. (Join-Path $native 'src\package\hhs-longshot.ps1')
$rupeeCO = P 'Always-On Rupee Counter v1.2 - Current Only (Longshot)'
$rupeeCM = P 'Always-On Rupee Counter v1.2 - Current & Max (Longshot)'
$time12 = P 'HUD of Time v1.4 - 12 Hour (Longshot)'
$armoryPS = P 'Hyrule Armory v1.1 (PlayStation) (Longshot)'
$armoryX = P 'Hyrule Armory v1.1 (Xbox) (Longshot)'
$sync = P 'Hyrule Armory Sync v1.1 (Longshot)'
function Count([string]$file, [string]$text) { ([regex]::Matches((Get-Content -Raw -LiteralPath $file), [regex]::Escape($text))).Count }
function PyWrapped([string]$root) {   # (the real oot_patches.py imported, with the block: is patch_file the suite's wrapper?)
    $code = "import sys; sys.path.insert(0, r'$root\nx2'); import oot_patches as o; print(getattr(o.patch_file, '_hhs_wrapped', False))"
    return ((& $Python -I -c $code 2>&1) | Out-String).Trim()
}

Write-Host '== T1 Longshot v3.0.0: four mods, one after another'
$v3 = Tree 'v3.0.0'
$up = @{ op = Sha "$v3\nx2\oot_patches.py"; ui = Sha "$v3\host\hos_wide_ui.c" }
# a hard link elsewhere to the upstream oot_patches.py (as the Launcher's reuse of an unchanged part can make)
$link = Join-Path $Work 'linked_oot_patches.py'
cmd /c mklink /H "$link" "$v3\nx2\oot_patches.py" | Out-Null
foreach ($p in $rupeeCO, $time12, $armoryPS, $sync) { $r = Inst $p $v3; Ok ($r.Code -eq 0) ("install " + (Split-Path -Leaf $p)) ; if ($r.Code) { Write-Host $r.Out } }
Ok ((Count "$v3\nx2\oot_patches.py" $HhsBegin) -eq 1) 'oot_patches.py has the block once'
Ok ((Count "$v3\host\hos_wide_ui.c" $HhsBegin) -eq 1) 'hos_wide_ui.c has the block once'
Ok ((Sha $link) -eq $up.op) 'a hard link to the shipped oot_patches.py is unchanged'
$sites = @(Get-ChildItem "$v3\nx2\hhs_sites" -Filter *.json | ForEach-Object Name | Sort-Object)
Ok ($null -eq (Compare-Object $sites @('armory-sync.json', 'armory.json', 'rupee.json', 'time.json'))) "site files: $($sites -join ',')"
Ok (Test-Path "$v3\host\hhs_sync.c") 'hhs_sync.c copied'
Ok ((Hhs-Check $v3).Ok -and (Hhs-Check $v3).State -eq 'connected') 'Hhs-Check: compatible, connected'
Ok ((PyWrapped $v3) -eq 'True') 'Python: oot_patches.patch_file is the suite''s wrapper'
Ok (Test-Path (Join-Path $game 'mods\Hyrule Armory')) 'Armory RomFS copied into the game folder''s mods'
Ok (Test-Path "$v3\nx2\hhs_sites\time.regen.txt") 'HUD of Time: its data is made on the next build (regen token)'
$plate = "$v3\host\hhs_time_plate_gen.h"
Ok ((Test-Path $plate) -and (Get-Content -Raw $plate).Contains('HHS_PLACEHOLDER')) 'HUD of Time: placeholder plate header in place (no data yet)'
Ok ((Get-Content -Raw "$v3\host\hhs_time.c") -notmatch '__has_include\("hhs_time_plate_gen.h"\)') 'hhs_time.c includes the plate header always'
# (a build made the real data: a reinstall keeps it and writes no new token)
Set-Content -Encoding ASCII $plate '#define HHS_TIME_PLATE_READY 1'
$tok = Get-Content -Raw "$v3\nx2\hhs_sites\time.regen.txt"
$r = Inst $time12 $v3; Ok ($r.Code -eq 0) 'reinstall HUD of Time over real data'
Ok ((Get-Content -Raw $plate).Trim() -eq '#define HHS_TIME_PLATE_READY 1') 'real plate data kept'
Ok ((Get-Content -Raw "$v3\nx2\hhs_sites\time.regen.txt") -eq $tok) 'token unchanged'

Write-Host '== T2 install again: nothing changes'
$before = Get-ChildItem -Recurse -File $v3 | ForEach-Object { $_.FullName + '=' + (Sha $_.FullName) }
$r = Inst $sync $v3; Ok ($r.Code -eq 0) 'install Sync again'
$after = Get-ChildItem -Recurse -File $v3 | ForEach-Object { $_.FullName + '=' + (Sha $_.FullName) }
Ok (($before -join "`n") -eq ($after -join "`n")) 'every file the same'

Write-Host '== T3 variant switch and edition switch'
$r = Inst $rupeeCM $v3; Ok ($r.Code -eq 0) 'install Rupee Current & Max'
Ok ((Get-Content -Raw "$v3\host\hhs_rupee_config.h") -match 'HHS_RUPEE_SHOW_MAX 1') 'Current & Max config in place'
Ok (@(Get-ChildItem $store -Directory).Count -eq 4) 'still four remembered mods'
$r = Inst $armoryX $v3; Ok ($r.Code -eq 0) 'install Armory Xbox'
Ok ((Get-Content -Raw "$v3\host\hhs_armory_config.h") -match 'Xbox') 'Xbox edition config in place'

Write-Host '== T4 uninstall one mod'
$r = Inst $time12 $v3 -Un; Ok ($r.Code -eq 0) 'uninstall HUD of Time'
Ok (-not (Test-Path "$v3\host\hhs_time.c") -and -not (Test-Path "$v3\nx2\hhs_sites\time.json")) 'its files gone'
Ok (-not (Test-Path "$v3\nx2\hhs_sites\time.regen.txt")) 'its regen token gone'
Ok ((Test-Path "$v3\host\hhs_rupee.c") -and (Test-Path "$v3\host\hhs_sync.c")) 'the others stay'
Ok ((Count "$v3\nx2\oot_patches.py" $HhsBegin) -eq 1) 'connection still once'

Write-Host '== T5 uninstall the rest: Longshot''s files as shipped'
foreach ($p in $rupeeCM, $armoryX, $sync) { $r = Inst $p $v3 -Un; Ok ($r.Code -eq 0) ("uninstall " + (Split-Path -Leaf $p)) }
Ok ((Sha "$v3\nx2\oot_patches.py") -eq $up.op) 'oot_patches.py byte-identical to v3.0.0'
Ok ((Sha "$v3\host\hos_wide_ui.c") -eq $up.ui) 'hos_wide_ui.c byte-identical to v3.0.0'
Ok (-not (Get-ChildItem -Recurse "$v3" -Filter 'hhs*')) 'no hhs files left'
Ok (-not (Test-Path (Join-Path $game 'mods\Hyrule Armory'))) 'Armory RomFS removed'
Ok ((PyWrapped $v3) -eq 'False') 'Python: patch_file is Longshot''s own again'

Write-Host '== T6 aa95d35 with a 1.1-preview (core 5) install: migrated'
$a = Tree 'aa95d35'
$upA = @{ op = Sha "$a\nx2\oot_patches.py"; ui = Sha "$a\host\hos_wide_ui.c" }
Remove-Item -Recurse -Force $store -ErrorAction SilentlyContinue
$r = Inst (Join-Path $old 'Always-On Rupee Counter v1.1 - Current Only (Longshot)') $a -OldPkg
Ok ($r.Code -eq 0 -and (Count "$a\nx2\oot_patches.py" 'import hhs_patches') -eq 2) 'the 1.1-preview installer made its core 5 lines'
$r = Inst $time12 $a; Ok ($r.Code -eq 0) 'install HUD of Time 2.0 over it'
Ok ((Count "$a\nx2\oot_patches.py" "Hyrule HUD Suite's sites") -eq 0) 'core 5 lines taken out'
Ok ((Count "$a\nx2\oot_patches.py" $HhsBegin) -eq 1 -and (Count "$a\host\hos_wide_ui.c" 'float hos_wide_ui_side_shift') -eq 1) 'one connection, one accessor'
Ok ((Get-Content "$a\nx2\hhs_patches.py" -TotalCount 1) -match 'core 7') 'the newest core (7) won over the remembered core 5 package'
Ok ((PyWrapped $a) -eq 'True') 'Python: wrapped on aa95d35'
foreach ($p in @($rupeeCO, $time12)) { $r = Inst $p $a -Un }   # (the 2.0 packages' Uninstall.cmd; a remembered copy only reinstalls)
Ok ((Sha "$a\nx2\oot_patches.py") -eq $upA.op -and (Sha "$a\host\hos_wide_ui.c") -eq $upA.ui) 'after uninstalling both: aa95d35 files as shipped'

Write-Host '== T7 Longshot v2.1.0: refused, untouched'
$v2 = Tree 'v2.1.0'
$h2 = Get-ChildItem -Recurse -File $v2 | ForEach-Object { Sha $_.FullName }
Remove-Item -Recurse -Force $store -ErrorAction SilentlyContinue
$r = Inst $rupeeCO $v2
Ok ($r.Code -ne 0) 'install stops'
Ok ($r.Out -match 'changed where the suite connects' -and $r.Out -match 'still builds and plays') 'plain message'
Ok ((@(Get-ChildItem -Recurse -File $v2 | ForEach-Object { Sha $_.FullName }) -join ',') -eq ($h2 -join ',')) 'every v2.1.0 file unchanged'
Ok (-not (Test-Path (Join-Path $store 'rupee'))) 'nothing remembered'
Ok ((Get-Content -Raw (Join-Path $env:HHS_HOME 'diagnostics.log')) -match 'NOT compatible') 'the reason is in diagnostics.log'

Write-Host '== T8 Longshot main (after 3.0.0): accepted with no new package'
$m = Tree 'main'
$r = Inst $sync $m; Ok ($r.Code -eq 0) 'install Sync into main'
Ok ((PyWrapped $m) -eq 'True') 'Python: wrapped on main'

Write-Host '== T9 two versions at once (v2.1.0 and v3.0.0 side by side): only the compatible one changes'
$both = Join-Path $Work 'both'; New-Item -ItemType Directory -Force $both | Out-Null
Move-Item $v2 (Join-Path $both 'v2.1.0'); $v3b = Tree 'v3.0.0'; Move-Item $v3b (Join-Path $both 'v3.0.0')
$h2 = Get-ChildItem -Recurse -File (Join-Path $both 'v2.1.0') | ForEach-Object { Sha $_.FullName }
$r = Inst $rupeeCO $both
Ok ($r.Code -eq 0) 'install succeeds'
Ok ($r.Out -match 'Not installed into Longshot') 'the incompatible one is named'
Ok ((Hhs-Check (Join-Path $both 'v3.0.0')).State -eq 'connected') 'v3.0.0 connected'
Ok ((@(Get-ChildItem -Recurse -File (Join-Path $both 'v2.1.0') | ForEach-Object { Sha $_.FullName }) -join ',') -eq ($h2 -join ',')) 'v2.1.0 unchanged'

Write-Host '== T10 a changed connection point in a future Longshot: refused before any change'
$f = Tree 'v3.0.0'
$t = [IO.File]::ReadAllText("$f\nx2\oot_patches.py").Replace('def report(paths, counts, protect_hearts=False):', 'def report(paths, counts, protect_hearts=False, extra=None):')
[IO.File]::WriteAllText("$f\nx2\oot_patches.py", $t)
$hf = Get-ChildItem -Recurse -File $f | ForEach-Object { Sha $_.FullName }
Remove-Item -Recurse -Force $store -ErrorAction SilentlyContinue
$r = Inst $rupeeCO $f
Ok ($r.Code -ne 0 -and $r.Out -match 'report\(paths, counts, protect_hearts=False\)') 'stops, naming the changed function'
Ok ((@(Get-ChildItem -Recurse -File $f | ForEach-Object { Sha $_.FullName }) -join ',') -eq ($hf -join ',')) 'nothing changed'

Write-Host ''
Write-Host "$pass passed, $fail failed" -ForegroundColor $(if ($fail) { 'Red' } else { 'Green' })
exit $fail
