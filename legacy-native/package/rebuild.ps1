# Hyrule HUD Suite - Rebuild Longshot. Started by "Rebuild Longshot.cmd".
#
# Builds an existing Longshot game folder again with the Longshot version it already has, the way the Longshot Launcher
# builds an update: that version's own tools run nx2\make_game.py --update <game folder>, which builds again from the game
# files the folder kept (no .nup needed) and keeps the saves, settings, longshot_env.txt, the mods folder and the shader
# caches (Longshot's README, "Updating"). The Launcher's own work folder and its object and translation stores are used, so
# only what changed is translated and compiled again. Nothing is downloaded, except what the Launcher itself would fetch for
# a build with NVIDIA DLSS, AMD FSR 4 or Intel XeSS ticked (only files that are missing).
#
# Before it builds it checks: Longshot is closed; the version's tools are there; which Hyrule HUD Suite mods are installed in
# them and whether the suite's connection fits that version (by its files, not its version number); and it offers to put
# back the remembered suite mods when they are missing (after a Longshot update). It never builds a game without the suite's
# mods unless you say so.
param([string]$GameFolder = '', [string]$Longshot = '', [switch]$Yes, [switch]$DryRun, [switch]$Forget)
# (-GameFolder / -Longshot: skip the detection; -Yes: no questions (tests); -DryRun: everything but the build; -Forget:
#  forget the remembered choice)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $here 'hhs-longshot.ps1')
$Title = 'Hyrule HUD Suite - Rebuild Longshot'
function Stop-With([string]$text, [int]$code = 1) { Hhs-Say ''; Hhs-Say ("  " + $text) 'Red'; Hhs-Say ''; Hhs-Log "rebuild stopped: $text"; exit $code }
function Ask([string]$q, [bool]$default = $true) {
    if ($Yes) { return $default }
    $hint = if ($default) { '[Y/n]' } else { '[y/N]' }
    $a = (Read-Host "$q $hint").Trim().ToLower()
    if (-not $a) { return $default }
    return $a.StartsWith('y')
}
trap { Stop-With ("Something went wrong: " + $_.Exception.Message) }

Hhs-Say ''
Hhs-Say $Title 'Cyan'
Hhs-Say ('=' * $Title.Length) 'Cyan'

# ---- 1. Longshot closed ----------------------------------------------------------------------------------------------
while (Hhs-LongshotRunning) {
    Hhs-Say ''
    Hhs-Say 'Longshot is running. Quit the game first (a build replaces it).' 'Yellow'
    if ($Yes) { Stop-With 'Longshot is running.' }
    if (-not (Ask 'Quit Longshot, then press Enter to check again (n to cancel).' $true)) { Stop-With 'Cancelled: nothing was built.' 0 }
}

# ---- 2. the installations ----------------------------------------------------------------------------------------------
$remember = Join-Path $HhsHome 'rebuild-choice.json'
if ($Forget -and (Test-Path $remember)) { Remove-Item -Force $remember }
$named = @(if (Test-Path (Join-Path $HhsHome 'longshot-folders.txt')) { Get-Content (Join-Path $HhsHome 'longshot-folders.txt') | Where-Object { $_ } })
$homes = @(Hhs-LauncherHomes $named)

