# Removes the tasks registered by install-power-tasks.ps1.
$ErrorActionPreference = 'Stop'
Get-ScheduledTask -TaskPath '\PebbleCli\' -ErrorAction SilentlyContinue |
    Unregister-ScheduledTask -Confirm:$false
Write-Output 'Removed \PebbleCli\ tasks.'
