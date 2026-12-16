# 주간 실행 작업을 Windows 작업 스케줄러에 등록한다.
#
# 미리보기만 하려면:
#   powershell -ExecutionPolicy Bypass -File scripts\register_weekly_task.ps1
# 실제 등록(관리자 PowerShell):
#   powershell -ExecutionPolicy Bypass -File scripts\register_weekly_task.ps1 -Execute
param(
    [ValidateSet("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")]
    [string]$Day = "Wednesday",
    [string]$Time = "09:00",
    [string]$TaskName = "NetflixTop10Weekly",
    [switch]$Execute
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$runner = Join-Path $root "scripts\run_weekly.ps1"

if (-not (Test-Path -LiteralPath $runner)) {
    throw "실행 스크립트가 없다: $runner"
}

$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-ExecutionPolicy Bypass -File `"$runner`"" `
    -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $Day -At $Time

Write-Host "작업 이름: $TaskName"
Write-Host "실행: powershell.exe -ExecutionPolicy Bypass -File `"$runner`""
Write-Host "일정: 매주 $Day $Time"

if (-not $Execute) {
    Write-Host "미리보기만 했다. 등록하려면 -Execute를 붙여 관리자 PowerShell에서 실행한다."
    exit 0
}

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Description "넷플릭스 Top10 원본 다운로드·채점·모니터링·대시보드 생성·Vercel 배포·주간 커밋" -Force | Out-Null
Write-Host "등록 완료. 확인: Get-ScheduledTask -TaskName $TaskName"
