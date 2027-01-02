# Links the shared skills and copies checked-in host-native agent files.
param(
    [string]$Destination = (Join-Path $HOME '.claude'),
    [switch]$Codex,
    [string]$CodexDestination = $(if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }),
    [switch]$Gemini,
    [string]$GeminiDestination = $(if ($env:GEMINI_HOME) { $env:GEMINI_HOME } else { Join-Path $HOME '.gemini\config' })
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

$notes = @(Join-Path $Destination 'CLAUDE.md')

if ($Codex) {
    $notes += Join-Path $CodexDestination 'AGENTS.md'
    Install-SkillLinks $CodexDestination $false
    $codexAgents = Join-Path $CodexDestination 'agents'
    New-Item -ItemType Directory -Force -Path $codexAgents | Out-Null
    Copy-Item (Join-Path $PSScriptRoot '.codex\agents\*.toml') $codexAgents -Force
    Write-Host "Copied Codex agents to $codexAgents"
}

if ($Gemini) {
    $notes += Join-Path $GeminiDestination 'AGENTS.md'
    Install-SkillLinks $GeminiDestination $false
    $geminiAgents = Join-Path $GeminiDestination 'agents'
    New-Item -ItemType Directory -Force -Path $geminiAgents | Out-Null
    Copy-Item (Join-Path $PSScriptRoot '.gemini\agents\*.md') $geminiAgents -Force
    Write-Host "Copied Gemini agents to $geminiAgents"
}

Install-SkillLinks $Destination $true
$agents = Join-Path $Destination 'agents'
New-Item -ItemType Directory -Force -Path $agents | Out-Null
Copy-Item (Join-Path $PSScriptRoot '.claude\agents\*.md') $agents -Force
Write-Host "Copied agents to $agents"

# The note that tells every session how to report its status to the dashboard. The dashboard needs Python too.
if (Get-Command python -ErrorAction SilentlyContinue) {
    & python (Join-Path $PSScriptRoot 'tools\install_note.py') @notes
    if ($LASTEXITCODE) { Write-Warning 'A status note was not written. See above.' }
} else {
    Write-Warning 'Skipped the status note: Python is not installed.'
}
