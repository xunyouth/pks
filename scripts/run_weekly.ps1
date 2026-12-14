# 주간 원본 다운로드 + 배치 채점(업로드 포함) + 모니터링. Windows 작업 스케줄러에서 호출한다.
# 사용: powershell -ExecutionPolicy Bypass -File scripts\run_weekly.ps1
#       powershell -ExecutionPolicy Bypass -File scripts\run_weekly.ps1 -Week 2026-12-06
#       powershell -ExecutionPolicy Bypass -File scripts\run_weekly.ps1 -NoFetch  # 원본 다운로드 생략
param(
    [string]$Week = "",
    [switch]$NoFetch
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
$logDir = Join-Path $root "reports"
$log = Join-Path $logDir "monitoring.log"

if (-not (Test-Path -LiteralPath $python)) {
    throw "가상환경 파이썬이 없다: $python"
}
if (-not (Test-Path -LiteralPath $logDir)) {
    New-Item -ItemType Directory -Path $logDir | Out-Null
}

$weekArgs = @()
if ($Week) { $weekArgs += @("--week", $Week) }

Push-Location $root
try {
    # 0) 원본 TSV 새로 내려받기 (실패하면 기존 파일 유지, 배치 중단)
    if (-not $NoFetch) {
        & $python -m src.fetch_raw 2>&1 | Tee-Object -FilePath $log -Append
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }

    # 1) 채점 + Supabase 업로드 (키가 없으면 CSV만 저장)
    & $python -m src.score_latest @weekArgs 2>&1 | Tee-Object -FilePath $log -Append
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    # 2) 이미 저장된 CSV를 점검 (다시 채점하지 않음)
    & $python -m src.monitor --no-score @weekArgs 2>&1 | Tee-Object -FilePath $log -Append
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
