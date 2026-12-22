# 주간 산출물만 골라 자동 커밋한다. push는 하지 않는다.
#
# 미리보기:
#   powershell -ExecutionPolicy Bypass -File scripts\commit_weekly.ps1 -DryRun
# 실행:
#   powershell -ExecutionPolicy Bypass -File scripts\commit_weekly.ps1
# 특정 주:
#   powershell -ExecutionPolicy Bypass -File scripts\commit_weekly.ps1 -Week 2026-12-13
#
# 대상: 그 주의 채점 CSV, 경보, 후보, SHAP(있으면), 대시보드, 모니터링·드리프트 리포트, deploy index.
# 이미 staged된 변경이 있으면 안전을 위해 중단한다.
param(
    [string]$Week = "",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$scoreDir = Join-Path $root "data\processed"
$reportsDir = Join-Path $root "reports\dashboards"

if (-not $Week) {
    $latest = Get-ChildItem -LiteralPath $scoreDir -Filter "stay_scores_*.csv" |
        Where-Object { $_.BaseName -match "^stay_scores_\d{4}-\d{2}-\d{2}$" } |
        Sort-Object Name | Select-Object -Last 1
    if (-not $latest) {
        $latest = Get-ChildItem -LiteralPath $reportsDir -Filter "dashboard_*.html" |
            Where-Object { $_.BaseName -match "^dashboard_\d{4}-\d{2}-\d{2}$" } |
            Sort-Object Name | Select-Object -Last 1
    }
    if (-not $latest) {
        throw "자동 커밋할 주간 산출물을 찾지 못했다."
    }
    $Week = if ($latest.BaseName -match "stay_scores_") {
        $latest.BaseName.Substring("stay_scores_".Length)
    } else {
        $latest.BaseName.Substring("dashboard_".Length)
    }
}

if ($Week -notmatch "^\d{4}-\d{2}-\d{2}$") {
    throw "주 형식이 잘못됐다: $Week (예: 2026-12-13)"
}

$candidates = @(
    "data\processed\stay_scores_$Week.csv",
    "data\processed\stay_alerts_$Week.csv",
    "data\processed\promo_targets_$Week.csv",
    "data\processed\promo_shap_$Week.csv",
    "reports\dashboards\dashboard_$Week.html",
    "reports\monitoring\monitoring_$Week.md",
    "reports\model\drift_$Week.md",
    "data\processed\drift_metrics_$Week.csv",
    "references\title_details.json",
    "assets\posters",
    "deploy\vercel\index.html"
)
$files = @($candidates | Where-Object { Test-Path -LiteralPath (Join-Path $root $_) })
if (-not $files) {
    throw "$Week 주간 산출물이 없다."
}

$message = "[reports] $Week weekly outputs"
Write-Host "대상 주: $Week"
$files | ForEach-Object { Write-Host "  $_" }
Write-Host "커밋 메시지: $message"

Push-Location $root
try {
    $staged = @(git diff --cached --name-only)
    if ($staged.Count -gt 0) {
        throw "이미 staged된 변경이 있어 자동 커밋을 중단한다.`n$($staged -join [Environment]::NewLine)"
    }

    if ($DryRun) {
        Write-Host "DryRun: git add/commit을 생략한다."
        exit 0
    }

    & git add -- @files
    if ($LASTEXITCODE -ne 0) {
        throw "git add 실패 (exit $LASTEXITCODE)"
    }

    git diff --cached --quiet
    if ($LASTEXITCODE -eq 0) {
        Write-Host "커밋할 주간 변경이 없다."
        exit 0
    }
    if ($LASTEXITCODE -ne 1) {
        throw "git diff 실패 (exit $LASTEXITCODE)"
    }

    & git commit -m $message
    if ($LASTEXITCODE -ne 0) {
        throw "git commit 실패 (exit $LASTEXITCODE)"
    }
    exit 0
}
finally {
    Pop-Location
}
