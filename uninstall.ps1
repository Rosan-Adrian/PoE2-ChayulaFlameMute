<#
Removes the scheduled task and stops the watcher.

  powershell -ExecutionPolicy Bypass -File uninstall.ps1
#>
$TaskName = 'PoE2 Chayula flame mute'
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $TaskName
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Removed the scheduled task '$TaskName'."
} else {
    Write-Host "The scheduled task '$TaskName' is not installed."
}
Write-Host 'The sounds stay muted until the game updates them. To get them back now:'
Write-Host 'Steam > Path of Exile 2 > Properties > Installed Files > Verify integrity of game files.'
