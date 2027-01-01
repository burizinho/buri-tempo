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
$Launcher = Join-Path $ProjectRoot "scripts\tarefa.pyw"

# pythonw não abre janela: fechar o console por engano encerrava a API.
$PythonPath = (Get-Command $PythonExe).Source
$PythonwPath = Join-Path (Split-Path $PythonPath) "pythonw.exe"
if (-not (Test-Path $PythonwPath)) {
    throw "pythonw.exe não encontrado ao lado de $PythonPath. Informe -PythonExe com o caminho do Python instalado."
}

$CollectorArgs = "`"$Launcher`" --db `"$DbPath`" collect --once"
$ApiArgs = "`"$Launcher`" --db `"$DbPath`" serve --host 127.0.0.1 --port $ApiPort"

Write-Host "=== Buri Tempo — Configuração das tarefas Windows ==="
Write-Host "Projeto: $ProjectRoot"
Write-Host "Python:  $PythonwPath"
Write-Host "Banco:   $DbPath"
Write-Host "Coletor: $CollectorTaskName -> $PythonwPath $CollectorArgs"
Write-Host "API:     $ApiTaskName -> $PythonwPath $ApiArgs"

if ($DryRun) {
    Write-Host "`n[DryRun] Nenhuma tarefa foi registrada no Agendador de Tarefas."
    exit 0
}

$actionCollector = New-ScheduledTaskAction -Execute $PythonwPath -Argument $CollectorArgs -WorkingDirectory $ProjectRoot
$triggerCollector = New-ScheduledTaskTrigger -Once -At (Get-Date).Date.AddMinutes(10) -RepetitionInterval (New-TimeSpan -Hours 1) -RepetitionDuration (New-TimeSpan -Days 3650)
$settingsCollector = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10)

Register-ScheduledTask -TaskName $CollectorTaskName -Action $actionCollector -Trigger $triggerCollector -Settings $settingsCollector -Force | Out-Null

$actionApi = New-ScheduledTaskAction -Execute $PythonwPath -Argument $ApiArgs -WorkingDirectory $ProjectRoot
# Sem -User o gatilho valeria para qualquer usuário e exigiria administrador.
$currentUser = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$triggerLogon = New-ScheduledTaskTrigger -AtLogOn -User $currentUser
# A cada 5 minutos o Windows tenta iniciar a API; com ela no ar, IgnoreNew descarta a tentativa.
$triggerRevive = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes 5) -RepetitionDuration (New-TimeSpan -Days 3650)
# Limite zero: o padrão do Windows encerraria a API após 3 dias.
$settingsApi = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew

Register-ScheduledTask -TaskName $ApiTaskName -Action $actionApi -Trigger @($triggerLogon, $triggerRevive) -Settings $settingsApi -Force | Out-Null

Write-Host "`nTarefas instaladas com sucesso (idempotente)."
