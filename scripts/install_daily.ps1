#Requires -Version 5.1
# 仅在当前用户登录时运行，每日按本地时间检查一次。已同步时不重复下载。
[CmdletBinding()]
param([string]$Executable = (Join-Path $PSScriptRoot "agent-usage.exe"))
$ErrorActionPreference = "Stop"
$program = (Resolve-Path -LiteralPath $Executable).ProviderPath
if ((Split-Path -Leaf $program) -ne "agent-usage.exe") {throw "Expected agent-usage.exe."}
$taskName = "Agent Usage - Daily prices"
$existing = Get-ScheduledTask -TaskName $taskName -TaskPath '\' -ErrorAction SilentlyContinue
if ($existing) {
    if ($existing.Actions.Execute -ne $program -or $existing.Actions.Arguments -ne "prices") {
        throw "Task already exists with another action."
    }
    $existing
    return
}
$who = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $who -LogonType Interactive -RunLevel Limited
$action = New-ScheduledTaskAction -Execute $program -Argument "prices" -WorkingDirectory (Split-Path -Parent $program)
$trigger = New-ScheduledTaskTrigger -Daily -At '09:15'
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
Register-ScheduledTask -TaskName $taskName -Action $action -Principal $principal -Trigger $trigger -Settings $settings -Description "Refresh public Agent Usage model price catalogs daily."
