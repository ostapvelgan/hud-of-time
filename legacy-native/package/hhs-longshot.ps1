# Hyrule HUD Suite for Longshot: the shared part of the installer (install.ps1) and of "Rebuild Longshot" (rebuild.ps1).
# Dot-sourced: . (Join-Path $PSScriptRoot 'hhs-longshot.ps1')
#
# Where Longshot's sources and game folders are, which Longshot a source folder is, and the suite's connection to it.
#
# The connection (core 6) is checked by what the sources ARE, never by Longshot's version number:
#   nx2\oot_patches.py   one marked block appended (before `if __name__ == "__main__":`), which hands patch_file and report
#                        to nx2\hhs_patches.py wrap(). Needs: patch_file(s, name, protect_hearts=False) and
#                        report(paths, counts, protect_hearts=False) defined once each, patch_file ending in a 3-value return,
#                        every caller reaching them through the module (oot_patches.patch_file(...), never
#                        `from oot_patches import patch_file`), and, where the lift gives functions C locals
#                        (nx2\guest_locals.py), the lift asking oot_patches.touches, which calls patch_file.
#   host\hos_wide_ui.c   one marked block appended at its end: two read-only accessors of the HUD planner's side and top /
#                        bottom moves. Needs: `static volatile float ui_ex, ui_ey...` declared once, and ui_ex given the
#                        planner's side move (`ui_ex = ex`).
# A folder that fails any check is left exactly as it is, with the reason in the diagnostics log.
# Packages from before core 6 inserted lines at exact text places; those lines are recognised and taken out first.

$HhsCore = 7
$HhsBegin = '>>> Hyrule HUD Suite (hhs)'
$HhsEnd = '<<< Hyrule HUD Suite (hhs)'
$HhsHome = if ($env:HHS_HOME) { $env:HHS_HOME } else { Join-Path $env:LOCALAPPDATA 'HyruleHUDSuite' }   # (HHS_HOME: tests only)

function Hhs-Say([string]$t, [string]$c = 'Gray') { Write-Host $t -ForegroundColor $c }

# ---- writing ----------------------------------------------------------------------------------------------------------
# The Launcher may hard-link a version's unchanged files from another installed version (its tools reuse): a file is never
# rewritten in place, but written beside it and put in its place, so no other version's copy changes with it.
function Hhs-WriteText([string]$path, [string]$text) {
    $tmp = $path + '.hhs-new'
    [IO.File]::WriteAllText($tmp, $text, (New-Object Text.UTF8Encoding($false)))
    if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Force -Confirm:$false }
    Move-Item -LiteralPath $tmp -Destination $path
}
function Hhs-CopyFile([string]$from, [string]$to) {
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $to) | Out-Null
    if (Test-Path -LiteralPath $to) { Remove-Item -LiteralPath $to -Force -Confirm:$false }
    Copy-Item -LiteralPath $from -Destination $to
}
function Hhs-ReadText([string]$path) { return [IO.File]::ReadAllText($path) }
function Hhs-Newline([string]$t) { if ($t.Contains("`r`n")) { "`r`n" } else { "`n" } }
function Hhs-Sha([string]$text) {
    $sha = [Security.Cryptography.SHA256]::Create()
    $b = $sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($text.Replace("`r`n", "`n")))
    return (($b | ForEach-Object { $_.ToString('x2') }) -join '').Substring(0, 12)
}

# ---- diagnostics: %LOCALAPPDATA%\HyruleHUDSuite\diagnostics.log (the last 400 lines kept) ---------------------------------
function Hhs-Log([string]$line) {
    try {
        New-Item -ItemType Directory -Force -Path $HhsHome | Out-Null
        $log = Join-Path $HhsHome 'diagnostics.log'
        $old = @(if (Test-Path $log) { Get-Content -Encoding UTF8 $log })
        $new = @($old + ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '  ' + $line))
        if ($new.Count -gt 400) { $new = $new[($new.Count - 400)..($new.Count - 1)] }
        Set-Content -Encoding UTF8 -Path $log -Value $new
    } catch { }
}

