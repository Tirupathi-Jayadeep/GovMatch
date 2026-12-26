param([Parameter(Mandatory)][string]$PythonWindowless)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = (Resolve-Path -LiteralPath $PythonWindowless).Path
if ([IO.Path]::GetFileName($python) -ne 'pythonw.exe') { throw 'Expected pythonw.exe' }
$name = 'GovMatch-Local-Daily-Ingestion'
if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) { throw 'Task already exists' }
$action = New-ScheduledTaskAction -Execute $python -Argument 'scripts\daily_ingestion.py' -WorkingDirectory $root
$india = [TimeZoneInfo]::FindSystemTimeZoneById('India Standard Time')
$today = [TimeZoneInfo]::ConvertTime([DateTimeOffset]::Now, $india).Date
$trigger = New-ScheduledTaskTrigger -Daily -At '21:00'
$trigger.StartBoundary = [DateTimeOffset]::new($today.AddHours(21), $india.BaseUtcOffset).ToString('yyyy-MM-ddTHH:mm:sszzz')
$principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description 'Check enabled GovMatch sources and stage notices locally. No publishing or delivery.'

