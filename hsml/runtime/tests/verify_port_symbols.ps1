# Compatibility check of every Hyrule HUD Suite HSML mod against recompilation executables, read only (no game is started).
# For each mod's generated site table (native/runtime/gen/*_sites.c) and each exe:
#   - every hooked guest function exists as an f_ symbol and its first bytes can take HSML's 5-byte hook;
#   - every guest function the DLL looks up (a64_lookup) exists;
#   - every caller filter (c->x[30] == return address): the function holding that return address still makes a direct call
#     to the hooked function (the lifted code's E8 call; counted with the Manager's own PE reader).
# Usage: powershell -File verify_port_symbols.ps1 [-Exe 'name=path;name=path']
param([string[]]$Exe = @($(if ($env:HHS_PORT_EXES) { $env:HHS_PORT_EXES } else { '' })),   # 'Longshot 3.1.1=<path>\bin\longshot.exe;Hookshot 3.0.2=<path>'
      [string]$Gen = (Join-Path (Split-Path -Parent $PSScriptRoot) 'gen'),
      [string]$SrcRoot = (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'src'),
      [string]$ModSrc = '',   # 'mod=dir,dir;mod=dir': source folders of a mod built from another workspace (with -Gen its gen)
      [string]$Out = (Join-Path $PSScriptRoot 'port-symbols-results.json'))
$ErrorActionPreference = 'Stop'
# The PE/symbol reader lives in the retired Hyrule HUD Suite Manager (manager-core.ps1, runtime-core.ps1), which is not part of
# this repository. Point HHS_MANAGER_APP at a copy of its app\ folder to run this check. [PixelSage staging: was machine-specific]
if (-not @($Exe | Where-Object { $_ }).Count) { throw 'Pass -Exe ''<name>=<path to longshot.exe>;...'' or set HHS_PORT_EXES' }
$mgr = $env:HHS_MANAGER_APP
if (-not $mgr -or -not (Test-Path -LiteralPath (Join-Path $mgr 'runtime-core.ps1'))) { throw 'Set HHS_MANAGER_APP to the retired Manager app folder (PE reader); see docs/PORTING.md' }
$env:HHS_HOME = Join-Path $env:TEMP ('hhs-portcheck-' + [guid]::NewGuid().ToString('N'))
. (Join-Path $mgr 'manager-core.ps1'); . (Join-Path $mgr 'runtime-core.ps1')

