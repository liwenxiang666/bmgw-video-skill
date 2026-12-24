$ErrorActionPreference='Stop'
if ([Environment]::OSVersion.Version.Build -lt 22000 -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64') {throw 'Requires Windows 11 x64'}
if (!$env:BMGW_HOME) {$env:BMGW_HOME="$HOME\.bmgw-video"}
$skills=Join-Path $HOME '.agents/skills'
if ($env:BMGW_LOCAL_WORK) {
 $env:BMGW_LOCAL_WORK=$ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($env:BMGW_LOCAL_WORK)
 $env:BMGW_HOME=Join-Path $env:BMGW_LOCAL_WORK '.bmgw-video'
} else {
try {
 New-Item -Force -ItemType Directory -Path $env:BMGW_HOME | Out-Null
 New-Item -Force -ItemType Directory -Path $skills | Out-Null
 $probe=Join-Path $skills ([IO.Path]::GetRandomFileName())
 New-Item -ItemType File -Path $probe | Out-Null
 Remove-Item -LiteralPath $probe
} catch {
 $env:BMGW_LOCAL_WORK=Join-Path $PWD 'BMGW-Video'
 $env:BMGW_HOME=Join-Path $env:BMGW_LOCAL_WORK '.bmgw-video'
 Write-Host "Using local workspace $env:BMGW_LOCAL_WORK"
}
}
$d=$env:BMGW_HOME
$env:PYTHONUTF8='1'
New-Item -Force -ItemType Directory -Path $d | Out-Null
if (!(Test-Path "$d\micromamba.exe")) {
 Invoke-WebRequest -UseBasicParsing https://github.com/mamba-org/micromamba-releases/releases/download/2.10.0-1/micromamba-win-64.exe -OutFile "$d\mm.tmp"
 if ((Get-FileHash "$d\mm.tmp").Hash -ne '6435d25936a58e4c23c83429f5e9d925405929725a10107aa2c6b38527eadb79') {throw 'checksum'}
 Move-Item "$d\mm.tmp" "$d\micromamba.exe"
}
$op='create'
if (Test-Path "$d\base\python.exe") {$op='install'}
& "$d\micromamba.exe" $op -y -r "$d\mamba" -p "$d\base" --override-channels -c conda-forge python=3.12 nodejs=22 ffmpeg poppler filelock pip
if ($LASTEXITCODE) {throw 'Dependencies failed'}
& "$d\base\python.exe" "$PSScriptRoot\skills\bmgw-video\scripts\setup_runtime.py"
exit $LASTEXITCODE