# A candidate: @{ Game; Version (the version the folder was built with); Tools (that version's tools root); Kind;
#               Home (the launcher's); Build (its builds.json entry) }
function Toolchain-Of([string]$lhome, [string]$tag) {
    if (-not $tag) { return $null }
    $dir = Join-Path $lhome ('toolchains\' + $tag)
    $rec = Join-Path $dir 'toolchain.json'
    if (-not (Test-Path -LiteralPath $rec)) { return $null }
    try { $j = Get-Content -Raw -Encoding UTF8 -LiteralPath $rec | ConvertFrom-Json } catch { return $null }
    $run = if ($j.run) { $j.run } else { 'LongshotBuilder/LongshotBuilder.exe' }
    $tools = Join-Path $dir ((Split-Path -Parent ($run -replace '/', '\')) + '\tools')
    if (Test-Path -LiteralPath (Join-Path $tools 'nx2\make_game.py')) { return $tools }
    return $null
}
$cands = @()
foreach ($b in (Hhs-LauncherBuilds $homes)) {
    if (-not (Hhs-IsGame $b.Folder)) { continue }
    $stamp = Hhs-GameStamp $b.Folder
    $ver = if ($stamp['version']) { $stamp['version'] } else { $b.Version }
    $tools = Toolchain-Of $b.Home $ver
    if (-not $tools -and $b.Version) { $tools = Toolchain-Of $b.Home $b.Version }
    $cands += @{ Game = $b.Folder; Version = $ver; Tools = $tools; Kind = 'launcher'; Home = $b.Home; Build = $b; Default = $b.Default }
}
# a builder without the launcher, and folders named before (the installer's game-folders.txt): their stamp says the version
$gf = Join-Path $HhsHome 'game-folders.txt'
$extraGames = @(if (Test-Path $gf) { Get-Content $gf | Where-Object { $_ } }) + @(Join-Path $env:USERPROFILE 'Games\Longshot')
foreach ($g in $extraGames) {
    if (-not (Hhs-IsGame $g) -or ($cands | Where-Object { $_.Game -eq $g })) { continue }
    $stamp = Hhs-GameStamp $g
    $ver = $stamp['version']; $tools = $null; $kind = 'unknown'; $lh = $null
    foreach ($h in $homes) { if (-not $tools) { $tools = Toolchain-Of $h $ver; if ($tools) { $kind = 'launcher'; $lh = $h } } }
    if (-not $tools) {
        $bh = Join-Path $env:LOCALAPPDATA 'LongshotBuilder\versions'
        if ($ver -and (Test-Path -LiteralPath (Join-Path $bh "$ver\LongshotBuilder\tools\nx2\make_game.py"))) {
            $tools = Join-Path $bh "$ver\LongshotBuilder\tools"; $kind = 'builder'
        }
    }
    $cands += @{ Game = $g; Version = $ver; Tools = $tools; Kind = $kind; Home = $lh; Build = $null; Default = $false }
}
# the remembered choice (a folder picked by hand when nothing was found)
$saved = $null
if (Test-Path $remember) { try { $saved = Get-Content -Raw -Encoding UTF8 $remember | ConvertFrom-Json } catch { } }
if ($GameFolder) { $saved = [pscustomobject]@{ game = $GameFolder; tools = $Longshot } }
$pick = $null
if ($saved -and (Hhs-IsGame $saved.game)) {
    $pick = $cands | Where-Object { $_.Game -eq $saved.game } | Select-Object -First 1
    if (-not $pick) {
        $stamp = Hhs-GameStamp $saved.game
        $pick = @{ Game = $saved.game; Version = $stamp['version']; Tools = $saved.tools; Kind = 'manual'; Home = $null; Build = $null; Default = $false }
    } elseif ($saved.tools) { $pick.Tools = $saved.tools }
}

if (-not $pick) {
    if (-not $cands) {
        Hhs-Say ''
        Hhs-Say 'No Longshot game was found in the Longshot Launcher''s usual places.' 'Yellow'
        Hhs-Say 'A portable launcher? Paste the folder with LongshotLauncher.exe. Otherwise paste your game folder (the folder' 'Yellow'
        Hhs-Say 'with longshot.exe in it). Just Enter cancels.' 'Yellow'
        if ($Yes) { Stop-With 'No Longshot game was found.' }
        $answer = (Read-Host 'Folder').Trim().Trim('"')
        if (-not $answer) { Stop-With 'Cancelled: nothing was built.' 0 }
        $ph = @(Hhs-LauncherHomes @($answer))
        if ($ph) {
            Add-Content -Encoding UTF8 -Path (Join-Path $HhsHome 'longshot-folders.txt') -Value $answer
            foreach ($b in (Hhs-LauncherBuilds $ph)) {
                if (-not (Hhs-IsGame $b.Folder)) { continue }
                $ver = (Hhs-GameStamp $b.Folder)['version']; if (-not $ver) { $ver = $b.Version }
                $cands += @{ Game = $b.Folder; Version = $ver; Tools = (Toolchain-Of $b.Home $ver); Kind = 'launcher'; Home = $b.Home; Build = $b; Default = $b.Default }
            }
        } elseif (Hhs-IsGame $answer) {
            $stamp = Hhs-GameStamp $answer
            $cands += @{ Game = $answer; Version = $stamp['version']; Tools = $null; Kind = 'manual'; Home = $null; Build = $null; Default = $true }
        }
        if (-not $cands) { Stop-With "No Longshot game in $answer." }
    }
    if ($cands.Count -eq 1) { $pick = $cands[0] }
    else {
        Hhs-Say ''
        Hhs-Say 'Longshot games found:' 'White'
        for ($i = 0; $i -lt $cands.Count; $i++) {
            $d = if ($cands[$i].Default) { '  (the Launcher''s default)' } else { '' }
            Hhs-Say ("  {0}. Longshot {1}  -  {2}{3}" -f ($i + 1), $(if ($cands[$i].Version) { $cands[$i].Version } else { '?' }), $cands[$i].Game, $d)
        }
        $def = [Math]::Max(0, [array]::IndexOf(@($cands | ForEach-Object { $_.Default }), $true))
        if ($Yes) { $pick = $cands[$def] }
        else {
            $a = (Read-Host ("Which one? (1-{0}, Enter: {1})" -f $cands.Count, ($def + 1))).Trim()
            $n = if ($a) { [int]$a - 1 } else { $def }
            if ($n -lt 0 -or $n -ge $cands.Count) { Stop-With 'Cancelled: nothing was built.' 0 }
            $pick = $cands[$n]
        }
    }
}

# the tools the folder was built with; none found (a manual folder): ask for the tools folder once
if (-not $pick.Tools) {
    $roots = @(Hhs-FindRoots $named)
    $match = @($roots | Where-Object { (Hhs-RootVersion $_) -eq $pick.Version })
    if ($match.Count -eq 1) { $pick.Tools = $match[0] }
}
while (-not $pick.Tools -or -not (Test-Path -LiteralPath (Join-Path $pick.Tools 'nx2\make_game.py'))) {
    Hhs-Say ''
    Hhs-Say ("The Longshot tools for this game (version {0}) were not found." -f $(if ($pick.Version) { $pick.Version } else { 'unknown' })) 'Yellow'
    Hhs-Say 'Built with the Longshot Launcher? Open it once so it can finish installing that version, then run this again.' 'Yellow'
    Hhs-Say 'Otherwise paste the folder that holds nx2\make_game.py for that version. Just Enter cancels.' 'Yellow'
    if ($Yes) { Stop-With 'The Longshot tools were not found.' }
    $answer = (Read-Host 'Tools folder').Trim().Trim('"')
    if (-not $answer) { Stop-With 'Cancelled: nothing was built.' 0 }
    $r = @(Hhs-FindRoots @($answer))
    if ($r.Count -ge 1) { $pick.Tools = $r[0] } else { Hhs-Say "  No nx2\make_game.py under $answer." 'Red' }
}
$tools = $pick.Tools
$toolsVersion = Hhs-RootVersion $tools
$python = Join-Path $tools 'python\python.exe'
$sourceCheckout = -not (Test-Path -LiteralPath $python)

Hhs-Say ''
Hhs-Say ("Game folder:     " + $pick.Game)
Hhs-Say ("Built with:      Longshot {0}" -f $(if ($pick.Version) { $pick.Version } else { 'unknown' }))
Hhs-Say ("Its tools:       Longshot {0}  ({1})" -f $toolsVersion, $tools)

# ---- 3. the suite in those tools -------------------------------------------------------------------------------------
$store = Join-Path $HhsHome 'installed'
$remembered = @(Get-ChildItem -Directory $store -ErrorAction SilentlyContinue | Where-Object { Test-Path (Join-Path $_.FullName 'mod.json') } |
    ForEach-Object { $m = Get-Content -Raw -Encoding UTF8 (Join-Path $_.FullName 'mod.json') | ConvertFrom-Json; @{ Dir = $_.FullName; M = $m } })
$state = Hhs-Installed $tools
$check = $state.Check
$have = @($remembered | Where-Object {
    $files = @($_.M.files)
    @($files | Where-Object { -not (Test-Path -LiteralPath (Join-Path $tools $_)) -and $_ -notmatch '_gen\.h$' }).Count -eq 0 })
$missing = @($remembered | Where-Object { $have -notcontains $_ })
Hhs-Log ("rebuild: game $($pick.Game) | built $($pick.Version) | tools $tools ($toolsVersion) | suite state $($check.State) | " +
         $(if ($check.Ok) { 'compatible' } else { 'NOT compatible: ' + ($check.Problems -join '; ') }) +
         " | remembered $($remembered.Count), present $($have.Count), sites $($state.Sites -join ',')")

Hhs-Say ''
if ($remembered) {
    Hhs-Say 'Hyrule HUD Suite mods you installed:' 'White'
    foreach ($r in $remembered) {
        $ok = $have -contains $r
        Hhs-Say ("  {0} {1}" -f $(if ($ok -and $state.Connected) { '[in the build]  ' } else { '[missing here]  ' }), $r.M.name) $(if ($ok -and $state.Connected) { 'Green' } else { 'Yellow' })
    }
} else {
    Hhs-Say 'No Hyrule HUD Suite mods are installed (none remembered in %LOCALAPPDATA%\HyruleHUDSuite).' 'Yellow'
}

$mode = 'current'
if (-not $check.Ok) {
    # the suite cannot go into this version: say so plainly, and build without it only when asked
    Hhs-Say ''
    Hhs-Say ("This Longshot version ({0}) has changed where the Hyrule HUD Suite connects, so its mods can't be built" -f $toolsVersion) 'Yellow'
    Hhs-Say 'into it. An updated suite package is needed. Your game and saves are fine.' 'Yellow'
    Hhs-Say ('(for a report: ' + ($check.Problems -join '; ') + ')') 'DarkGray'
    if ($state.Connected -or $state.Old) { Stop-With 'The suite''s connection there does not fit this Longshot version: run each suite mod''s Uninstall.cmd, then rebuild.' }
    if (-not (Ask 'Rebuild the game WITHOUT the Hyrule HUD Suite mods?' $false)) { Stop-With 'Cancelled: nothing was built.' 0 }
    $mode = 'plain'
} elseif ($remembered -and ($missing -or -not $state.Connected)) {
    $mode = 'restore'
    Hhs-Say ''
    Hhs-Say 'These tools do not have all your Hyrule HUD Suite mods (usual after a Longshot update).' 'Yellow'
    if (Ask 'Put your Hyrule HUD Suite mods back into them first?' $true) {
        $installer = Join-Path $remembered[0].Dir 'install.ps1'
        if (-not (Test-Path -LiteralPath $installer)) { Stop-With "The remembered package in $($remembered[0].Dir) is incomplete: run its Install.cmd again." }
        if ($DryRun) { Hhs-Say '  (dry run: the mods would be put back now)' 'Gray' }
        else {
            & powershell -NoProfile -ExecutionPolicy Bypass -File $installer -Longshot $tools -Quiet -Force
            if ($LASTEXITCODE -ne 0) { Stop-With 'Putting the mods back stopped (above). Nothing was built.' }
            $state = Hhs-Installed $tools
        }
    } elseif (-not (Ask 'Rebuild without them?' $false)) { Stop-With 'Cancelled: nothing was built.' 0 }
    else { $mode = 'plain' }
} elseif (-not $remembered -and -not $state.Sites) {
    $mode = 'plain'
    Hhs-Say ''
    Hhs-Say 'Rebuilding now would build the same game you already have, without any Hyrule HUD Suite mod.' 'Yellow'
    if (-not (Ask 'Rebuild anyway?' $false)) { Stop-With 'Nothing to do: nothing was built.' 0 }
}
if ($pick.Version -and $toolsVersion -ne 'unknown version' -and $pick.Version -ne $toolsVersion) {
    Hhs-Say ("Note: the game was built with Longshot {0}; these tools are {1}." -f $pick.Version, $toolsVersion) 'Gray'
}

# remember this choice
try {
    New-Item -ItemType Directory -Force -Path $HhsHome | Out-Null
    (@{ game = $pick.Game; tools = $tools } | ConvertTo-Json) | Set-Content -Encoding UTF8 $remember
} catch { }

# ---- 4. the build, as the Launcher starts it ---------------------------------------------------------------------------
$log = Join-Path $HhsHome ('rebuild-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.log')
$settings = $null
if ($pick.Home -and (Test-Path -LiteralPath (Join-Path $pick.Home 'settings.json'))) {
    try { $settings = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $pick.Home 'settings.json') | ConvertFrom-Json } catch { }
}
$exe = $python; $argv = @()
$env:PYTHONIOENCODING = 'utf-8'
if ($pick.Kind -eq 'builder' -or ($sourceCheckout -and (Test-Path -LiteralPath (Join-Path (Split-Path -Parent $tools) 'LongshotBuilder.exe')))) {
    # a builder without the launcher: its documented command line (README, "Without the launcher")
    $exe = Join-Path (Split-Path -Parent $tools) 'LongshotBuilder.exe'
    $argv = @('--cli', '--update', $pick.Game, '--log', $log)
} elseif ($sourceCheckout) {
    Hhs-Say ''
    Hhs-Say 'These are a Longshot source checkout (no tools\python): build it as you always do, for example' 'Yellow'
    Hhs-Say ("  python -I nx2/make_game.py --update `"{0}`"   (in {1})" -f $pick.Game, $tools) 'Yellow'
    Hhs-Log 'rebuild: source checkout, command shown'
    exit 0
} else {
    # nx2\make_game.py as Longshot Launcher 1.0 starts an update (its MakeGameCommand.For with BuildSource.Update)
    $work = if ($settings -and $settings.work) { $settings.work } elseif ($pick.Home) { Join-Path $pick.Home 'work' } else { $null }
    $argv = @('-I', (Join-Path $tools 'nx2\make_game.py'), '--update', $pick.Game)
    if ($work) {
        $argv += @('--work', $work)
        $env:LONGSHOT_OBJ_STORE = Join-Path $work 'obj-store'
        $env:LONGSHOT_LIFT_STORE = Join-Path $work 'lift-store'
        $env:LONGSHOT_OBJ_STORE_GB = '4'
        $env:LONGSHOT_LIFT_STORE_KEEP = '2'
    }
    if ($settings) {
        if ($settings.dlss -and $settings.dlssLicense) { $argv += @('--fetch-ngx-sdk', '--accept-nvidia-license'); $env:LONGSHOT_NGX_SDK = Join-Path $pick.Home 'ngx-sdk' }
        if ($settings.fsr -and $settings.fsrLicense) { $argv += @('--fsr', '--fetch-fsr-runtime', '--accept-amd-license'); $env:LONGSHOT_FFX_SDK = Join-Path $pick.Home 'ffx-sdk' }
        if ($settings.xess -and $settings.xessLicense -and (Test-Path -LiteralPath (Join-Path $tools 'scripts\xess_sdk.py'))) {
            $argv += @('--fetch-xess-runtime', '--accept-intel-license'); $env:LONGSHOT_XESS_SDK = Join-Path $pick.Home 'xess-sdk'
        }
        if ($settings.buildWorkers) { $env:LONGSHOT_JOBS = [string]$settings.buildWorkers }
        if ($settings.memoryGb) { $env:LONGSHOT_MEM_LIMIT_GB = [string]$settings.memoryGb }
    }
    $argv += @('--log', $log)
    foreach ($v in 'LONGSHOT_SETUP_BASE', 'LONGSHOT_BUILDER_PORTABLE', 'LONGSHOT_BUILDER_ARGS') { Remove-Item "Env:$v" -ErrorAction SilentlyContinue }
    # (the program the game's own update offer starts: the one that built it, from its stamp)
    $builder = (Hhs-GameStamp $pick.Game)['builder']
    if ($builder) { $env:LONGSHOT_BUILDER_EXE = $builder }
    foreach ($pair in @(@('EMSDK', 'emsdk'), @('RX_CPM', 'cpm'))) {
        $p = Join-Path $tools $pair[1]; if (Test-Path -LiteralPath $p) { Set-Item "Env:$($pair[0])" $p }
    }
}
$what = switch ($mode) { 'restore' { 'Rebuilding with your Hyrule HUD Suite mods put back' } 'plain' { 'Rebuilding without Hyrule HUD Suite mods' } default { 'Rebuilding with your current mods' } }
Hhs-Say ''
Hhs-Say "$what." 'White'
Hhs-Say 'Your saves, settings, mods folder and shader caches stay. The build translates and compiles again only what changed,' 'Gray'
Hhs-Say 'but after a mod change that is the whole game once: allow as long as your first build (often 15 to 45 minutes).' 'Gray'
Hhs-Say "The full build output is saved to $log" 'Gray'
if (-not (Ask 'Start the rebuild now?' $true)) { Stop-With 'Cancelled: nothing was built.' 0 }
Hhs-Log ("rebuild start: $exe " + ($argv -join ' '))
if ($DryRun) { Hhs-Say ''; Hhs-Say ("(dry run) would run: `"$exe`" " + (($argv | ForEach-Object { if ($_ -match ' ') { "`"$_`"" } else { $_ } }) -join ' ')) 'Gray'; exit 0 }

