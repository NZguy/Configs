<#
.SYNOPSIS
Start, stop, restart or check the local server for a project's HTML docs and the Builds dashboard.

.DESCRIPTION
The server reads the project folder given by -Root, and runs the code of this repo as it is here. -Root is
Shoot-n-Scroll-Godot beside utils/ when this repo is at utils/config.

.EXAMPLE
pwsh tools/docs-server.ps1 start    # serves the project on http://127.0.0.1:8000
pwsh tools/docs-server.ps1 start -Root C:\path\to\a\project
pwsh tools/docs-server.ps1 status
pwsh tools/docs-server.ps1 stop
pwsh tools/docs-server.ps1 restart  # also picks up newer dashboard code
#>
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet('start', 'stop', 'restart', 'status')]
    [string]$Action,

    [int]$Port = 8000,

    [string]$Root
)

$codeRoot = Split-Path -Parent $PSScriptRoot
if (-not $Root) { $Root = Join-Path $codeRoot '..\..\Shoot-n-Scroll-Godot' }
if (-not (Test-Path -PathType Container $Root)) {
    Write-Error "There is no project folder at $([System.IO.Path]::GetFullPath($Root)). Name one with -Root <folder>."
    exit 1
}
$repoRoot = (Resolve-Path $Root).Path.TrimEnd('\')
$pidFile = Join-Path $repoRoot 'TestResults\docs-server.pid'
$url = "http://127.0.0.1:$Port/docs/"

function Get-RunningServer {
    if (-not (Test-Path $pidFile)) { return $null }
    $pidValue = [int](Get-Content $pidFile -Raw)
    return Get-Process -Id $pidValue -ErrorAction SilentlyContinue
}

function Stop-Server {
    $proc = Get-RunningServer
    if ($proc) {
        Stop-Process -Id $proc.Id
        $proc.WaitForExit(5000) | Out-Null
        Write-Host "Stopped PID $($proc.Id)."
    } else {
        Write-Host 'Not running.'
    }
    Remove-Item -Path $pidFile -ErrorAction SilentlyContinue
}

switch ($Action) {
    { $_ -in 'start', 'restart' } {
        if ($Action -eq 'restart') { Stop-Server }
        if (Get-RunningServer) {
            Write-Host "Already running at $url"
            exit 0
        }
        New-Item -ItemType Directory -Force -Path (Split-Path $pidFile) | Out-Null
        $server = Join-Path $PSScriptRoot 'docs_server.py'
        $proc = Start-Process -FilePath 'python' -WindowStyle Hidden -PassThru `
            -ArgumentList @("`"$server`"", '--port', $Port, '--root', "`"$repoRoot`"")
        Set-Content -Path $pidFile -Value $proc.Id
        Start-Sleep -Milliseconds 800
        Write-Host "Started (PID $($proc.Id)). Open $url (Builds: $url#builds)"
        Write-Host "Dashboard code: $server"
    }
    'stop' { Stop-Server }
    'status' {
        if (Get-RunningServer) { Write-Host "Running. $url" } else { Write-Host 'Not running.' }
    }
}
