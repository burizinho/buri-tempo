<#
.SYNOPSIS
    Remove somente as tarefas agendadas do Buri Tempo, preservando banco, logs e backups.
#>
$ErrorActionPreference = "Stop"

foreach ($name in @("BuriTempo-Coletor-Horario", "BuriTempo-API-Local")) {
    $task = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
    if ($null -ne $task) {
        Unregister-ScheduledTask -TaskName $name -Confirm:$false
        Write-Host "Tarefa removida: $name (banco e backups preservados)."
    } else {
        Write-Host "Tarefa não encontrada: $name"
    }
}
