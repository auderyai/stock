$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$runner = Join-Path $root 'tools\setup\RUN_HIGH_52W_STUDY.cmd'
if (-not (Test-Path -LiteralPath $runner -PathType Leaf)) {
    throw '52주 신고가 연구 실행 파일이 없습니다.'
}
$action = New-ScheduledTaskAction `
    -Execute 'cmd.exe' `
    -Argument "/d /c `"$runner`"" `
    -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger `
    -Weekly `
    -WeeksInterval 1 `
    -DaysOfWeek Monday, Tuesday, Wednesday, Thursday, Friday `
    -At '20:30'
$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2)
$principal = New-ScheduledTaskPrincipal `
    -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive `
    -RunLevel Limited
Register-ScheduledTask `
    -TaskName 'AuderyAI High 52W Return Study' `
    -Description '평일 20:30 로컬 PostgreSQL 52주 신고가 사건과 일별 수익률을 멱등 갱신' `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Principal $principal `
    -Force | Out-Null
Write-Host '52주 신고가 수익률 연구: 평일 20:30, 놓친 경우 다음 PC 사용 시 실행하도록 등록했습니다.'
