# 주간 원본 다운로드 + 배치 채점(업로드 포함) + 모니터링 + 드리프트 점검 + 정적 대시보드 + Vercel production 배포 + 자동 커밋.
# Windows 작업 스케줄러에서 호출한다.
# 사용: powershell -ExecutionPolicy Bypass -File scripts\run_weekly.ps1
#       powershell -ExecutionPolicy Bypass -File scripts\run_weekly.ps1 -Week 2026-12-06
#       powershell -ExecutionPolicy Bypass -File scripts\run_weekly.ps1 -NoFetch  # 원본 다운로드 생략
#       powershell -ExecutionPolicy Bypass -File scripts\run_weekly.ps1 -NoDeploy # 최신 주 배포 생략
#       powershell -ExecutionPolicy Bypass -File scripts\run_weekly.ps1 -NoCommit # 최신 주 커밋 생략
# 새 주가 없으면 예전 주를 다시 채점하지 않고 종료 코드 3으로 끝난다. 재채점은 -Week로 명시한다.
# -Week를 지정한 수동 재채점은 배포·커밋하지 않는다. 필요하면 deploy_dashboard.ps1/commit_weekly.ps1을 따로 실행한다.
param(
    [string]$Week = "",
    [switch]$NoFetch,
    [switch]$NoDeploy,
    [switch]$NoCommit
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
$logDir = Join-Path $root "reports\monitoring"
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

    # 0-1) 최신 원본 주가 이미 채점돼 있으면 다시 채점·업로드하지 않는다.
    if (-not $Week) {
        $latestRaw = (Import-Csv -LiteralPath (Join-Path $root "data\raw\all-weeks-global.tsv") `
            -Delimiter "`t" | ForEach-Object { $_.week } | Sort-Object -Unique | Select-Object -Last 1)
        $latestScore = (Get-ChildItem -LiteralPath (Join-Path $root "data\processed") `
            -Filter "stay_scores_*.csv" | ForEach-Object { $_.BaseName.Substring("stay_scores_".Length) } |
            Sort-Object | Select-Object -Last 1)
        if ($latestScore -and $latestRaw -eq $latestScore) {
            Write-Host "새 주 없음: 최신 원본 $latestRaw, 이미 채점됨. 재채점하려면 -Week $latestRaw 지정."
            exit 3
        }
    }

    # 1) 채점 + Supabase 업로드 (키가 없으면 CSV만 저장)
    & $python -m src.score_latest @weekArgs 2>&1 | Tee-Object -FilePath $log -Append
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    # 2) 이미 저장된 CSV를 점검 (다시 채점하지 않음)
    & $python -m src.monitor --no-score @weekArgs 2>&1 | Tee-Object -FilePath $log -Append
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    # 2-1) 정답이 확정된 주로 모델 성능 드리프트를 점검한다.
    #      기준 위반(1)·평가 주 없음(2)은 배포를 막지 않고 로그만 남긴다.
    & $python -m src.drift @weekArgs 2>&1 | Tee-Object -FilePath $log -Append
    if ($LASTEXITCODE -eq 1) {
        Write-Host "모델 성능 기준 위반: reports\model\drift_<주>.md를 확인하고 재보정을 검토한다."
    } elseif ($LASTEXITCODE -eq 2) {
        Write-Host "드리프트 평가 주 없음: 정답이 확정된 다음 주에 다시 점검한다."
    } elseif ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }

    # 3) 주간 정적 대시보드 생성
    & $python -m src.build_dashboard @weekArgs 2>&1 | Tee-Object -FilePath $log -Append
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    # 4) 최신 주만 Vercel production에 자동 배포한다.
    #    -Week 수동 재채점과 -NoDeploy는 배포하지 않는다.
    if (-not $Week -and -not $NoDeploy) {
        $deployScript = Join-Path $PSScriptRoot "deploy_dashboard.ps1"
        if (-not (Test-Path -LiteralPath $deployScript)) {
            throw "배포 스크립트가 없다: $deployScript"
        }
        # npx가 진행 상황을 stderr로 내보내는데, $ErrorActionPreference="Stop"과 만나면
        # NativeCommandError로 승격돼 배포가 중단된다. 배포 단계에서만 Continue로 낮춘다.
        $prevEap = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        & powershell.exe -ExecutionPolicy Bypass -File $deployScript 2>&1 | Tee-Object -FilePath $log -Append
        $deployExit = $LASTEXITCODE
        $ErrorActionPreference = $prevEap
        if ($deployExit -ne 0) { exit $deployExit }
    }

    # 5) 주간 산출물만 자동 커밋한다. push는 하지 않는다.
    if ($Week -or $NoCommit) {
        exit 0
    }
    $commitScript = Join-Path $PSScriptRoot "commit_weekly.ps1"
    if (-not (Test-Path -LiteralPath $commitScript)) {
        throw "커밋 스크립트가 없다: $commitScript"
    }
    & powershell.exe -ExecutionPolicy Bypass -File $commitScript 2>&1 | Tee-Object -FilePath $log -Append
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
