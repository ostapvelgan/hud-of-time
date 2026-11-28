# Hyrule HUD Suite for Longshot: installer (shared by every suite mod package). Started by "Install.cmd" / "Uninstall.cmd".
#
# Adds this package's mod to Longshot's sources, so Longshot's own build compiles it into the game:
#   - finds every Longshot source folder (one per installed Longshot version): the Launcher's toolchains (installed or
#     portable), a builder without the launcher, folders named before, or the folder given with -Longshot
#   - checks each one's connection points by what its files contain (hhs-longshot.ps1 Hhs-Check), not by its version
#     number: a folder that passes gets every remembered suite mod and the suite's connection; one that does not is left
#     exactly as it was, and the reason is shown and written to %LOCALAPPDATA%\HyruleHUDSuite\diagnostics.log
#   - copies RomFS files, if the package has any, into the game folder's mods folder
# Nothing is downloaded and no administrator rights are needed. Uninstall.cmd removes this mod again; removing the last suite
# mod also takes the suite's connection out, leaving Longshot's files as it shipped them.
param([string]$Longshot = '', [string]$GameFolder = '', [switch]$Uninstall, [switch]$Force, [string]$Store = '', [switch]$Quiet)
# (-Force: skip the running-game check; -Store: another place for the remembered mods; -Quiet: no prompts. For testing and
#  for "Rebuild Longshot", which restores the remembered mods through this script)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $here 'hhs-longshot.ps1')
$mod = Get-Content -Raw -Encoding UTF8 (Join-Path $here 'mod.json') | ConvertFrom-Json
trap { Write-Host ''; Write-Host ('  ' + $_.Exception.Message) -ForegroundColor Red; Write-Host ''; Hhs-Log ("stopped: " + $_.Exception.Message); exit 1 }

Hhs-Say ''
Hhs-Say "Hyrule HUD Suite for Longshot: $($mod.name)" 'Cyan'
if (-not $Force -and (Hhs-LongshotRunning)) { throw 'Longshot is running. Quit the game first, then run this again.' }

# ---- where Longshot's sources are -------------------------------------------------------------------------------------
$suite = if ($Store) { Split-Path -Parent $Store } else { $HhsHome }
$known = Join-Path $suite 'longshot-folders.txt'
function Remember([string]$folder) {
    New-Item -ItemType Directory -Force -Path $suite | Out-Null
    $have = @(if (Test-Path $known) { Get-Content $known })
    if ($have -notcontains $folder) { Add-Content -Encoding UTF8 -Path $known -Value $folder }
}
$named = @(if (Test-Path $known) { Get-Content $known | Where-Object { $_ } })
$search = @()
if ($Longshot) { $search += $Longshot }
else {
    $search += @(Hhs-LauncherHomes $named | ForEach-Object { Join-Path $_ 'toolchains' })
    $search += (Join-Path $env:LOCALAPPDATA 'LongshotBuilder')
    $search += $named
}
$roots = @(Hhs-FindRoots $search)
if ($Longshot -and $roots) { Remember $Longshot }
while (-not $roots) {
    if ($Quiet) { throw 'No Longshot sources were found.' }
    Hhs-Say ''
    Hhs-Say "Longshot's files were not found in the Longshot Launcher's usual place." 'Yellow'
    Hhs-Say 'Installed Longshot with the Longshot Launcher? Build the game there once (until Play works), then run this again.' 'Yellow'
    Hhs-Say 'A portable launcher, or Longshot built from source? Paste its folder here (for a portable launcher: the folder' 'Yellow'
    Hhs-Say 'with LongshotLauncher.exe), then press Enter. Just Enter cancels.' 'Yellow'
    $answer = (Read-Host 'Longshot folder').Trim().Trim('"')
    if (-not $answer) { throw 'Cancelled: nothing was installed.' }
    $roots = @(Hhs-FindRoots @($answer, (Join-Path $answer 'LongshotLauncher-data\toolchains')))
    if ($roots) { Remember $answer; Hhs-Say '  Found. Remembered for next time.' 'Green' }
    else { Hhs-Say "  No Longshot files in $answer." 'Red' }
}

