param(
    [Parameter(Mandatory=$true)][string]$TaskName,
    [Parameter(Mandatory=$true)][string]$Description,
    [Parameter(Mandatory=$true)][string]$Runner
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$runnerPath = Join-Path $root $Runner
if (-not (Test-Path -LiteralPath $runnerPath -PathType Leaf)) { throw "실행 파일이 없습니다: $runnerPath" }
$action = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/d /c `"$runnerPath`"" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Weekly -WeeksInterval 1 `
    -DaysOfWeek Monday, Tuesday, Wednesday, Thursday, Friday -At '20:30'
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2)
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $TaskName -Description $Description -Action $action `
    -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
Write-Host "${TaskName}: 평일 20:30 작업을 등록했습니다."