# ---- what each mod needs, from its generated site table -------------------------------------------------------------------
$mods = [ordered]@{}
foreach ($f in Get-ChildItem -LiteralPath $Gen -Filter '*_sites.c') {
    $txt = Get-Content -Raw -LiteralPath $f.FullName
    $hooks = @([regex]::Matches($txt, '\{0x(8[0-9a-f]{7})ULL, HHS_RT_(\w+),') | ForEach-Object { [pscustomobject]@{ G = [Convert]::ToUInt32($_.Groups[1].Value, 16); Kind = $_.Groups[2].Value } })
    $lookups = @([regex]::Matches($txt, 'a64_lookup\(0x(8[0-9a-f]{7})ULL\)') | ForEach-Object { [Convert]::ToUInt32($_.Groups[1].Value, 16) } | Sort-Object -Unique)
    # caller filters: the det_<fn> body that tests c->x[30]
    $filters = @()
    foreach ($m in [regex]::Matches($txt, '(?s)det_(8[0-9a-f]{7})\(Ctx \*c\) \{(.*?)\n\}')) {
        $fn = [Convert]::ToUInt32($m.Groups[1].Value, 16)
        foreach ($x in [regex]::Matches($m.Groups[2].Value, 'c->x\[30\] == 0x(8[0-9a-f]{7})ULL')) { $filters += [pscustomobject]@{ Fn = $fn; Ret = [Convert]::ToUInt32($x.Groups[1].Value, 16) } }
    }
    # the game functions the mod's own code calls while running (hhs_call and friends): every main-relative constant in its
    # sources (native/src/mods/<mod>/longshot/host and the runtime glue in native/runtime/mods/<mod>, plus the shared core),
    # kept below only where the baseline exe has a function there (data offsets fall out)
    $key = ($f.BaseName -replace '_sites$', '') -replace '_.*$', ''
    $extra = @{}; foreach ($e in @($ModSrc -split ';' | Where-Object { $_ })) { $k, $v = $e.Split('=', 2); $extra[$k] = @($v -split ',') }
    $srcDirs = @((Join-Path $SrcRoot ('mods\' + @{ time = 'time'; rupee = 'rupee'; armory = 'armory'; sync = 'armory-sync'; infmagic = 'infinite-magic'; radiance = 'full-magic-radiance' }[$key])),
                 (Join-Path (Split-Path -Parent $Gen) ('mods\' + @{ time = 'time'; rupee = 'rupee'; armory = 'armory'; sync = 'armory-sync'; infmagic = 'infinite-magic'; radiance = 'full-magic-radiance' }[$key])),
                 (Join-Path $SrcRoot 'core'))
    if ($extra.ContainsKey($key)) { $srcDirs = @($extra[$key]) + @(Join-Path $SrcRoot 'core') }
    $consts = @(foreach ($d in $srcDirs) { if (Test-Path -LiteralPath $d) { foreach ($cf in Get-ChildItem -LiteralPath $d -Recurse -File | Where-Object { $_.Extension -in '.c', '.h' }) {
        foreach ($cm in [regex]::Matches((Get-Content -Raw -LiteralPath $cf.FullName), '\b0x([0-9A-Fa-f]{5,7})\b')) { [uint32]([uint64][Convert]::ToUInt32($cm.Groups[1].Value, 16) + [uint64]2147614720) } } } }) | Sort-Object -Unique
    $mods[$f.BaseName -replace '_sites$', ''] = [pscustomobject]@{ Hooks = $hooks; Lookups = $lookups; Filters = $filters; Consts = $consts }
}

# ---- each exe ------------------------------------------------------------------------------------------------------------------
$pes = [ordered]@{}
foreach ($e in @($Exe | ForEach-Object { $_ -split ';' } | Where-Object { $_ })) {
    $name, $path = $e.Split('=', 2)
    if (-not (Test-Path -LiteralPath $path)) { Write-Output "SKIP: $name ($path not found)"; continue }
    $pes[$name] = [HhsRt.Pe]::Open($path)
    Write-Output ("{0}: {1} f_ symbols, imports mfplat.dll: {2}" -f $name, $pes[$name].Guest.Count, $pes[$name].ImportsDll('mfplat.dll'))
}
# (the guest function holding a return address: the largest f_ symbol at or below it)
function Holder($pe, [uint32]$ret) {
    $best = 0
    foreach ($k in $pe.Guest.Keys) { if ($k -le $ret -and $k -gt $best) { $best = $k } }
    return [uint32]$best
}
$sorted = @{}
$results = @()
foreach ($mn in $mods.Keys) {
    $m = $mods[$mn]
    foreach ($pn in $pes.Keys) {
        $pe = $pes[$pn]; $bad = @()
        foreach ($h in $m.Hooks) {
            if (-not $pe.HasGuest($h.G)) { $bad += ('hook f_{0:x8}: no such function' -f $h.G) }
            elseif (-not $pe.Hookable($h.G)) { $bad += ('hook f_{0:x8}: first bytes cannot take a 5-byte hook' -f $h.G) }
        }
        foreach ($g in $m.Lookups) { if (-not $pe.HasGuest($g)) { $bad += ('call f_{0:x8}: no such function' -f $g) } }
        $base = $pes[@($pes.Keys)[0]]
        $called = @($m.Consts | Where-Object { $base.HasGuest($_) -and $_ -notin $m.Lookups })
        foreach ($g in $called) { if (-not $pe.HasGuest($g)) { $bad += ('called f_{0:x8}: no such function (the mod calls it at run time)' -f $g) } }
        foreach ($fl in $m.Filters) {
            if (-not $sorted.ContainsKey($pn)) { $sorted[$pn] = @{} }
            if (-not $sorted[$pn].ContainsKey($fl.Ret)) { $sorted[$pn][$fl.Ret] = Holder $pe $fl.Ret }
            $caller = $sorted[$pn][$fl.Ret]
            $n = if ($caller) { $pe.CallSites($caller, $fl.Fn) } else { -1 }
            if ($n -lt 1) { $bad += ('filter: f_{0:x8} (holding return 0x{1:x8}) does not call f_{2:x8} ({3})' -f $caller, $fl.Ret, $fl.Fn, $n) }
        }
        $results += [pscustomobject]@{ Mod = $mn; Exe = $pn; Ok = -not $bad.Count; Problems = $bad; Hooks = $m.Hooks.Count; Calls = $m.Lookups.Count + $called.Count; Filters = $m.Filters.Count }
        Write-Output ("{0,-28} {1,-16} {2}  ({3} hooks, {4} calls, {5} caller filters){6}" -f $mn, $pn, $(if ($bad.Count) { 'PROBLEM' } else { 'ok' }), $m.Hooks.Count, ($m.Lookups.Count + $called.Count), $m.Filters.Count, $(if ($bad.Count) { "`n      " + ($bad -join "`n      ") } else { '' }))
    }
}
$results | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $Out -Encoding UTF8
$fail = @($results | Where-Object { -not $_.Ok }).Count
Write-Output ("{0} mod x exe combinations, {1} with problems" -f $results.Count, $fail)
exit $(if ($fail) { 1 } else { 0 })
