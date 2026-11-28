# Builds the Hyrule HUD Suite runtime (HSML) mod DLLs from mods.json: for each mod and variant, the site table
# (tools/gen_sites.py), then one DLL with clang from llvm-mingw (the compiler the recompilations' own builders ship).
# Output: out\<mod id>\<variant id>\<dll>. Development tool (needs Python for the generator); users get the DLLs.
param([string]$LlvmMingw = '', [string[]]$Only = @(), [string[]]$OnlyVariant = @(), [switch]$Diag, [string]$Config = '', [string]$OutRoot = '')   # -Config: another workspace's mods.json (cfg: paths are relative to it), its output under -OutRoot   # -Diag: out-diag\, with rt_diag.c (never released)
$ErrorActionPreference = 'Stop'
$rt = $PSScriptRoot
$src = Join-Path (Split-Path -Parent $rt) 'src'
# Toolchain: -LlvmMingw, else $env:HHS_LLVM_MINGW, else the newest llvm-mingw that Longshot's launcher downloaded
# (%LOCALAPPDATA%\LongshotLauncher\toolchains\<version>\LongshotBuilder\tools\llvm-mingw). [PixelSage staging: was machine-specific]
if (-not $LlvmMingw -and $env:HHS_LLVM_MINGW) { $LlvmMingw = $env:HHS_LLVM_MINGW }
if (-not $LlvmMingw -and $env:LOCALAPPDATA) {
    foreach ($d in @(Get-ChildItem -LiteralPath (Join-Path $env:LOCALAPPDATA 'LongshotLauncher\toolchains') -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending)) {
        $c = Join-Path $d.FullName 'LongshotBuilder\tools\llvm-mingw'
        if (Test-Path -LiteralPath (Join-Path $c 'bin\x86_64-w64-mingw32-clang.exe')) { $LlvmMingw = $c; break }
    }
}
$cc = Join-Path $LlvmMingw 'bin\x86_64-w64-mingw32-clang.exe'
if (-not (Test-Path -LiteralPath $cc)) { throw "llvm-mingw not found: pass -LlvmMingw <folder>" }
function Resolve-Rel([string]$p) {
    if ($p.StartsWith('src:')) { return Join-Path $src ($p.Substring(4) -replace '/', '\') }
    if ($p.StartsWith('rt:')) { return Join-Path $rt ($p.Substring(3) -replace '/', '\') }
    if ($p.StartsWith('cfg:') -and $Config) { return Join-Path (Split-Path -Parent (Resolve-Path -LiteralPath $Config).Path) ($p.Substring(4) -replace '/', '\') }
    throw "path without src: or rt: $p"
}
$cfgFile = if ($Config) { (Resolve-Path -LiteralPath $Config).Path } else { Join-Path $rt 'mods.json' }
$cfg = Get-Content -Raw -LiteralPath $cfgFile | ConvertFrom-Json
$outBase = if ($OutRoot) { $OutRoot } else { $rt }
$zstd = @(Get-ChildItem -LiteralPath (Join-Path $rt 'third_party\zstd\lib\common'), (Join-Path $rt 'third_party\zstd\lib\decompress') -Filter '*.c' | ForEach-Object FullName)
$results = @()
foreach ($m in $cfg.mods) {
    if ($Only.Count -and $Only -notcontains $m.id) { continue }
    foreach ($v in $m.variants) {
        if ($OnlyVariant.Count -and $OnlyVariant -notcontains $v.id) { continue }
        $out = Join-Path $outBase ("{0}\{1}\{2}" -f $(if ($Diag) { 'out-diag' } else { 'out' }), $m.id, $v.id)
        $gen = Join-Path $outBase ("gen\{0}_{1}_sites.c" -f $m.id, $v.id)
        New-Item -ItemType Directory -Force -Path $out | Out-Null
        $genArgs = @('-I', (Join-Path $rt 'tools\gen_sites.py'), '--sites') + @($m.sites | ForEach-Object { Resolve-Rel $_ }) +
                   @('--sources') + @($m.sources | Where-Object { $_.StartsWith('src:') -or $m.stub_all_sources } | ForEach-Object { Resolve-Rel $_ }) +
                   @('--name', $m.name, '--version', $m.version, '--variant', $v.label, '--out', $gen)
        if ($m.prepare) { $genArgs += @('--prepare', $m.prepare) }
        if ($env:HHS_PYTHON) { & $env:HHS_PYTHON @genArgs } else { & py -3 @genArgs }   # HHS_PYTHON: a Python 3.10+ interpreter (default: the py launcher)
        if ($LASTEXITCODE) { throw "site generation failed for $($m.id)/$($v.id)" }
        $inc = @('-I', (Join-Path $rt 'include')) + $(if ($v.include) { @('-I', (Resolve-Rel $v.include)) } else { @() }) + @($m.include | ForEach-Object { '-I'; Resolve-Rel $_ })
        $files = @($m.sources | ForEach-Object { Resolve-Rel $_ }) + @((Join-Path $rt 'hhs_rt.c'), $gen)
        if ($Diag) { $files += (Join-Path $rt 'rt_diag.c') }
        if ($m.zstd) { $files += $zstd }
        $dll = Join-Path $out $m.dll
        $argv = @('-shared', '-O2', '-std=gnu11', '-Wall', '-Wno-unused-function', '-Wno-unused-variable', '-Wno-unused-but-set-variable',
                  '-DWIN32_LEAN_AND_MEAN', '-D_CRT_SECURE_NO_WARNINGS', '-D_WIN32_WINNT=0x0A00', '-DZSTD_DISABLE_ASM', '-DHHS_RUNTIME=1') + $(if ($Diag) { @('-DHHS_RT_DIAG=1') } else { @() }) + $inc + $files +
                @('-o', $dll, '-static', '-Wl,--no-insert-timestamp', '-lbcrypt')
        & $cc @argv
        if ($LASTEXITCODE) { throw "compile failed for $($m.id)/$($v.id)" }
        $hash = (Get-FileHash -LiteralPath $dll -Algorithm SHA256).Hash.ToLowerInvariant()
        $results += [pscustomobject]@{ mod = $m.id; variant = $v.id; dll = $dll; bytes = (Get-Item -LiteralPath $dll).Length; sha256 = $hash }
    }
}
$results | Format-Table -AutoSize | Out-String -Width 220 | Write-Output
if (-not $Diag) { $results | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $outBase 'out\build.json') -Encoding UTF8 }
