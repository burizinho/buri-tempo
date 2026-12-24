<#
.SYNOPSIS
    Instala (ou inspeciona com -DryRun) as tarefas agendadas locais do Buri Tempo no Windows.
    Não executa nada privilegiado sem consentimento e não modifica o banco de dados.
#>
param(
    [string]$ProjectRoot = (Resolve-Path "$PSScriptRoot\..").Path,
    [string]$PythonExe = "python",
    [string]$DbPath = "",
    [int]$ApiPort = 8000,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($DbPath)) {
    $DbPath = Join-Path $ProjectRoot "data\buri_tempo.db"
}

$CollectorTaskName = "BuriTempo-Coletor-Horario"
$ApiTaskName = "BuriTempo-API-Local"
$SrcPath = Join-Path $ProjectRoot "src"

$CollectorArgs = "-m buri_tempo --db `"$DbPath`" collect --once"
$ApiArgs = "-m buri_tempo --db `"$DbPath`" serve --host 127.0.0.1 --port $ApiPort"

Write-Host "=== Buri Tempo — Configuração das tarefas Windows ==="
Write-Host "Projeto: $ProjectRoot"
Write-Host "Python:  $PythonExe"
Write-Host "Banco:   $DbPath"
Write-Host "Coletor: $CollectorTaskName -> $PythonExe $CollectorArgs"
Write-Host "API:     $ApiTaskName -> $PythonExe $ApiArgs"
Write-Host "PYTHONPATH: $SrcPath"

if ($DryRun) {
    Write-Host "`n[DryRun] Nenhuma tarefa foi registrada no Agendador de Tarefas."
    exit 0
}

$envScript = "set PYTHONPATH=$SrcPath && `"$PythonExe`""
$actionCollector = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c $envScript $CollectorArgs" -WorkingDirectory $ProjectRoot
$triggerCollector = New-ScheduledTaskTrigger -Once -At (Get-Date).Date.AddMinutes(10) -RepetitionInterval (New-TimeSpan -Hours 1) -RepetitionDuration (New-TimeSpan -Days 3650)
$settingsCollector = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10)

Register-ScheduledTask -TaskName $CollectorTaskName -Action $actionCollector -Trigger $triggerCollector -Settings $settingsCollector -Force | Out-Null

$actionApi = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c $envScript $ApiArgs" -WorkingDirectory $ProjectRoot
# Sem -User o gatilho valeria para qualquer usuário e exigiria administrador.
$currentUser = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$triggerApi = New-ScheduledTaskTrigger -AtLogOn -User $currentUser
# Limite zero: o padrão do Windows encerraria a API após 3 dias.
$settingsApi = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName $ApiTaskName -Action $actionApi -Trigger $triggerApi -Settings $settingsApi -Force | Out-Null

Write-Host "`nTarefas instaladas com sucesso (idempotente)."