# ---- where Longshot is ------------------------------------------------------------------------------------------------
# A source folder ("root") has nx2\oot_patches.py and host\hos_wide_ui.c. The Launcher keeps one per version in
# <home>\toolchains\<version>\LongshotBuilder\tools (home: %LOCALAPPDATA%\LongshotLauncher, or a portable launcher's
# LongshotLauncher-data beside it); a builder without the launcher in %LOCALAPPDATA%\LongshotBuilder\versions\<v>\...\tools;
# a source checkout is its own root.
function Hhs-LauncherHomes([string[]]$extra = @()) {
    $homes = @()
    if ($env:LONGSHOT_LAUNCHER_HOME) { $homes += $env:LONGSHOT_LAUNCHER_HOME }
    $homes += (Join-Path $env:LOCALAPPDATA 'LongshotLauncher')
    foreach ($e in $extra) {
        if (-not $e) { continue }
        $homes += $e
        $homes += (Join-Path $e 'LongshotLauncher-data')   # (a portable launcher's folder given: its data beside it)
    }
    return @($homes | Where-Object { $_ -and (Test-Path -LiteralPath (Join-Path $_ 'toolchains')) } | Sort-Object -Unique)
}
function Hhs-FindRoots([string[]]$places) {
    $found = @()
    foreach ($s in $places) {
        if (-not $s -or -not (Test-Path -LiteralPath $s)) { continue }
        if ((Test-Path -LiteralPath (Join-Path $s 'nx2\oot_patches.py')) -and (Test-Path -LiteralPath (Join-Path $s 'nx2\make_game.py'))) {
            $found += (Resolve-Path -LiteralPath $s).Path; continue
        }
        Get-ChildItem -LiteralPath $s -Recurse -Depth 6 -Filter 'oot_patches.py' -ErrorAction SilentlyContinue |
            Where-Object { $_.Directory.Name -eq 'nx2' -and (Test-Path -LiteralPath (Join-Path $_.Directory.FullName 'make_game.py')) -and
                           $_.FullName -notmatch '\\\.git\\|\.part\\' } |
            ForEach-Object { $found += $_.Directory.Parent.FullName }
    }
    return @($found | Sort-Object -Unique)
}
# Which Longshot a root is (for the log and the messages only; nothing is decided by it): VERSION / version.txt (a release's
# tools), the Launcher's toolchains\<version> folder name, else git describe in a checkout.
function Hhs-RootVersion([string]$root) {
    foreach ($f in 'VERSION', 'version.txt') {
        $p = Join-Path $root $f
        if (Test-Path -LiteralPath $p) { $v = (Get-Content -LiteralPath $p -TotalCount 1).Trim(); if ($v) { return $v } }
    }
    if ($root -match '\\toolchains\\([^\\]+)\\') { return $Matches[1] }
    if (Test-Path -LiteralPath (Join-Path $root '.git')) {
        try { $v = (& git -C $root describe --tags --always --match 'v[0-9]*' 2>$null); if ($v) { return "$v (source checkout)" } } catch { }
    }
    return 'unknown version'
}

# ---- the connection's checks ------------------------------------------------------------------------------------------
$HhsOldOot = @(
    '    import hhs_patches   # \(Hyrule HUD Suite''s sites: nx2/hhs_patches\.py\)\r?\n    out = hhs_patches\.patch_file\(out, name, protect_hearts, counts, lines\)\r?\n',
    '    import hhs_patches   # \(Hyrule HUD Suite: strict, its site found once or the lift stops\)\r?\n    hhs_patches\.report\(total, protect_hearts\)\r?\n')
$HhsOldUi = '/\* \(hhs\) read-only: [^\r\n]*\*/\r?\nfloat hos_wide_ui_side_shift\(void\) \{ return ui_ex; \}\r?\n'

function Hhs-StripBlock([string]$t) {
    # our block: from the line holding the begin marker to the end of the line holding the end marker, and the (at most two)
    # line ends put after it
    $re = '(?ms)^[^\r\n]*' + [regex]::Escape($HhsBegin) + '.*?' + [regex]::Escape($HhsEnd) + '[^\r\n]*\r?\n(\r?\n){0,2}'
    return [regex]::Replace($t, $re, '')
}
function Hhs-Upstream([string]$t, [string]$kind) {
    # the file as Longshot shipped it: our block and any core 1-5 lines taken out
    $t = Hhs-StripBlock $t
    if ($kind -eq 'oot') { foreach ($re in $HhsOldOot) { $t = [regex]::Replace($t, $re, '') } }
    else { $t = [regex]::Replace($t, $HhsOldUi, '') }
    return $t
}
function Hhs-Count([string]$t, [string]$re) { return ([regex]::Matches($t, $re, 'Multiline')).Count }

