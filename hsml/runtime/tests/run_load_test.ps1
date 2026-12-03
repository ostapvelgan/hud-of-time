# Builds and runs the Linux load test (tests/load_test.c) against out/<mod>/<variant>/HudOfTime.so (run build.ps1 first).
# One line per check per variant; exits non-zero on any failure. Linux only (gcc, the .so files).
param([string]$Variants = '12h,24h', [string]$ExtraDefine = '')   # -ExtraDefine: a gcc flag added to the host build (the red check uses -DEXPECT_HOOKS=3)
$ErrorActionPreference = 'Stop'
$rt = Split-Path -Parent $PSScriptRoot
$work = Join-Path ([IO.Path]::GetTempPath()) ("hhs-load-test-" + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null
$bad = 0
function Run([string]$exe, [string[]]$a) {
    $lines = & $exe @a 2>&1
    $code = $LASTEXITCODE
    $lines | ForEach-Object { Write-Output "$_" }
    if ($code -ne 0) { $script:bad++ }
}
try {
    if (-not (Get-Command gcc -ErrorAction SilentlyContinue)) { throw "gcc not found: install it (Debian/Ubuntu: apt install gcc)" }
    $flags = @('-O1', '-std=gnu11', '-Wall', '-Wno-unused-function', '-DZSTD_DISABLE_ASM', '-DHHS_RUNTIME=1', '-rdynamic', '-I', (Join-Path $rt 'include'), '-I', (Join-Path $rt 'third_party')) + @($ExtraDefine | Where-Object { $_ })
    $lib = Join-Path $work 'lib'; New-Item -ItemType Directory -Path $lib | Out-Null
    $sha = Join-Path $rt 'sha256_linux.c'
    foreach ($v in $Variants.Split(',')) {
        $so = Join-Path $rt "out/time/$v/HudOfTime.so"
        if (-not (Test-Path -LiteralPath $so)) { throw "$so is missing: run build.ps1 first" }
        $exe = Join-Path $work "load_test_$v"
        & gcc @flags (Join-Path $rt 'tests/load_test.c') (Join-Path $rt "gen/time_${v}_sites.c") $sha -o $exe -ldl
        if ($LASTEXITCODE) { throw "load test host build failed ($v)" }
        Run $exe @($v, $so)
    }
    # SHA-256 vectors, and the call-site refusal (a stand-in mod whose only hook is HHS_RT_CALLSITES)
    $first = $Variants.Split(',')[0]
    $exe = Join-Path $work 'load_test_misc'
    & gcc @flags (Join-Path $rt 'tests/load_test.c') (Join-Path $rt "gen/time_${first}_sites.c") $sha -o $exe -ldl
    if ($LASTEXITCODE) { throw "load test host build failed (misc)" }
    Run $exe @('--sha256')
    Run $exe @('--shm', (Join-Path $rt "out/time/$first/HudOfTime.so"))
    $cs = Join-Path $lib 'callsite_mod.so'
    & gcc @flags -fPIC -shared -fvisibility=hidden -DCALLSITE_MOD (Join-Path $rt 'tests/load_test.c') (Join-Path $rt 'hhs_rt.c') -o $cs
    if ($LASTEXITCODE) { throw "call-site stand-in build failed" }
    Run $exe @('--callsite', $cs)
} finally {
    if ((Test-Path -LiteralPath $work) -and $work.Contains('hhs-load-test-')) { Remove-Item -LiteralPath $work -Recurse -Force }
}
if ($bad) { Write-Output "load test: FAILED ($bad run(s) with failures)"; exit 1 }
Write-Output "load test: all checks passed"
