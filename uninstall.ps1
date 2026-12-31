<#
Removes the scheduled task, stops the watcher and puts the original sounds back.
Close the game first.

  powershell -ExecutionPolicy Bypass -File uninstall.ps1
#>
$TaskName = 'PoE2 Chayula flame mute'
$task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if (-not $task) {
    Write-Host "The scheduled task '$TaskName' is not installed."
    Write-Host 'To put the original sounds back, run: python flame_mute.py --restore'
    exit 0
}
if (Get-Process -Name 'PathOfExile*' -ErrorAction SilentlyContinue) {
    Write-Host 'Close Path of Exile 2 first, then run this again. Nothing changed.'
    exit 1
}
$action = $task.Actions[0]
Stop-ScheduledTask -TaskName $TaskName
Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
Write-Host "Removed the scheduled task '$TaskName'."

# the same Python and game folder the task used
$exe = $action.Execute -replace 'pythonw\.exe$', 'python.exe'
$p = Start-Process -FilePath $exe -ArgumentList ($action.Arguments -replace '--watch', '--restore') -NoNewWindow -Wait -PassThru
if ($p.ExitCode -ne 0) {
    Write-Host 'Not everything could be put back (see above). To finish:'
    Write-Host 'Steam > Path of Exile 2 > Properties > Installed Files > Verify integrity of game files.'
}
