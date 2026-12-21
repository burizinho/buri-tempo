<#
.SYNOPSIS
    Consulta o estado das tarefas agendadas do Buri Tempo no Windows.
#>
$ErrorActionPreference = "Continue"

foreach ($name in @("BuriTempo-Coletor-Horario", "BuriTempo-API-Local")) {
    $task = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
    if ($null -eq $task) {
        Write-Host "$name : NÃO INSTALADA"
    } else {
        $info = Get-ScheduledTaskInfo -TaskName $name
        Write-Host "$name : $($task.State) | Última execução: $($info.LastRunTime) | Resultado: $($info.LastTaskResult) | Próxima: $($info.NextRunTime)"
    }
}
