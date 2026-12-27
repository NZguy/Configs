#!/usr/bin/env bash
# Links the skills and copies the agent files into ~/.claude, the Linux and macOS twin of install.ps1.
# Usage: bash install.sh [destination]   (default: ~/.claude)
set -euo pipefail

src="$(cd "$(dirname "$0")" && pwd)"
dest="${1:-$HOME/.claude}"
mkdir -p "$dest/skills" "$dest/agents"

for dir in "$src"/software-skills/*/; do
    name="$(basename "$dir")"
    link="$dest/skills/$name"
    target="${dir%/}"
    if [ -L "$link" ]; then
        if [ "$(readlink "$link")" = "$target" ]; then
            echo "Already linked: $name"
            continue
        fi
        if [ ! -e "$link" ]; then
            # The link points at a folder that has moved. This removes only the link.
            rm "$link"
        fi
    fi
    if [ -e "$link" ] || [ -L "$link" ]; then
        echo "Skipped $name: something else is already at $link" >&2
    else
        ln -s "$target" "$link"
        echo "Linked: $name"
    fi
done

cp "$src"/agents/*.md "$dest/agents/"
echo "Copied agents to $dest/agents"
