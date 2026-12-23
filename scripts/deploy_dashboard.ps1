# 최신 주간 대시보드를 Vercel production으로 배포한다.
#
# 미리보기 (복사·배포 없이 대상만 확인):
#   powershell -ExecutionPolicy Bypass -File scripts\deploy_dashboard.ps1 -DryRun
# 실제 배포:
#   powershell -ExecutionPolicy Bypass -File scripts\deploy_dashboard.ps1
# 특정 주 배포:
#   powershell -ExecutionPolicy Bypass -File scripts\deploy_dashboard.ps1 -Week 2026-12-13
#
# 하는 일:
#   reports\dashboards\dashboard_<주>.html -> deploy\vercel\index.html 복사
#   나머지 dashboard_<주>.html도 deploy\vercel\에 복사해 주차 선택 링크가 열리게 한다
#   deploy\vercel에서 `npx vercel deploy . --prod --project netflix-top10-dashboard` 실행
# 커밋은 하지 않는다. 배포 후 바뀐 deploy 파일은 필요하면 직접 커밋한다.
param(
    [string]$Week = "",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$reportsDir = Join-Path $root "reports\dashboards"
$deployDir = Join-Path $root "deploy\vercel"
$target = Join-Path $deployDir "index.html"

if (-not $Week) {
    $latest = Get-ChildItem -LiteralPath $reportsDir -Filter "dashboard_*.html" |
        Where-Object { $_.BaseName -match "^dashboard_\d{4}-\d{2}-\d{2}$" } |
        Sort-Object Name | Select-Object -Last 1
    if (-not $latest) {
        throw "배포할 대시보드가 없다: $reportsDir\dashboard_<날짜>.html"
    }
    $Week = $latest.BaseName.Substring("dashboard_".Length)
}

if ($Week -notmatch "^\d{4}-\d{2}-\d{2}$") {
    throw "주 형식이 잘못됐다: $Week (예: 2026-12-13)"
}
$report = Join-Path $reportsDir "dashboard_$Week.html"
if (-not (Test-Path -LiteralPath $report)) {
    throw "대시보드가 없다: $report"
}
if (-not (Test-Path -LiteralPath $deployDir)) {
    throw "Vercel 배포 폴더가 없다: $deployDir"
}

Write-Host "배포 대상: $report"
Write-Host "복사 위치: $target"
Write-Host "Vercel: production / netflix-top10-dashboard"

if ($DryRun) {
    Write-Host "DryRun: 복사와 Vercel 배포를 생략한다."
    exit 0
}

Copy-Item -LiteralPath $report -Destination $target -Force

$archives = Get-ChildItem -LiteralPath $reportsDir -Filter "dashboard_*.html" |
    Where-Object { $_.BaseName -match "^dashboard_\d{4}-\d{2}-\d{2}$" }
foreach ($file in $archives) {
    Copy-Item -LiteralPath $file.FullName -Destination (Join-Path $deployDir $file.Name) -Force
}
Write-Host "주차별 대시보드 $($archives.Count)개 복사"

Push-Location $deployDir
try {
    & npx --yes vercel@latest deploy . --prod --project netflix-top10-dashboard --yes
    $deployExit = $LASTEXITCODE
}
finally {
    Pop-Location
}

if ($deployExit -ne 0) {
    throw "Vercel 배포 실패 (exit $deployExit)"
}
exit 0