Hhs-Say ''
$started = Get-Date
$last = ''
Push-Location $tools
$ErrorActionPreference = 'Continue'   # (the build's stderr lines are output here, not errors)
try {
    & $exe @argv 2>&1 | ForEach-Object {
        $line = "$_"
        if ($line -match '^@@' -or -not $line.Trim()) { return }
        $last = $line
        $color = if ($line -match '(?i)\berror\b|stopped|failed') { 'Red' } elseif ($line -match '^hhs_patches:') { 'Cyan' } elseif ($line -match '(?i)warning') { 'Yellow' } else { 'Gray' }
        Write-Host ("  [{0:hh\:mm\:ss}] {1}" -f ((Get-Date) - $started), $line) -ForegroundColor $color
    }
    $code = $LASTEXITCODE
} finally { Pop-Location; $ErrorActionPreference = 'Stop' }
$text = if (Test-Path -LiteralPath $log) { Get-Content -Raw -Encoding UTF8 -LiteralPath $log } else { '' }
Hhs-Say ''
if ($code -eq 0) {
    $hhs = [regex]::Match($text, 'hhs_patches: core \d+: [^\r\n]*').Value
    Hhs-Say ('Done: Longshot was rebuilt ({0:hh\:mm\:ss}). Start the game as usual; its first start may prepare shaders for a few minutes.' -f ((Get-Date) - $started)) 'Green'
    if ($hhs) { Hhs-Say "  $hhs" 'Green' }
    elseif ($mode -ne 'plain') { Hhs-Say '  (the translation was reused unchanged from the last build: the mods in it are the ones built before)' 'Gray' }
    Hhs-Log "rebuild done: $($pick.Game) | $hhs"
    exit 0
}
if ($text -match 'hhs_patches: Hyrule HUD Suite|hhs_patches: .*the build is stopped|Hyrule HUD Suite: ') {
    $why = [regex]::Match($text, '(hhs_patches: Hyrule HUD Suite[^\r\n]*|Hyrule HUD Suite: [^\r\n]*)').Value
    Stop-With ("The build stopped because a Hyrule HUD Suite mod no longer fits this Longshot version. Your game folder normally still has " +
               "the game built before. Run the suite mods' Uninstall.cmd to build without them, and look for updated packages.`n  ($why)`n  Full output: $log")
}
Stop-With ("The build stopped for a reason that is not about the Hyrule HUD Suite mods (the last line: $last). Your game folder normally still has " +
           "the game built before. Try the Longshot Launcher's own Rebuild; Longshot's common problems page helps with most build errors.`n  Full output: $log")