# Returns @{ Ok; Problems; Version; State ('none' | 'connected' | 'old'); Signature }
function Hhs-Check([string]$root) {
    $r = @{ Ok = $false; Problems = @(); Version = (Hhs-RootVersion $root); State = 'none'; Signature = '' }
    $op = Join-Path $root 'nx2\oot_patches.py'; $ui = Join-Path $root 'host\hos_wide_ui.c'
    $t = Hhs-ReadText $op
    $u = if (Test-Path -LiteralPath $ui) { Hhs-ReadText $ui } else { '' }   # (Longshot before 3.0: no HUD planner)
    if ($t.Contains($HhsBegin) -and $u.Contains($HhsBegin)) { $r.State = 'connected' }
    elseif ($t -match 'import hhs_patches' -or $u -match 'hos_wide_ui_side_shift') { $r.State = 'old' }
    $t = Hhs-Upstream $t 'oot'; $u = Hhs-Upstream $u 'ui'
    $p = @()
    if ((Hhs-Count $t '^def patch_file\(\s*\w+\s*,\s*\w+\s*,\s*protect_hearts\s*=\s*False\s*\)\s*:') -ne 1) {
        $p += 'nx2\oot_patches.py: patch_file(s, name, protect_hearts=False) is not defined exactly once'
    } else {
        $body = [regex]::Match($t, '(?ms)^def patch_file\(.*?(?=^\S)').Value
        $rets = [regex]::Matches($body, '(?m)^    return [^\r\n]*')
        if ($rets.Count -lt 1 -or $rets[$rets.Count - 1].Value -notmatch '^    return \w+, \w+, \w+\s*$') {
            $p += 'nx2\oot_patches.py: patch_file no longer ends with a three-value return'
        }
    }
    if ((Hhs-Count $t '^def report\(\s*\w+\s*,\s*\w+\s*,\s*protect_hearts\s*=\s*False\s*\)\s*:') -ne 1) {
        $p += 'nx2\oot_patches.py: report(paths, counts, protect_hearts=False) is not defined exactly once'
    }
    if ((Hhs-Count $t '^if __name__ == "__main__":') -gt 1) { $p += 'nx2\oot_patches.py: more than one main block' }
    # every caller through the module, so the wrapped functions are the ones called
    $nx2 = Join-Path $root 'nx2'
    $direct = @(Get-ChildItem -LiteralPath $nx2 -Filter '*.py' -File -ErrorAction SilentlyContinue | Where-Object {
        $_.Name -notlike 'test_*' -and (Select-String -LiteralPath $_.FullName -Pattern '^\s*from oot_patches import .*\b(patch_file|report)\b' -Quiet) })
    if ($direct) { $p += ('nx2: ' + (($direct | ForEach-Object Name) -join ', ') + ' import patch_file / report directly') }
    $callers = @(Get-ChildItem -LiteralPath $nx2 -Filter '*.py' -File -ErrorAction SilentlyContinue | Where-Object {
        $_.Name -ne 'oot_patches.py' -and $_.Name -notlike 'test_*' -and (Select-String -LiteralPath $_.FullName -Pattern 'oot_patches\.patch_file\(' -Quiet) })
    if (-not $callers -and (Hhs-Count $t '^def apply\(') -ne 1) { $p += 'nx2: nothing calls oot_patches.patch_file any more' }
    # C locals for registers (Longshot 3.0: nx2\guest_locals.py): the lift must ask oot_patches.touches, and touches must ask
    # patch_file, or a function a site changes could be given locals while its host code reads the context
    if (Test-Path -LiteralPath (Join-Path $nx2 'guest_locals.py')) {
        $lift = Join-Path $nx2 'lift.py'
        if (-not ((Test-Path -LiteralPath $lift) -and (Select-String -LiteralPath $lift -Pattern 'oot_patches\.touches' -Quiet))) {
            $p += 'nx2\lift.py: the lift no longer asks oot_patches.touches which functions keep their registers'
        }
        $touch = [regex]::Match($t, '(?ms)^def touches\(.*?(?=^\S)').Value
        if (-not $touch -or $touch -notmatch '\bpatch_file\(') { $p += 'nx2\oot_patches.py: touches() no longer asks patch_file' }
        $gl = Hhs-ReadText (Join-Path $nx2 'guest_locals.py')
        if ($gl -notmatch 'PATCH_MARK = "\(nx2/oot_patches\.py"') { $p += 'nx2\guest_locals.py: its patch mark changed' }
    }
    if (-not $u) {
        $p += 'host\hos_wide_ui.c is missing: this Longshot has no HUD planner (added in Longshot 3.0) for the suite to follow'
    } elseif ((Hhs-Count $u '^static volatile float ui_ex\b[^;\r\n]*\bui_ey\b[^;\r\n]*;') -ne 1) {
        $p += 'host\hos_wide_ui.c: the HUD planner''s ui_ex / ui_ey are not declared once as before'
    }
    if ((Hhs-Count $u '\bui_ex = ex\b') -lt 1 -or (Hhs-Count $u '\bui_ey = ey\b') -lt 1) {
        $p += 'host\hos_wide_ui.c: ui_ex / ui_ey no longer hold the planner''s moves'
    }
    if ((Hhs-Count $u '\bhos_wide_ui_(side|vertical)_shift\b') -gt 0) { $p += 'host\hos_wide_ui.c: already defines the accessors itself' }
    $r.Problems = $p
    $r.Ok = $p.Count -eq 0
    $r.Signature = 'oot_patches ' + (Hhs-Sha $t) + ', hos_wide_ui ' + (Hhs-Sha $u)
    return $r
}

