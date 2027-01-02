#!/usr/bin/env bash
# Links the shared skills and copies checked-in host-native agent files.
# Usage: bash install.sh [destination] [--codex [--codex-destination path]] [--gemini [--gemini-destination path]]
set -euo pipefail

src="$(cd "$(dirname "$0")" && pwd)"
dest=""
codex=false
codex_dest="${CODEX_HOME:-$HOME/.codex}"
gemini=false
gemini_dest="${GEMINI_HOME:-$HOME/.gemini/config}"
while [ "$#" -gt 0 ]; do
    case "$1" in
        --codex) codex=true ;;
        --codex-destination)
            if [ "$#" -lt 2 ] || [ -z "$2" ]; then
                echo "--codex-destination needs a path" >&2
                exit 2
            fi
            codex_dest="$2"
            shift
            ;;
        --gemini) gemini=true ;;
        --gemini-destination)
            if [ "$#" -lt 2 ] || [ -z "$2" ]; then
                echo "--gemini-destination needs a path" >&2
                exit 2
            fi
            gemini_dest="$2"
            shift
            ;;
        -*)
            echo "Unknown option: $1" >&2
            exit 2
            ;;
        *)
            if [ -n "$dest" ]; then
                echo "Only one Claude destination may be specified" >&2
                exit 2
            fi
            dest="$1"
            ;;
    esac
    shift
done
dest="${dest:-$HOME/.claude}"

install_skill_links() {
    local root="$1" repair_broken_links="$2"
    local dir name link target
    mkdir -p "$root/skills"
    for dir in "$src"/software-skills/*/; do
        name="$(basename "$dir")"
        link="$root/skills/$name"
        target="${dir%/}"
        if [ -L "$link" ]; then
            if [ "$(readlink "$link")" = "$target" ]; then
                echo "Already linked: $name"
                continue
            fi
            if [ "$repair_broken_links" = true ] && [ ! -e "$link" ]; then
                # This removes only the symlink, whose target no longer exists.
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
}

notes=("$dest/CLAUDE.md")

if [ "$codex" = true ]; then
    notes+=("$codex_dest/AGENTS.md")
    install_skill_links "$codex_dest" false
    mkdir -p "$codex_dest/agents"
    cp "$src"/.codex/agents/*.toml "$codex_dest/agents/"
    echo "Copied Codex agents to $codex_dest/agents"
fi

if [ "$gemini" = true ]; then
    notes+=("$gemini_dest/AGENTS.md")
    install_skill_links "$gemini_dest" false
    mkdir -p "$gemini_dest/agents"
    cp "$src"/.gemini/agents/*.md "$gemini_dest/agents/"
    echo "Copied Gemini agents to $gemini_dest/agents"
fi

install_skill_links "$dest" true
mkdir -p "$dest/agents"
cp "$src"/.claude/agents/*.md "$dest/agents/"
echo "Copied agents to $dest/agents"

# The note that tells every session how to report its status to the dashboard. The dashboard needs Python too.
if command -v python3 >/dev/null 2>&1; then
    python3 "$src/tools/install_note.py" "${notes[@]}" || echo "A status note was not written. See above." >&2
else
    echo "Skipped the status note: python3 is not installed." >&2
fi
