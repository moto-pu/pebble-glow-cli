<#
.SYNOPSIS
  Registers Task Scheduler tasks that turn the Pebble X lighting off when the PC
  shuts down (and, unless -NoSleep, when it sleeps/hibernates), and back on at
  logon (and on resume from sleep).

.DESCRIPTION
  "On" only sends the light-on command. The speaker keeps its own slot/effect,
  so the lighting comes back in the state it had before it was turned off.

  Tasks are registered for the current user, "run only when the user is logged
  on", so no administrator rights or password are needed. Remove them with
  uninstall-power-tasks.ps1.

  Triggers (Windows event log):
    off: System / User32 1074          shutdown or restart started
         System / Kernel-Power 42      entering sleep or hibernate   (unless -NoSleep)
    on : at logon of this user (+15 s)
         System / Power-Troubleshooter 1  resumed from sleep (+5 s)  (unless -NoSleep)

.PARAMETER PebbleExe
  Path to pebble.exe. Defaults to the one on PATH (e.g. after `uv tool install`).
#>
param(
    [string]$PebbleExe = (Get-Command pebble.exe -ErrorAction SilentlyContinue).Source,
    [switch]$NoSleep
)
$ErrorActionPreference = 'Stop'
if (-not $PebbleExe -or -not (Test-Path $PebbleExe)) {
    throw "pebble.exe not found. Install it first: uv tool install <path or git URL of pebble-cli>"
}

$Folder = '\PebbleCli\'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 2) `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew

function New-EventTrigger([string]$provider, [int]$eventId, [string]$delay) {
    $cls = Get-CimClass -ClassName MSFT_TaskEventTrigger -Namespace Root/Microsoft/Windows/TaskScheduler
    $t = $cls | New-CimInstance -ClientOnly
    $t.Enabled = $true
    $t.Subscription = "<QueryList><Query Id='0' Path='System'><Select Path='System'>*[System[Provider[@Name='$provider'] and EventID=$eventId]]</Select></Query></QueryList>"
    if ($delay) { $t.Delay = $delay }
    $t
}

$offTriggers = @(New-EventTrigger 'User32' 1074 $null)
$onTriggers = @(New-ScheduledTaskTrigger -AtLogOn -User $user)
$onTriggers[0].Delay = 'PT15S'
if (-not $NoSleep) {
    $offTriggers += New-EventTrigger 'Microsoft-Windows-Kernel-Power' 42 $null
    $onTriggers += New-EventTrigger 'Microsoft-Windows-Power-Troubleshooter' 1 'PT5S'
}

Register-ScheduledTask -TaskPath $Folder -TaskName 'Lighting off' -Force `
    -Action (New-ScheduledTaskAction -Execute $PebbleExe -Argument 'off') `
    -Trigger $offTriggers -Principal $principal -Settings $settings `
    -Description 'pebble-cli: turn Pebble X lighting off on shutdown/sleep' | Out-Null
Register-ScheduledTask -TaskPath $Folder -TaskName 'Lighting on' -Force `
    -Action (New-ScheduledTaskAction -Execute $PebbleExe -Argument 'on') `
    -Trigger $onTriggers -Principal $principal -Settings $settings `
    -Description 'pebble-cli: turn Pebble X lighting back on at logon/resume' | Out-Null

Get-ScheduledTask -TaskPath $Folder | Select-Object TaskPath, TaskName, State
