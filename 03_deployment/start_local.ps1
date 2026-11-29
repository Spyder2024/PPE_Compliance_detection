<#
.SYNOPSIS
    Method 1: One-command Windows 11 + RTX 3050 Local PC Server Launcher.
.EXAMPLE
    .\03_deployment\start_local.ps1 -Source demo -CameraId lathe_bay_01
    .\03_deployment\start_local.ps1 -Source webcam -CameraId lathe_bay_01
    .\03_deployment\start_local.ps1 -Source rtsp -CameraId lathe_bay_01
#>
param(
    [ValidateSet("webcam", "rtsp", "demo")]
    [string]$Source = "demo",
    [string]$CameraId = "lathe_bay_01",
    [int]$WebcamIndex = 0,
    [string]$RtspUrl = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$VenvPy = Join-Path $RepoRoot "venv_cuda\Scripts\python.exe"
$PythonExe = if (Test-Path $VenvPy) { $VenvPy } else { "python" }
$Launcher = Join-Path $PSScriptRoot "scripts\run_local_server.py"

$ArgsList = @($Launcher, "--source", $Source, "--camera-id", $CameraId, "--webcam-index", $WebcamIndex)
if ($RtspUrl -ne "") {
    $ArgsList += @("--rtsp-url", $RtspUrl)
}

Write-Host "Starting Local PPE Server via $PythonExe ..." -ForegroundColor Cyan
& $PythonExe @ArgsList
