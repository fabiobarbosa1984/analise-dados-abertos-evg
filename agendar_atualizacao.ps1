# Cria (ou recria) a tarefa agendada do Windows que atualiza a base todos os dias.
# Uso:  powershell -ExecutionPolicy Bypass -File agendar_atualizacao.ps1 [-Hora 07:00]
# Remover: Unregister-ScheduledTask -TaskName "BI EVG - Atualizar base" -Confirm:$false
param([string]$Hora = "07:00")
$pasta = Split-Path -Parent $MyInvocation.MyCommand.Path
$acao = New-ScheduledTaskAction -Execute "$pasta\.venv\Scripts\python.exe" -Argument "bi\atualizar.py" -WorkingDirectory $pasta
$gatilho = New-ScheduledTaskTrigger -Daily -At $Hora
$config = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
          -RunOnlyIfNetworkAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 3) `
          -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 30)
Register-ScheduledTask -TaskName "BI EVG - Atualizar base" -Action $acao -Trigger $gatilho -Settings $config `
    -Description "Baixa o snapshot diario de matriculas da Escola Virtual.Gov e recarrega a base DuckDB" -Force | Out-Null
Write-Host "Tarefa agendada para todo dia as $Hora (se o PC estiver desligado, roda assim que ligar)."