# ---- every folder checked first: nothing is changed in one that fails --------------------------------------------------
$checks = @{}
foreach ($root in $roots) {
    $c = Hhs-Check $root
    $checks[$root] = $c
    Hhs-Log ("check $root | Longshot $($c.Version) | $($c.Signature) | state $($c.State) | " +
             $(if ($c.Ok) { 'compatible' } else { 'NOT compatible: ' + ($c.Problems -join '; ') }) + " | package $($mod.name) core $($mod.core)")
}
$good = @($roots | Where-Object { $checks[$_].Ok })
$bad = @($roots | Where-Object { -not $checks[$_].Ok })

# ---- the remembered mods: %LOCALAPPDATA%\HyruleHUDSuite\installed\<family>\ ------------------------------------------
# Every install keeps a copy of its package there (a variant replaces the other variant of the same mod), and every run
# puts ALL remembered mods into every compatible Longshot version found. So after a Longshot update, one run of any
# Install.cmd (or "Reinstall Hyrule HUD Suite.cmd", or Rebuild Longshot) brings every installed mod back; then one build.
$store = if ($Store) { $Store } else { Join-Path $HhsHome 'installed' }
$mine = Join-Path $store $mod.family
$previous = $null
if (Test-Path (Join-Path $mine 'mod.json')) { $previous = Get-Content -Raw -Encoding UTF8 (Join-Path $mine 'mod.json') | ConvertFrom-Json }
if ($here -ne (Join-Path $mine 'hhs') -and $here -ne $mine) {   # (a run from the store itself only reinstalls)
    if ($Uninstall) {
        if (Test-Path $mine) { Remove-Item -Recurse -Force -Confirm:$false $mine }
    } elseif ($good) {   # (remembered only when it could go somewhere)
        if (Test-Path $mine) { Remove-Item -Recurse -Force -Confirm:$false $mine }
        New-Item -ItemType Directory -Force -Path $mine | Out-Null
        Copy-Item -Recurse -Force (Join-Path $here '*') $mine
    }
}
$remembered = @(Get-ChildItem -Directory $store -ErrorAction SilentlyContinue | Where-Object { Test-Path (Join-Path $_.FullName 'mod.json') })
$again = Join-Path (Split-Path -Parent $store) 'Reinstall Hyrule HUD Suite.cmd'
if ($remembered) {
    $first = $remembered[0].FullName
    Set-Content -Encoding ASCII -Path $again -Value @(
        '@echo off', 'rem Puts every installed Hyrule HUD Suite mod back into Longshot (after a Longshot update), then build once.',
        "powershell -NoProfile -ExecutionPolicy Bypass -File `"$first\install.ps1`" %*", 'echo.', 'pause')
} elseif (Test-Path $again) { Remove-Item -Force -Confirm:$false $again }

function Manifest([string]$dir) { return Get-Content -Raw -Encoding UTF8 (Join-Path $dir 'mod.json') | ConvertFrom-Json }
$allFiles = @()   # (every suite file any remembered package brings: what this run may write)
foreach ($r in $remembered) { $allFiles += @((Manifest $r.FullName).files) }

# ---- into every compatible folder ---------------------------------------------------------------------------------
foreach ($root in $roots) {
    $c = $checks[$root]
    # this mod's own files come out of every folder on uninstall (they are ours, whatever the folder's state)
    if ($Uninstall) {
        foreach ($f in $mod.files) { $p = Join-Path $root $f; if (Test-Path -LiteralPath $p) { Remove-Item -Force -Confirm:$false -LiteralPath $p } }
        foreach ($f in @("nx2\hhs_sites\$($mod.family).regen.txt")) { $p = Join-Path $root $f; if (Test-Path -LiteralPath $p) { Remove-Item -Force -LiteralPath $p } }
        Hhs-Say "  $($mod.name) removed from $root" 'Yellow'
    }
    if (-not $c.Ok) { continue }
    if (-not $remembered) {   # (the last suite mod went: the connection and the shared core go too)
        Hhs-Disconnect $root
        $core = if ($previous -and $previous.core_files) { @($previous.core_files) } else { @($mod.core_files) }
        foreach ($f in $core) { $p = Join-Path $root $f; if (Test-Path -LiteralPath $p) { Remove-Item -Force -LiteralPath $p } }
        $sitesDir = Join-Path $root 'nx2\hhs_sites'
        if ((Test-Path $sitesDir) -and -not (Get-ChildItem -LiteralPath $sitesDir -Force)) { Remove-Item -LiteralPath $sitesDir }
        Get-ChildItem -LiteralPath (Join-Path $root 'nx2\__pycache__') -Filter "hhs_*.pyc" -ErrorAction SilentlyContinue | Remove-Item -Force
        Hhs-Say "  the Hyrule HUD Suite connection was taken out of $root (no suite mods left)" 'Yellow'
        Hhs-Log "disconnected $root"
        continue
    }
    # a newer package of this mod dropped some files: those go (never a file another remembered package brings)
    if ($previous -and -not $Uninstall) {
        foreach ($f in @($previous.files)) {
            if (@($mod.files) -notcontains $f -and $allFiles -notcontains $f) {
                $p = Join-Path $root $f; if (Test-Path -LiteralPath $p) { Remove-Item -Force -LiteralPath $p }
            }
        }
    }
    $newest = $null; $newestCore = -1
    foreach ($r in $remembered) {
        $src = Join-Path $r.FullName 'longshot'
        Get-ChildItem -LiteralPath $src -Recurse -File | ForEach-Object {
            Hhs-CopyFile $_.FullName (Join-Path $root $_.FullName.Substring($src.Length + 1))
        }
        $m = Manifest $r.FullName
        $core = if ($m.core) { [int]$m.core } else { 1 }
        if ($core -gt $newestCore) { $newestCore = $core; $newest = $r.FullName }
        # a mod whose build-time data is missing here (an earlier uninstall took it) must be translated again: a stored
        # translation of the same sources would skip the step that makes it. One small file under nx2\ changes the key.
        # Until the build makes the data, the package's placeholder of it is there (HHS_PLACEHOLDER: "no data yet"), so the
        # mod's source can include it always: Longshot 3.0 keys a host object by the headers its last compile read, and a
        # header that appears later through __has_include would leave the object without it. Real data is never replaced.
        foreach ($g in @($m.generated)) {
            if (-not $g) { continue }
            $target = Join-Path $root $g
            $pending = -not (Test-Path -LiteralPath $target)
            if (-not $pending) { $pending = (Hhs-ReadText $target).Contains('HHS_PLACEHOLDER') }
            if ($pending) {
                $placeholder = Join-Path $r.FullName ('placeholders\' + ($g -replace '/', '\'))
                if (-not (Test-Path -LiteralPath $target) -and (Test-Path -LiteralPath $placeholder)) { Hhs-CopyFile $placeholder $target }
                $regen = Join-Path $root ("nx2\hhs_sites\" + $m.family + '.regen.txt')
                if (-not (Test-Path -LiteralPath $regen)) {   # (kept as it is until the build has made the data: one change of the key)
                    Hhs-WriteText $regen ("Hyrule HUD Suite: $($m.name) makes $g during the next build (" + [guid]::NewGuid().ToString() + ")`n")
                }
            }
        }
    }
    # the shared core: always the newest one any remembered package brings, whatever order they were copied in
    $nm = Manifest $newest
    $coreFiles = if ($nm.core_files) { @($nm.core_files) } else { @('host/hhs.h', 'host/hhs_core.c', 'nx2/hhs_patches.py') }
    foreach ($f in $coreFiles) {
        $from = Join-Path $newest (Join-Path 'longshot' $f)
        if (Test-Path -LiteralPath $from) { Hhs-CopyFile $from (Join-Path $root $f) }
    }
    if ($newestCore -ge 6) {
        Hhs-Connect $root
    } else {
        # (only packages from before core 6 are remembered: they connect as they did, at their exact text places)
        throw "The remembered Hyrule HUD Suite mods are older than this Longshot supports. Install the newest package of each again."
    }
    $after = Hhs-Check $root
    if (-not $after.Ok -or $after.State -ne 'connected') {
        throw "The suite could not be connected to $root ($($after.Problems -join '; ')). Run Uninstall.cmd, then report this."
    }
    $names = ($remembered | ForEach-Object { (Manifest $_.FullName).name }) -join ', '
    Hhs-Say "  Longshot $($c.Version) ($root):" 'Green'
    Hhs-Say "    $names" 'Green'
    if ($c.State -eq 'old') { Hhs-Say '    (an older suite connection there was replaced by this one)' 'Gray' }
    Hhs-Log "installed into $root | Longshot $($c.Version) | core $newestCore | $names"
}