# ---- connect / disconnect ---------------------------------------------------------------------------------------------
function Hhs-OotBlock([string]$nl) {
    return (@(
        "# ${HhsBegin}: added by the suite's installer, taken out by its uninstaller. The suite's hooks (nx2/hhs_sites/*.json)",
        "# are put in after this file's own edits by nx2/hhs_patches.py wrap(), which checks these two functions first.",
        'def _hhs_connect():',
        '    import glob as _g, os as _o',
        '    _here = _o.path.dirname(_o.path.abspath(__file__))',
        '    if not _o.path.isfile(_o.path.join(_here, "hhs_patches.py")):',
        '        if _g.glob(_o.path.join(_g.escape(_here), "hhs_sites", "*.json")):',
        '            raise SystemExit("Hyrule HUD Suite: nx2/hhs_patches.py is missing: run the suite''s Install.cmd again")',
        '        return',
        '    import hhs_patches',
        '    global patch_file, report',
        '    patch_file, report = hhs_patches.wrap(patch_file, report)',
        '',
        '',
        '_hhs_connect()',
        "# $HhsEnd") -join $nl) + $nl
}
function Hhs-UiBlock([string]$nl) {
    return (@(
        "/* ${HhsBegin}: added by the suite's installer, taken out by its uninstaller. Read-only: the canvas units the HUD planner",
        '   moves a side pane out (ui_ex) and a top or bottom one (ui_ey); 0 when the HUD stays 16:9 (the HUD layout row at Middle). */',
        'float hos_wide_ui_side_shift(void) { return ui_ex; }',
        'float hos_wide_ui_vertical_shift(void) { return ui_ey; }',
        "/* $HhsEnd */") -join $nl) + $nl
}
# A copy of each file as Longshot shipped it, once per folder, in %LOCALAPPDATA%\HyruleHUDSuite\originals (for support)
function Hhs-KeepOriginal([string]$root, [string]$rel, [string]$text) {
    try {
        $id = Hhs-Sha $root
        $dir = Join-Path $HhsHome ('originals\' + $id)
        $dst = Join-Path $dir ($rel -replace '[\\/]', '_')
        if (-not (Test-Path -LiteralPath $dst)) {
            New-Item -ItemType Directory -Force -Path $dir | Out-Null
            [IO.File]::WriteAllText($dst, $text, (New-Object Text.UTF8Encoding($false)))
            Add-Content -Encoding UTF8 -Path (Join-Path $dir 'folder.txt') -Value "$rel  from  $root"
        }
    } catch { }
}
function Hhs-Connect([string]$root) {
    $op = Join-Path $root 'nx2\oot_patches.py'; $ui = Join-Path $root 'host\hos_wide_ui.c'
    $t0 = Hhs-ReadText $op; $u0 = Hhs-ReadText $ui
    $t = Hhs-Upstream $t0 'oot'; $u = Hhs-Upstream $u0 'ui'
    Hhs-KeepOriginal $root 'nx2\oot_patches.py' $t
    Hhs-KeepOriginal $root 'host\hos_wide_ui.c' $u
    $nl = Hhs-Newline $t
    $m = [regex]::Match($t, '(?m)^if __name__ == "__main__":')
    $t = if ($m.Success) { $t.Substring(0, $m.Index) + (Hhs-OotBlock $nl) + $nl + $nl + $t.Substring($m.Index) }
         else { $t.TrimEnd() + $nl + $nl + $nl + (Hhs-OotBlock $nl) }
    $nl = Hhs-Newline $u
    $u = $u.TrimEnd() + $nl + $nl + (Hhs-UiBlock $nl)
    if ($t -ne $t0) { Hhs-WriteText $op $t }
    if ($u -ne $u0) { Hhs-WriteText $ui $u }
}
function Hhs-Disconnect([string]$root) {
    $op = Join-Path $root 'nx2\oot_patches.py'; $ui = Join-Path $root 'host\hos_wide_ui.c'
    $dir = Join-Path $HhsHome ('originals\' + (Hhs-Sha $root))
    foreach ($pair in @(@($op, 'oot', 'nx2_oot_patches.py'), @($ui, 'ui', 'host_hos_wide_ui.c'))) {
        if (-not (Test-Path -LiteralPath $pair[0])) { continue }
        $t0 = Hhs-ReadText $pair[0]
        $t = Hhs-Upstream $t0 $pair[1]
        if ($t -eq $t0) { continue }
        # the original as kept at the first install, when it is this file without the suite's lines (blank lines aside)
        $kept = Join-Path $dir $pair[2]
        if (Test-Path -LiteralPath $kept) {
            $o = Hhs-ReadText $kept
            if ($o.TrimEnd() -eq $t.TrimEnd()) { $t = $o }
        }
        if ($pair[1] -eq 'ui') { $t = $t.TrimEnd() + (Hhs-Newline $t) }
        Hhs-WriteText $pair[0] $t
    }
}
# What a root has of the suite: @{ Connected; Old; Files (suite files present) ; Sites (site files) }
function Hhs-Installed([string]$root) {
    $c = Hhs-Check $root
    $sites = @(Get-ChildItem -LiteralPath (Join-Path $root 'nx2\hhs_sites') -Filter '*.json' -File -ErrorAction SilentlyContinue | ForEach-Object Name)
    return @{ Connected = ($c.State -eq 'connected'); Old = ($c.State -eq 'old'); Sites = $sites; Check = $c;
              Core = (Test-Path -LiteralPath (Join-Path $root 'nx2\hhs_patches.py')) }
}

# ---- game folders -----------------------------------------------------------------------------------------------------
# A game folder: longshot.exe (Longshot 3.0 builds: a small setup there, the game in bin\), bin\longshot.exe, image.bin or
# longshot_version.txt. Its 'mods' folder sits beside image.bin either way (host\hos_paths.h).
function Hhs-IsGame([string]$f) {
    if (-not $f -or -not (Test-Path -LiteralPath $f -PathType Container)) { return $false }
    foreach ($n in 'longshot.exe', 'bin\longshot.exe', 'image.bin', 'longshot_version.txt') {
        if (Test-Path -LiteralPath (Join-Path $f $n)) { return $true }
    }
    return $false
}
# The Launcher's builds (builds.json): @{ Folder; Version; Name; Dlss; Fsr; Xess; Home }
function Hhs-LauncherBuilds([string[]]$homes) {
    $out = @()
    foreach ($h in $homes) {
        $f = Join-Path $h 'builds.json'
        if (-not (Test-Path -LiteralPath $f)) { continue }
        try { $j = Get-Content -Raw -Encoding UTF8 -LiteralPath $f | ConvertFrom-Json } catch { continue }
        $list = if ($j.Builds) { $j.Builds } elseif ($j.builds) { $j.builds } elseif ($j -is [array]) { $j } else { @() }
        foreach ($b in $list) {
            $folder = if ($b.Folder) { $b.Folder } else { $b.folder }
            if (-not $folder) { continue }
            $out += @{ Folder = $folder; Version = $(if ($b.Version) { $b.Version } else { $b.version });
                       Name = $(if ($b.Name) { $b.Name } else { $b.name }); Dlss = [bool]$b.Dlss; Fsr = [bool]$b.Fsr;
                       Xess = [bool]$b.Xess; Default = [bool]$b.Default; Home = $h }
        }
    }
    return $out
}
# A game folder's own stamp (longshot_version.txt): version=, builder=
function Hhs-GameStamp([string]$folder) {
    $s = @{}
    $p = Join-Path $folder 'longshot_version.txt'
    if (Test-Path -LiteralPath $p) {
        foreach ($l in Get-Content -LiteralPath $p) { $i = $l.IndexOf('='); if ($i -gt 0 -and -not $s.ContainsKey($l.Substring(0, $i))) { $s[$l.Substring(0, $i)] = $l.Substring($i + 1).Trim() } }
    }
    return $s
}
function Hhs-LongshotRunning {
    return @(Get-Process -Name 'longshot' -ErrorAction SilentlyContinue).Count -gt 0
}
