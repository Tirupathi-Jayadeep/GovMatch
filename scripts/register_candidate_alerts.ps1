# Local desktop schedule only. The worker refuses remote databases or production settings.
[CmdletBinding(SupportsShouldProcess)]
param([Parameter(Mandatory)][string]$PythonWindowless)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = (Resolve-Path -LiteralPath $PythonWindowless).Path
if ([IO.Path]::GetFileName($python) -ne 'pythonw.exe') { throw 'Expected pythonw.exe' }
$name = 'GovMatch-Local-Candidate-Cycle'
if ($PSCmdlet.ShouldProcess($name, 'Register hourly local candidate processing without email')) {
    if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) { throw 'Task already exists' }
    $action = New-ScheduledTaskAction -Execute $python -Argument 'manage.py candidate_cycle --target development' -WorkingDirectory $root
    $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Hours 1)
    $principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1)
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description 'Refresh local candidate matches and reminders. No email delivery.'
}
