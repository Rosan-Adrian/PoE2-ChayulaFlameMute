<#
Mutes the flame pickup, Wolf Pack and charge sounds, gives the Ranger the Druid's voice, and installs the watcher as a scheduled
task for the current user. The task starts the watcher at logon, and every
2 minutes it starts it again if it stopped. No admin rights needed.

  powershell -ExecutionPolicy Bypass -File install.ps1
  powershell -ExecutionPolicy Bypass -File install.ps1 -GamePath "D:\Games\Path of Exile 2"
#>
param([string]$GamePath)
$ErrorActionPreference = 'Stop'
$TaskName = 'PoE2 Chayula flame mute'
$script = Join-Path $PSScriptRoot 'flame_mute.py'

# Python 3: the py launcher first, then python on PATH
$exe = $null
foreach ($try in @(@('py', '-3'), @('python'))) {
    if (-not (Get-Command $try[0] -ErrorAction SilentlyContinue)) { continue }
    $pyArgs = @($try | Select-Object -Skip 1) + @('-c', 'import sys; print(sys.executable)')
    $out = & $try[0] @pyArgs 2>$null
    if ($LASTEXITCODE -eq 0 -and $out) { $exe = "$out".Trim(); break }
}
if (-not $exe) { throw 'Python 3 not found. Install it from python.org, then run install.ps1 again.' }
$pyw = Join-Path (Split-Path $exe) 'pythonw.exe'
if (-not (Test-Path $pyw)) { $pyw = $exe }

$gameArgs = @()
$taskArgs = "`"$script`" --watch"
if ($GamePath) {
    $GamePath = $GamePath.TrimEnd('\')
    $gameArgs = @('--game', $GamePath)
    $taskArgs += " --game `"$GamePath`""
}

# an older watcher keeps running the old script: stop it first
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) { Stop-ScheduledTask -TaskName $TaskName }

# mute now; exit code 1 only means the game is running and holds the files
& $exe $script @gameArgs
if ($LASTEXITCODE -eq 2) { throw 'Could not mute (see the lines above). The task was not installed.' }

$user = "$env:USERDOMAIN\$env:USERNAME"
$action = New-ScheduledTaskAction -Execute $pyw -Argument $taskArgs -WorkingDirectory $PSScriptRoot
$atLogon = New-ScheduledTaskTrigger -AtLogOn -User $user
$every2min = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 2)
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -Hidden -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $atLogon, $every2min -Settings $settings `
    -Principal $principal -Description "Keeps the flame pickup, Wolf Pack and charge sounds muted in Path of Exile 2 ($script)." -Force | Out-Null
Start-ScheduledTask -TaskName $TaskName

Write-Host ''
Write-Host "Installed: scheduled task '$TaskName' is running."
Write-Host 'If the game is running now, close it and start it again: the files are muted the moment it closes.'
Write-Host "Log: $(Join-Path $PSScriptRoot 'mute.log')"
