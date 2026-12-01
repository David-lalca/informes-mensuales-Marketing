<#
Crea (o actualiza) las tareas programadas de Windows para el usuario actual:
  - "Informes mensuales": el día 3 de cada mes a las 9:00 genera los informes del mes anterior.
  - "Informes copia de seguridad": cada día a las 13:30 (solo con -ConCopia).
Se ejecutan sin ventana, cuando el usuario ha iniciado sesión, y si el equipo estaba apagado
se lanzan en cuanto vuelve a estar disponible.

Uso (PowerShell, desde la raíz del repositorio):
    powershell -ExecutionPolicy Bypass -File scripts\windows\instalar_tareas.ps1 [-ConCopia]
#>
param([switch]$ConCopia)

$ErrorActionPreference = "Stop"
$raiz = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$usuario = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value

function Registrar-Tarea([string]$nombre, [string]$bat, [string]$disparador, [string]$limite, [string]$descripcion) {
    $xml = @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>$descripcion</Description></RegistrationInfo>
  <Triggers>$disparador</Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>$usuario</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <WakeToRun>true</WakeToRun>
    <ExecutionTimeLimit>$limite</ExecutionTimeLimit>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>C:\Windows\System32\conhost.exe</Command>
      <Arguments>--headless cmd.exe /c "$raiz\scripts\windows\$bat"</Arguments>
      <WorkingDirectory>$raiz</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"@
    Register-ScheduledTask -TaskName $nombre -Xml $xml -Force | Out-Null
    Write-Host "Tarea lista: $nombre"
}

$inicio = (Get-Date).ToString("yyyy-MM-dd")
Registrar-Tarea "Informes mensuales" "generar_mensual.bat" `
    "<CalendarTrigger><StartBoundary>${inicio}T09:00:00</StartBoundary><Enabled>true</Enabled><ScheduleByMonth><DaysOfMonth><Day>3</Day></DaysOfMonth><Months><January/><February/><March/><April/><May/><June/><July/><August/><September/><October/><November/><December/></Months></ScheduleByMonth></CalendarTrigger>" `
    "PT2H" "Genera los informes del mes anterior de los clientes activos."

if ($ConCopia) {
    Registrar-Tarea "Informes copia de seguridad" "copia_seguridad.bat" `
        "<CalendarTrigger><StartBoundary>${inicio}T13:30:00</StartBoundary><Enabled>true</Enabled><ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger>" `
        "PT30M" "Copia de seguridad cifrada de datos, .env y credenciales."
}