foreach ($root in $bad) {
    $c = $checks[$root]
    Hhs-Say ''
    Hhs-Say "  Not installed into Longshot $($c.Version) ($root):" 'Yellow'
    Hhs-Say '    this Longshot''s files have changed where the suite connects, so they were left exactly as they are.' 'Yellow'
    Hhs-Say '    The game there still builds and plays without the suite. An updated suite package is needed for it.' 'Yellow'
    Hhs-Say ('    (for a report: ' + ($c.Problems -join '; ') + ')') 'DarkGray'
}
if (-not $good) {
    throw ("No installed Longshot version could take the suite, so nothing was changed. The details are in " +
           (Join-Path $HhsHome 'diagnostics.log') + '.')
}
if ($remembered) { Hhs-Say "  (remembered in $store; after a Longshot update, run `"Rebuild Longshot.cmd`" or `"$again`" once)" 'Gray' }

# ---- RomFS files (only packages that have some) ----------------------------------------------------------------------
# The game folder is the one with longshot.exe (Longshot 3.0: a small setup there and the game in bin\; its 'mods' folder
# is beside image.bin in the game folder): -GameFolder, else folders named before (game-folders.txt), else the Launcher's
# builds (builds.json), else Games\Longshot; none found: ask once.
$romfs = Join-Path $here 'mods'
if (Test-Path $romfs) {
    $knownGames = Join-Path $suite 'game-folders.txt'
    $games = @()
    if ($GameFolder) { $games = @($GameFolder) }
    else {
        $games += @(if (Test-Path $knownGames) { Get-Content $knownGames | Where-Object { $_ } })
        $games += @(Hhs-LauncherBuilds (Hhs-LauncherHomes $named) | ForEach-Object { $_.Folder })
        $games += (Join-Path $env:USERPROFILE 'Games\Longshot')
        $games = @($games | Where-Object { Hhs-IsGame $_ } | Sort-Object -Unique)
    }
    while (-not $games -and -not $Uninstall -and -not $Quiet) {
        Hhs-Say ''
        Hhs-Say "This package has picture files of its own, for your game folder's 'mods' folder." 'Yellow'
        Hhs-Say 'Paste your game folder (the folder with longshot.exe in it), then press Enter. Just Enter skips this.' 'Yellow'
        $answer = (Read-Host 'Game folder').Trim().Trim('"')
        if (-not $answer) { break }
        if (Hhs-IsGame $answer) { $games = @($answer); Hhs-Say '  Found. Remembered for next time.' 'Green' }
        else { Hhs-Say "  No Longshot game in $answer." 'Red' }
    }
    foreach ($g in $games) {
        if (-not (Hhs-IsGame $g)) { continue }
        New-Item -ItemType Directory -Force -Path $suite | Out-Null
        $have = @(if (Test-Path $knownGames) { Get-Content $knownGames })
        if ($have -notcontains $g) { Add-Content -Encoding UTF8 -Path $knownGames -Value $g }
        $dst = Join-Path $g 'mods'
        foreach ($d in Get-ChildItem -Directory $romfs) {
            $target = Join-Path $dst $d.Name
            if ($Uninstall) { if (Test-Path -LiteralPath $target) { Remove-Item -Recurse -Force -Confirm:$false -LiteralPath $target; Hhs-Say "  RomFS files removed from $target" 'Yellow' }; continue }
            New-Item -ItemType Directory -Force -Path $dst | Out-Null
            if (Test-Path -LiteralPath $target) { Remove-Item -Recurse -Force -Confirm:$false -LiteralPath $target }   # (another edition's files)
            Copy-Item -Recurse -Force $d.FullName $dst
            Hhs-Say "  RomFS files copied to $target" 'Green'
        }
    }
    if (-not $games -and -not $Uninstall) {
        Hhs-Say "  The picture files were not copied: copy the folder inside this package's hhs\mods into the 'mods' folder beside" 'Yellow'
        Hhs-Say "  longshot.exe yourself, or run: Install.cmd -GameFolder <your game folder>" 'Yellow'
    }
}

Hhs-Say ''
$rebuild = 'Now rebuild Longshot once: run "Rebuild Longshot.cmd" (the Hyrule HUD Suite - Rebuild Longshot download), or in the ' +
           'Longshot Launcher choose your version and press Rebuild. Installing several suite mods first needs only one rebuild.'
if ($Uninstall) { Hhs-Say ('Done. ' + $rebuild) 'Cyan' }
else { Hhs-Say ('Done. ' + $rebuild) 'Cyan' }
