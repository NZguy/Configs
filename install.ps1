# Installs the shared skills and roles for Claude, with optional Codex support.
param(
    [string]$Destination = (Join-Path $HOME '.claude'),
    [switch]$Codex,
    [string]$CodexDestination = $(if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' })
)
$ErrorActionPreference = 'Stop'

function Install-SkillLinks([string]$Root, [bool]$RepairBrokenLinks) {
    $skills = Join-Path $Root 'skills'
    New-Item -ItemType Directory -Force -Path $skills | Out-Null

    foreach ($skill in Get-ChildItem (Join-Path $PSScriptRoot 'software-skills') -Directory) {
        $link = Join-Path $skills $skill.Name
        $existing = Get-Item -LiteralPath $link -Force -ErrorAction SilentlyContinue
        if ($existing -and $existing.LinkType -eq 'Junction') {
            $target = @($existing.Target)[0]
            if ($target -eq $skill.FullName) {
                Write-Host "Already linked: $($skill.Name)"
                continue
            }
            if ($RepairBrokenLinks -and -not (Test-Path -LiteralPath $target)) {
                # This removes only the junction, whose target no longer exists.
                [System.IO.Directory]::Delete($link)
                $existing = $null
            }
        }
        if ($existing) {
            Write-Warning "Skipped $($skill.Name): something else is already at $link"
        } else {
            New-Item -ItemType Junction -Path $link -Target $skill.FullName | Out-Null
            Write-Host "Linked: $($skill.Name)"
        }
    }
}

if ($Codex) {
    & python (Join-Path $PSScriptRoot 'install_codex_agents.py') (Join-Path $PSScriptRoot 'agents') (Join-Path $CodexDestination 'agents')
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not generate Codex agents. The Codex option requires Python 3.11 or newer.'
    }
    Install-SkillLinks $CodexDestination $false
}

Install-SkillLinks $Destination $true
$agents = Join-Path $Destination 'agents'
New-Item -ItemType Directory -Force -Path $agents | Out-Null
Copy-Item (Join-Path $PSScriptRoot 'agents\*.md') $agents -Force
Write-Host "Copied agents to $agents"
