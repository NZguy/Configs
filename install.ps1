# Links the skills and copies the agent files into the user's .claude folder.
param([string]$Destination = (Join-Path $HOME '.claude'))
$ErrorActionPreference = 'Stop'
$skills = Join-Path $Destination 'skills'
$agents = Join-Path $Destination 'agents'
New-Item -ItemType Directory -Force -Path $skills, $agents | Out-Null

Get-ChildItem (Join-Path $PSScriptRoot 'software-skills') -Directory | ForEach-Object {
    $link = Join-Path $skills $_.Name
    $existing = Get-Item -LiteralPath $link -Force -ErrorAction SilentlyContinue
    if ($existing -and $existing.LinkType -eq 'Junction') {
        $target = @($existing.Target)[0]
        if ($target -eq $_.FullName) {
            Write-Host "Already linked: $($_.Name)"
            return
        }
        if (-not (Test-Path -LiteralPath $target)) {
            # The link points at a folder that has moved. This removes only the link.
            [System.IO.Directory]::Delete($link)
            $existing = $null
        }
    }
    if ($existing) {
        Write-Warning "Skipped $($_.Name): something else is already at $link"
    } else {
        New-Item -ItemType Junction -Path $link -Target $_.FullName | Out-Null
        Write-Host "Linked: $($_.Name)"
    }
}

Copy-Item (Join-Path $PSScriptRoot 'agents\*.md') $agents -Force
Write-Host "Copied agents to $agents"
